from __future__ import annotations

import csv
import io
import json
import re
import time
from pathlib import Path

import duckdb
from django.conf import settings
from openai import OpenAI

from apps.conversations.domain.services import ConversationService
from apps.messages.domain.services import MessageService
from apps.metadata_filter.models import FilterSession


DEFAULT_FILTERS = {
    "confidence_mode": "balanced",
    "official_only": False,
    "levels": [],
    "min_reference_score": 0,
    "human_host_only": False,
    "symptoms": [],
    "organism_terms": [],
    "max_results": 100,
}

DEMO_SYMPTOMS = {
    "fever", "cough", "diarrhea", "pneumonia", "headache", "vomiting",
    "nausea", "fatigue", "rash", "meningitis", "abdominal pain",
}


class FilterPlanner:
    """Conservative conversational parser; unknown intent triggers a question."""

    @classmethod
    def update(cls, current: dict, message: str) -> tuple[dict, list[str], str | None]:
        filters = {**DEFAULT_FILTERS, **current}
        text = message.casefold().strip()
        changes = []

        for mode in ("strict", "balanced", "broad"):
            if re.search(rf"\b{mode}\b", text):
                filters["confidence_mode"] = mode
                changes.append(f"evidence mode → {mode}")

        if "official" in text and any(word in text for word in ("only", "strictly", "just")):
            filters["official_only"] = True
            changes.append("official references only")
        elif any(phrase in text for phrase in ("include candidates", "reference-like", "reference like", "not only official")):
            filters["official_only"] = False
            changes.append("include reference-like candidates")

        level_map = {
            "complete": "Complete Genome", "chromosome": "Chromosome",
            "scaffold": "Scaffold", "contig": "Contig",
        }
        mentioned_levels = [value for key, value in level_map.items() if re.search(rf"\b{key}s?\b", text)]
        if mentioned_levels:
            filters["levels"] = mentioned_levels
            changes.append("assembly level → " + ", ".join(mentioned_levels))

        score = re.search(r"(?:score|suitability)(?:\s+(?:of|at least|above|over|>=?))?\s*(\d{1,3})", text)
        if score:
            filters["min_reference_score"] = min(100, int(score.group(1)))
            changes.append(f"minimum suitability → {filters['min_reference_score']}")

        top = re.search(r"(?:top|first|limit(?: to)?)\s+(\d{1,5})", text)
        if top:
            filters["max_results"] = min(10_000, max(1, int(top.group(1))))
            changes.append(f"result limit → {filters['max_results']}")

        if any(phrase in text for phrase in ("human host", "infect humans", "human-associated", "human associated")):
            filters["human_host_only"] = True
            changes.append("require human-host evidence")
        elif "any host" in text:
            filters["human_host_only"] = False
            changes.append("do not require human-host evidence")

        found_symptoms = sorted(symptom for symptom in DEMO_SYMPTOMS if symptom in text)
        if found_symptoms:
            filters["symptoms"] = sorted(set(filters["symptoms"]) | set(found_symptoms))
            changes.append("symptoms → " + ", ".join(filters["symptoms"]))
        if any(phrase in text for phrase in ("clear symptoms", "remove symptoms", "no symptom filter")):
            filters["symptoms"] = []
            changes.append("cleared symptom filter")

        organism_match = re.search(r"(?:organism|species|name)\s+(?:contains|is|like)\s+[\"']?([a-z][a-z ._-]{2,50})", text)
        if organism_match:
            term = organism_match.group(1).strip(" .'")
            filters["organism_terms"] = [term]
            changes.append(f"organism name contains → {term}")

        if "reset" in text or "start over" in text:
            filters = DEFAULT_FILTERS.copy()
            changes = ["reset all filters"]

        follow_up = None
        if not changes:
            if not current:
                follow_up = "Should I use **strict**, **balanced**, or **broad** evidence, and do you want only official references or reference-like candidates too?"
            else:
                follow_up = "Which constraint should I change—organism, symptom, assembly level, human-host evidence, reference score, or evidence mode?"
        return filters, changes, follow_up


class LLMFilterPlanner:
    """OpenRouter planner constrained to supported metadata filters."""

    SCHEMA = {
        "type": "object",
        "properties": {
            "filters": {
                "type": "object",
                "properties": {
                    "confidence_mode": {"type": "string", "enum": ["strict", "balanced", "broad"]},
                    "official_only": {"type": "boolean"},
                    "levels": {"type": "array", "items": {"type": "string", "enum": ["Complete Genome", "Chromosome", "Scaffold", "Contig"]}},
                    "min_reference_score": {"type": "integer", "minimum": 0, "maximum": 100},
                    "human_host_only": {"type": "boolean"},
                    "symptoms": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
                    "organism_terms": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 10000},
                },
                "required": list(DEFAULT_FILTERS),
                "additionalProperties": False,
            },
            "should_query": {"type": "boolean"},
            "assistant_question": {"type": ["string", "null"]},
            "change_summary": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["filters", "should_query", "assistant_question", "change_summary"],
        "additionalProperties": False,
    }
    SYSTEM = """You are MetaGo Select's metadata-filter planner. Convert the conversational request into the complete supplied filter object. Preserve current values unless changed or reset. Ask one concise follow-up only when a scientifically important choice is ambiguous. Never invent columns, SQL, organisms, symptoms, or evidence. strict excludes low-confidence inference; balanced allows direct evidence and records without symptom evidence; broad permits explicitly labeled group inference. reference_suitability_score is a ranking heuristic, not a probability. human_host_only means EID2 evidence of occurrence in humans, not proof of disease causation. Symptom matching is literal against documented metadata."""

    @classmethod
    def configured(cls) -> bool:
        key = (settings.OPENROUTER_API_KEY or "").strip()
        return bool(key and key not in {"replace_this", "your_key_here"})

    @classmethod
    def plan(cls, current: dict, message: str) -> tuple[dict, list[str], str | None]:
        client = OpenAI(base_url=settings.OPENROUTER_BASE_URL, api_key=settings.OPENROUTER_API_KEY)
        response = client.chat.completions.create(
            model=settings.OPENROUTER_MODEL,
            messages=[
                {"role": "system", "content": cls.SYSTEM},
                {"role": "user", "content": json.dumps({"current_filters": {**DEFAULT_FILTERS, **current}, "user_message": message})},
            ],
            response_format={"type": "json_schema", "json_schema": {"name": "metadata_filter_plan", "strict": True, "schema": cls.SCHEMA}},
            temperature=0,
        )
        plan = json.loads(response.choices[0].message.content)
        filters = {**DEFAULT_FILTERS, **plan["filters"]}
        filters["symptoms"] = [str(item).casefold().strip() for item in filters["symptoms"] if str(item).strip()]
        filters["organism_terms"] = [str(item).casefold().strip() for item in filters["organism_terms"] if str(item).strip()]
        question = plan["assistant_question"] if not plan["should_query"] else None
        return filters, plan["change_summary"], question

    @classmethod
    def plan_with_fallback(cls, current: dict, message: str) -> tuple[dict, list[str], str | None, str]:
        if cls.configured():
            try:
                filters, changes, question = cls.plan(current, message)
                return filters, changes, question, f"OpenRouter · {settings.OPENROUTER_MODEL}"
            except Exception:
                pass
        filters, changes, question = FilterPlanner.update(current, message)
        return filters, changes, question, "deterministic fallback"


class MetadataQueryService:
    COLUMNS = [
        "assembly", "scientific_name", "species_tax_id", "organism_group", "level",
        "reference_suitability_score", "reference_suitability_tier", "official_reference",
        "human_host_evidence", "diseases", "symptoms", "confidence_tiers", "selection_reason",
    ]

    @classmethod
    def database_path(cls) -> Path:
        return Path(settings.METADATA_DATABASE_PATH)

    @classmethod
    def build_query(cls, filters: dict, *, count: bool = False) -> tuple[str, list]:
        where = ["1=1"]
        params = []
        if filters.get("official_only"):
            where.append("official_reference = TRUE")
        if filters.get("levels"):
            placeholders = ",".join("?" for _ in filters["levels"])
            where.append(f"level IN ({placeholders})")
            params.extend(filters["levels"])
        if filters.get("min_reference_score", 0):
            where.append("reference_suitability_score >= ?")
            params.append(filters["min_reference_score"])
        if filters.get("human_host_only"):
            where.append("human_host_evidence = TRUE")
        for term in filters.get("organism_terms", []):
            where.append("lower(scientific_name) LIKE ?")
            params.append(f"%{term.casefold()}%")
        for symptom in filters.get("symptoms", []):
            where.append("lower(coalesce(symptoms, '')) LIKE ?")
            params.append(f"%{symptom.casefold()}%")
        mode = filters.get("confidence_mode", "balanced")
        if mode == "strict":
            where.append("coalesce(confidence_tiers, '') NOT LIKE '%inferred_low%'")
        elif mode == "balanced":
            where.append("(confidence_tiers IS NULL OR confidence_tiers LIKE '%direct%')")

        select = "count(*)" if count else ", ".join(cls.COLUMNS)
        sql = f"SELECT {select} FROM genome_metadata WHERE {' AND '.join(where)}"
        if not count:
            sql += " ORDER BY official_reference DESC, reference_suitability_score DESC, assembly LIMIT ?"
            params.append(filters.get("max_results", 100))
        return sql, params

    @classmethod
    def execute(cls, filters: dict) -> tuple[list[dict], int, float]:
        start = time.perf_counter()
        if not cls.database_path().exists():
            raise RuntimeError("Metadata database is not installed. Run scripts/build_demo_database.py.")
        with duckdb.connect(str(cls.database_path()), read_only=True) as connection:
            count_sql, count_params = cls.build_query(filters, count=True)
            count = connection.execute(count_sql, count_params).fetchone()[0]
            sql, params = cls.build_query(filters)
            cursor = connection.execute(sql, params)
            columns = [item[0] for item in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        elapsed = (time.perf_counter() - start) * 1000
        return rows, count, elapsed

    @classmethod
    def export_csv(cls, filters: dict) -> str:
        rows, _, _ = cls.execute({**filters, "max_results": min(filters.get("max_results", 100), 10_000)})
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=cls.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()


class MetadataChatService:
    @classmethod
    def respond(cls, *, user, conversation_id: int, content: str) -> str:
        conversation = ConversationService.get_conversation(user=user, conversation_id=conversation_id)
        MessageService.create_message(conversation=conversation, role="user", content=content)
        session, _ = FilterSession.objects.get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
        filters, changes, follow_up, planner_source = LLMFilterPlanner.plan_with_fallback(session.filters, content)
        session.filters = filters
        session.filters["planner_source"] = planner_source

        if follow_up:
            reply = follow_up
        else:
            rows, count, elapsed = MetadataQueryService.execute(filters)
            session.last_result_count = count
            session.last_query_ms = elapsed
            preview = "\n".join(
                f"{index}. `{row['assembly']}` — {row['scientific_name']} (score {row['reference_suitability_score']})"
                for index, row in enumerate(rows[:5], 1)
            ) or "No records matched. Try broadening the evidence mode or lowering the score."
            reply = (
                f"Applied: **{'; '.join(changes) or 'updated conversational filters'}**.\n\n"
                f"Found **{count:,}** matching assemblies in **{elapsed:.1f} ms**; showing up to {filters['max_results']:,}.\n\n"
                f"{preview}\n\nUse **Download CSV** for the ranked accession list, or tell me what to narrow next."
            )
        reply += f"\n\n_Planner: {planner_source}_"
        session.save()
        MessageService.create_message(conversation=conversation, role="assistant", content=reply)
        return reply
