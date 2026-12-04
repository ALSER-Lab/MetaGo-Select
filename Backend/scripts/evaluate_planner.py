#!/usr/bin/env python3
"""Measure how often the AI filter planner turns a plain-English request into the right filter plan.

For every case in planner_cases.json this runs:
  * the real app path, LLMFilterPlanner.plan_with_fallback (safety guard -> OpenRouter -> rule fallback)
  * the rule-based FilterPlanner.update on its own, as a baseline
  * the app path with no AI at all (safety guard -> rules), for reference
  * when the safety guard answers before the AI is called, the AI model on its own
    (LLMFilterPlanner.plan) so traps are also measured against the model itself

A case is scored only on the filter fields it lists in "expect", plus whether the planner
asked a clarifying question when (and only when) it should have.

Usage:  cd Backend && uv run python scripts/evaluate_planner.py
"""

import argparse
import copy
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")

import django

django.setup()

from django.conf import settings

import apps.metadata_filter.domain.services as services
from apps.metadata_filter.domain.services import (
    DEFAULT_FILTERS,
    FilterPlanner,
    LLMFilterPlanner,
    RequestScopeGuard,
)

SCRIPT_DIR = Path(__file__).resolve().parent
# Approximate OpenRouter list price for openai/gpt-4.1-mini, USD per million tokens.
PRICE_PER_M_INPUT = 0.40
PRICE_PER_M_OUTPUT = 1.60

# ---------------------------------------------------------------------------
# Record token usage and the raw model reply without touching application code:
# the planner builds its client from services.OpenAI, so we hand it a recording subclass.
# ---------------------------------------------------------------------------
API_CALLS: list[dict] = []
_RealOpenAI = services.OpenAI


class RecordingOpenAI(_RealOpenAI):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        original_create = self.chat.completions.create

        def create(*c_args, **c_kwargs):
            response = original_create(*c_args, **c_kwargs)
            usage = getattr(response, "usage", None)
            API_CALLS.append({
                "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "raw": response.choices[0].message.content,
            })
            return response

        self.chat.completions.create = create


services.OpenAI = RecordingOpenAI


def redact(text: str) -> str:
    key = (settings.OPENROUTER_API_KEY or "").strip()
    return text.replace(key, "[REDACTED]") if key else text


def normalise(field: str, value):
    if field in {"symptoms", "organism_terms"}:
        return sorted({str(item).casefold().strip() for item in value})
    if field == "levels":
        return sorted(set(value))
    return value


def score(case: dict, filters: dict, question: str | None) -> dict:
    expect_question = bool(case.get("expect_clarification", False))
    asked = bool(question)
    mismatches = {}
    if asked != expect_question:
        mismatches["clarification"] = {"expected": expect_question, "actual": asked}
    for field, expected in case.get("expect", {}).items():
        actual = filters.get(field)
        if normalise(field, expected) != normalise(field, actual):
            mismatches[field] = {"expected": expected, "actual": actual}
    return {"passed": not mismatches, "mismatches": mismatches}


def plain(filters: dict) -> dict:
    return {key: filters.get(key) for key in DEFAULT_FILTERS}


def rate(results: list[bool]) -> dict:
    n = len(results)
    passed = sum(results)
    return {"passed": passed, "total": n, "accuracy": round(passed / n, 4) if n else None}


def preflight() -> None:
    """One cheap call so an auth/credit problem stops the run instead of silently falling back."""
    if not LLMFilterPlanner.configured():
        sys.exit("OpenRouter key is not configured in Backend/.env; refusing to run (every case would fall back).")
    try:
        LLMFilterPlanner.plan({}, "Show me the top 10 complete genomes")
    except Exception as error:  # noqa: BLE001 - we want to report any failure
        sys.exit(f"Preflight OpenRouter call failed ({type(error).__name__}): {redact(str(error))[:400]}\nStopping without running cases.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=SCRIPT_DIR / "planner_cases.json")
    parser.add_argument("--output", type=Path, default=SCRIPT_DIR / "planner_results.json")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())

    preflight()
    preflight_calls = len(API_CALLS)

    details = []
    for index, case in enumerate(cases, 1):
        current = case.get("current", {})
        message = case["message"]

        calls_before = len(API_CALLS)
        ai_filters, ai_changes, ai_question, source = LLMFilterPlanner.plan_with_fallback(copy.deepcopy(current), message)
        ai_raw = API_CALLS[-1]["raw"] if len(API_CALLS) > calls_before else None

        rule_filters, rule_changes, rule_question = FilterPlanner.update(copy.deepcopy(current), message)

        guard_question = RequestScopeGuard.clarify(message)
        if guard_question:
            no_ai = score(case, {**DEFAULT_FILTERS, **current}, guard_question)
        else:
            no_ai = score(case, rule_filters, rule_question)

        entry = {
            "name": case["name"],
            "category": case["category"],
            "message": message,
            "current": current,
            "expect": case.get("expect", {}),
            "expect_clarification": case.get("expect_clarification", False),
            "app": {
                "source": source,
                "counts_as_ai": source.startswith("OpenRouter"),
                "fell_back": source == "deterministic fallback",
                "handled_by_guard": source == "schema-aware validation",
                "filters": plain(ai_filters),
                "changes": ai_changes,
                "question": ai_question,
                "raw_model_reply": ai_raw,
                **score(case, ai_filters, ai_question),
            },
            "rule_based": {
                "filters": plain(rule_filters),
                "changes": rule_changes,
                "question": rule_question,
                **score(case, rule_filters, rule_question),
            },
            "no_ai_app_path": no_ai,
        }

        if guard_question:
            # The guard answered first, so the model was never asked. Ask it directly as well.
            try:
                calls_before = len(API_CALLS)
                llm_filters, llm_changes, llm_question = LLMFilterPlanner.plan(copy.deepcopy(current), message)
                entry["model_alone"] = {
                    "filters": plain(llm_filters),
                    "changes": llm_changes,
                    "question": llm_question,
                    "raw_model_reply": API_CALLS[-1]["raw"] if len(API_CALLS) > calls_before else None,
                    **score(case, llm_filters, llm_question),
                }
            except Exception as error:  # noqa: BLE001
                entry["model_alone"] = {"error": f"{type(error).__name__}: {redact(str(error))[:200]}"}

        details.append(entry)
        mark = "PASS" if entry["app"]["passed"] else "FAIL"
        print(f"[{index:2}/{len(cases)}] {mark}  {case['name']:<30} via {source}", flush=True)

    # ---------------------------- aggregate ----------------------------
    ai_cases = [d for d in details if d["app"]["counts_as_ai"]]
    fallbacks = [d for d in details if d["app"]["fell_back"]]
    guarded = [d for d in details if d["app"]["handled_by_guard"]]
    model_alone = [d for d in guarded if "model_alone" in d and "error" not in d["model_alone"]]

    per_category = defaultdict(lambda: {"ai": [], "rule_on_same_cases": [], "rule_all": [], "app_with_ai": [], "app_without_ai": []})
    for d in details:
        bucket = per_category[d["category"]]
        bucket["rule_all"].append(d["rule_based"]["passed"])
        bucket["app_without_ai"].append(d["no_ai_app_path"]["passed"])
        if not d["app"]["fell_back"]:
            bucket["app_with_ai"].append(d["app"]["passed"])
        if d["app"]["counts_as_ai"]:
            bucket["ai"].append(d["app"]["passed"])
            bucket["rule_on_same_cases"].append(d["rule_based"]["passed"])

    prompt_tokens = sum(call["prompt_tokens"] for call in API_CALLS)
    completion_tokens = sum(call["completion_tokens"] for call in API_CALLS)
    cost = prompt_tokens / 1e6 * PRICE_PER_M_INPUT + completion_tokens / 1e6 * PRICE_PER_M_OUTPUT

    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": settings.OPENROUTER_MODEL,
        "cases_total": len(details),
        "cases_scored_as_ai": len(ai_cases),
        "cases_fell_back": len(fallbacks),
        "cases_answered_by_safety_guard": len(guarded),
        "ai_planner_accuracy": rate([d["app"]["passed"] for d in ai_cases]),
        "rule_based_on_same_cases": rate([d["rule_based"]["passed"] for d in ai_cases]),
        "rule_based_all_cases": rate([d["rule_based"]["passed"] for d in details]),
        "app_with_ai_all_cases_excluding_fallbacks": rate([d["app"]["passed"] for d in details if not d["app"]["fell_back"]]),
        "app_without_ai_all_cases": rate([d["no_ai_app_path"]["passed"] for d in details]),
        "safety_guard_cases": rate([d["app"]["passed"] for d in guarded]),
        "model_alone_on_safety_guard_cases": rate([d["model_alone"]["passed"] for d in model_alone]),
        "per_category": {
            category: {key: rate(values) for key, values in buckets.items()}
            for category, buckets in sorted(per_category.items())
        },
        "api_usage": {
            "calls": len(API_CALLS),
            "of_which_preflight": preflight_calls,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "approx_cost_usd": round(cost, 4),
            "price_assumption_usd_per_million": {"input": PRICE_PER_M_INPUT, "output": PRICE_PER_M_OUTPUT},
        },
        "fallback_cases": [d["name"] for d in fallbacks],
    }

    failures = [
        {"name": d["name"], "category": d["category"], "message": d["message"], "mismatches": d["app"]["mismatches"]}
        for d in ai_cases if not d["app"]["passed"]
    ]
    model_alone_failures = [
        {"name": d["name"], "message": d["message"], "mismatches": d["model_alone"]["mismatches"]}
        for d in model_alone if not d["model_alone"]["passed"]
    ]

    args.output.write_text(json.dumps(
        {"summary": summary, "ai_failures": failures, "model_alone_failures": model_alone_failures, "details": details},
        indent=2,
    ) + "\n")

    # ---------------------------- report ----------------------------
    def fmt(r):
        return f"{r['passed']}/{r['total']} ({r['accuracy']:.0%})" if r["total"] else "n/a"

    print("\n=== AI planner accuracy ===")
    print(f"Model: {summary['model']}   cases: {summary['cases_total']}")
    print(f"Scored as AI (source starts with 'OpenRouter'): {summary['cases_scored_as_ai']}")
    print(f"Fell back to rules (NOT counted): {summary['cases_fell_back']} {summary['fallback_cases'] or ''}")
    print(f"Answered by safety guard before the AI (NOT counted as AI): {summary['cases_answered_by_safety_guard']}")
    print(f"\nAI planner:                         {fmt(summary['ai_planner_accuracy'])}")
    print(f"Rule-based, same cases:             {fmt(summary['rule_based_on_same_cases'])}")
    print(f"Rule-based, all cases:              {fmt(summary['rule_based_all_cases'])}")
    print(f"Whole app with AI (excl. fallback): {fmt(summary['app_with_ai_all_cases_excluding_fallbacks'])}")
    print(f"Whole app without AI:               {fmt(summary['app_without_ai_all_cases'])}")
    print(f"Safety guard on its cases:          {fmt(summary['safety_guard_cases'])}")
    print(f"AI model alone on guard cases:      {fmt(summary['model_alone_on_safety_guard_cases'])}")

    print("\nPer category (AI | rules on same cases | whole app with AI | whole app without AI):")
    for category, r in summary["per_category"].items():
        print(f"  {category:<10} {fmt(r['ai']):>12} | {fmt(r['rule_on_same_cases']):>12} | {fmt(r['app_with_ai']):>12} | {fmt(r['app_without_ai']):>12}")

    if failures:
        print("\nAI failures (expected vs actual):")
        for failure in failures:
            print(f"  - {failure['name']}: \"{failure['message']}\"")
            for field, diff in failure["mismatches"].items():
                print(f"      {field}: expected {diff['expected']!r}, got {diff['actual']!r}")
    if model_alone_failures:
        print("\nAI model alone, failures on guard cases:")
        for failure in model_alone_failures:
            print(f"  - {failure['name']}: {failure['mismatches']}")

    usage = summary["api_usage"]
    print(f"\nAPI calls: {usage['calls']} · tokens in/out: {usage['prompt_tokens']}/{usage['completion_tokens']} · approx cost ${usage['approx_cost_usd']}")
    print(f"Full results: {args.output}")


if __name__ == "__main__":
    main()
