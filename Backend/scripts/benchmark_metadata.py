#!/usr/bin/env python3
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")
import django
django.setup()

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, LLMFilterPlanner, MetadataQueryService


SCENARIOS = {
    "baseline_top100": DEFAULT_FILTERS,
    "strict_official_complete": {**DEFAULT_FILTERS, "confidence_mode": "strict", "official_only": True, "levels": ["Complete Genome"]},
    "human_fever": {**DEFAULT_FILTERS, "confidence_mode": "broad", "human_host_only": True, "symptoms": ["fever"]},
    "high_quality_candidates": {**DEFAULT_FILTERS, "min_reference_score": 80, "max_results": 500},
}


def main():
    report = {"database_rows": 2_072_992, "query_benchmarks": {}, "llm_planner": {}}
    for name, filters in SCENARIOS.items():
        timings, count = [], 0
        for _ in range(12):
            _, count, elapsed = MetadataQueryService.execute(filters)
            timings.append(elapsed)
        report["query_benchmarks"][name] = {
            "matches": count,
            "median_ms": round(statistics.median(timings), 2),
            "p95_ms": round(sorted(timings)[int(len(timings) * .95) - 1], 2),
        }

    prompts = [
        "Strict human-associated complete genomes with fever, top 20",
        "Now broaden that to include inferred evidence and diarrhea",
        "Only official references with a suitability score above 80",
    ]
    current = {}
    timings = []
    for prompt in prompts:
        started = time.perf_counter()
        current, _, _ = LLMFilterPlanner.plan(current, prompt)
        timings.append((time.perf_counter() - started) * 1000)
    report["llm_planner"] = {
        "model": __import__("django.conf").conf.settings.OPENROUTER_MODEL,
        "requests": len(prompts),
        "median_ms": round(statistics.median(timings), 2),
        "individual_ms": [round(item, 2) for item in timings],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
