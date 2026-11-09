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

# Controlled query expansion keeps recall behavior auditable. These are search
# concepts, not claims that every related term is equivalent to the symptom.
SYMPTOM_CONCEPTS = {
    "cough": {
        "close": ["dry cough", "productive cough", "whooping cough", "breathing difficulties"],
        "broad": ["respiratory infection", "pneumonia", "bronchitis", "bronchiolitis", "lung infection", "pulmonary"],
    },
    "fever": {
        "close": ["high fever", "low-grade fever", "episodic fever", "chills"],
        "broad": ["febrile", "pyrexia", "systemic infection", "sepsis"],
    },
    "diarrhea": {
        "close": ["diarrhoea", "watery diarrhea", "bloody diarrhea", "loose stool"],
        "broad": ["gastroenteritis", "enterocolitis", "intestinal infection"],
    },
    "vomiting": {
        "close": ["emesis", "nausea and vomiting"],
        "broad": ["gastroenteritis", "gastrointestinal infection"],
    },
    "headache": {
        "close": ["head pain", "cephalalgia"],
        "broad": ["meningitis", "brain inflammation", "neurologic infection"],
    },
    "rash": {
        "close": ["exanthem", "skin rash", "erythema"],
        "broad": ["dermatitis", "skin infection", "cutaneous"],
    },
}


# Everyday wording and spelling variants mapped to the catalog's symptom words. Symptom matching
# is literal, so "febrile illness" or "diarrhoea" would otherwise silently match far fewer records.
SYMPTOM_SYNONYMS = {
    "fever": ("fever", "fevers", "febrile", "febrile illness", "pyrexia", "high fever", "high temperature"),
    "cough": ("cough", "coughs", "coughing"),
    "diarrhea": ("diarrhea", "diarrhoea", "diarrheal", "diarrhoeal", "diarrheal disease", "diarrhoeal disease",
                 "the runs", "loose stool", "loose stools"),
    "pneumonia": ("pneumonia",),
    "headache": ("headache", "headaches", "head pain"),
    "vomiting": ("vomiting", "vomit", "throwing up", "emesis"),
    "nausea": ("nausea", "nauseous", "nauseated", "feeling sick"),
    "fatigue": ("fatigue", "tiredness", "exhaustion"),
    "rash": ("rash", "rashes", "skin rash", "skin rashes", "exanthem"),
    "meningitis": ("meningitis",),
    "abdominal pain": ("abdominal pain", "stomach pain", "stomach ache", "stomachache", "belly pain",
                       "abdominal cramps", "stomach cramps"),
}
_SYMPTOM_LOOKUP = {variant: canonical for canonical, variants in SYMPTOM_SYNONYMS.items() for variant in variants}


def normalize_symptoms(symptoms) -> list[str]:
    """Map synonyms to catalog symptom words; keep unknown terms as given (literal search)."""
    normalized = []
    for item in symptoms:
        term = str(item).casefold().strip()
        if term:
            normalized.append(_SYMPTOM_LOOKUP.get(term, term))
    return list(dict.fromkeys(normalized))


# Generic words are not organism names; as a name filter they match nothing (end-to-end test found
# "Complete genomes of bacteria linked to pneumonia" produced organism_terms ["bacteria"] -> empty library).
GENERIC_ORGANISM_TERMS = {
    "bacteria", "bacterium", "bacterial", "microbe", "microbes", "microbial", "microorganism", "microorganisms",
    "pathogen", "pathogens", "germ", "germs", "bug", "bugs", "organism", "organisms", "species", "genome", "genomes",
    "prokaryote", "prokaryotes", "infection", "infections",
}


def clean_organism_terms(terms) -> list[str]:
    cleaned = []
    for item in terms:
        term = str(item).casefold().strip()
        if term and term not in GENERIC_ORGANISM_TERMS:
            cleaned.append(term)
    return list(dict.fromkeys(cleaned))


RESET_PATTERN = re.compile(
    r"\b(start(ing)? over|start again|start from scratch|from scratch|reset( all| everything)?( (the )?filters)?"
    r"|clear (all|everything)( (the )?filters)?|clear all filters)\b"
)


def is_reset_only(message: str) -> bool:
    """True when the whole message is a reset request with nothing else to apply."""
    text = re.sub(r"[^a-z ]", " ", message.casefold())
    remainder = RESET_PATTERN.sub(" ", text)
    remainder = re.sub(r"\b(please|ok|okay|let s|lets|let us|can we|can you|just|and|now|everything|all)\b", " ", remainder)
    return bool(RESET_PATTERN.search(text)) and not remainder.strip()


class RequestScopeGuard:
    """Prevent real-world clues from being forced into incompatible metadata fields."""

    ANIMAL_PATTERNS = (
        r"\bdogs?\b", r"\bpupp(y|ies)\b", r"\bcats?\b", r"\bkittens?\b", r"\bpets?\b", r"\bcattle\b",
        r"\bcows?\b", r"\bcalf\b", r"\bcalves\b", r"\bpigs?\b", r"\bswine\b", r"\bpoultry\b",
        r"\bchickens?\b", r"\bhens?\b", r"\bducks?\b", r"\bhorses?\b", r"\bsheep\b", r"\bgoats?\b",
        r"\bfish\b", r"\bbirds?\b", r"\bveterinar", r"\bherds?\b", r"\bflocks?\b",
    )
    # Stronger than HUMAN_HEALTH_PATTERNS: "my dog" says nothing about a person being ill.
    ANIMAL_HUMAN_PATTERNS = (
        r"\bpeople\b", r"\bpersons?\b", r"\bhumans?\b", r"\bpatients?\b", r"\bfarmers?\b", r"\bworkers?\b",
        r"\bchild(ren)?\b", r"\bkids?\b", r"\bfamily\b", r"\bi (have|had|feel|got)\b", r"\bwe (have|had|feel|got)\b",
    )

    AGRICULTURAL_PATTERNS = (
        r"\bcrops?\b", r"\bharvest\b", r"\bplants?\b", r"\bfields?\b",
        r"\blivestock\b", r"\bsoil\b", r"\bwilting\b", r"\bblight\b",
    )
    HUMAN_HEALTH_PATTERNS = (
        r"\bmy\b", r"\bme\b", r"\bpeople\b", r"\bhuman\b", r"\bpatient",
        r"\bhair loss\b", r"\bvomit", r"\bcough", r"\bfever\b", r"\brash\b",
        r"\beyes? burn", r"\bheadache\b", r"\bdiarrh",
    )

    @classmethod
    def clarify(cls, message: str) -> str | None:
        text = message.casefold()
        agricultural = any(re.search(pattern, text) for pattern in cls.AGRICULTURAL_PATTERNS)
        if not agricultural:
            return cls.clarify_animal(text)
        human_health = any(re.search(pattern, text) for pattern in cls.HUMAN_HEALTH_PATTERNS)
        if human_health:
            return (
                "I found both a **human-health clue** and an **agricultural/environmental clue**. "
                "This catalog can filter documented pathogen metadata, but it does not represent crop failure as a human symptom. "
                "Are you investigating **one shared environmental/toxin exposure**, **an organism affecting both humans and plants**, or **two separate events**?"
            )
        return (
            "That sounds like an **agricultural or plant-health outcome**, which is not a human symptom in this catalog. "
            "Do you want to search for a plant pathogen, an environmental/toxin exposure, or organisms associated with a particular crop or host?"
        )

    @classmethod
    def clarify_animal(cls, text: str) -> str | None:
        if not any(re.search(pattern, text) for pattern in cls.ANIMAL_PATTERNS):
            return None
        if any(re.search(pattern, text) for pattern in cls.ANIMAL_HUMAN_PATTERNS):
            return (
                "I found both a **human-health clue** and an **animal-health clue**. "
                "Symptom labels in this catalog describe human illness, so I won't treat the animals' signs as human symptoms. "
                "Are you looking for **an organism that spreads between animals and people**, **only the human illness**, or **two separate events**?"
            )
        return (
            "That sounds like an **animal-health** problem. Symptom labels in this catalog describe human illness, "
            "so I won't treat it as a human symptom. Do you want **organisms that also infect people (zoonoses)**, "
            "a search by **organism name**, or something else?"
        )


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
    SYSTEM = """You are MetaGo Select's metadata-filter planner. Convert the conversational request into the complete supplied filter object. Preserve current values unless changed or reset. Ask one concise follow-up when a scientifically important choice is ambiguous. Never invent columns, SQL, organisms, symptoms, or evidence. Only put actual human clinical signs or symptoms in symptoms. Agricultural outcomes (for example crop failure, poor harvest, plant wilting), environmental observations, animal outcomes, and suspected toxin exposures are not human symptoms. If a clue has no compatible supplied filter field, do not force it into another field: preserve the current filters, set should_query false, and explain the missing metadata or ask which interpretation the user means. Mixed human and agricultural/environmental clues require clarification about a shared exposure, a cross-host organism, or separate events. strict excludes low-confidence inference; balanced allows direct evidence and records without symptom evidence; broad permits explicitly labeled group inference. reference_suitability_score is a ranking heuristic, not a probability. human_host_only means EID2 evidence of occurrence in humans, not proof of disease causation. Symptom matching is literal against documented metadata.
Field meanings: official_only true keeps only NCBI official reference genomes; a request to also include reference-like or candidate genomes sets official_only false and does not change confidence_mode. confidence_mode only controls how far symptom evidence is expanded.
Write symptoms with these catalog words when they fit: fever, cough, diarrhea, pneumonia, headache, vomiting, nausea, fatigue, rash, meningitis, abdominal pain (for example febrile -> fever, diarrhoea -> diarrhea, skin rash -> rash, throwing up -> vomiting).
organism_terms are only for named taxa; leave it empty for generic words such as bacteria, pathogens, germs or microbes. They are matched against full scientific names, so write the full name for abbreviations (for example E. coli -> escherichia coli, S. aureus -> staphylococcus aureus).
Illness in pets, livestock, fish, birds or other animals is not a human symptom: set should_query false and ask whether the user wants organisms that also infect people.
"Start over", "reset" or "clear everything" means every field returns to its default: confidence_mode balanced, official_only false, levels [], min_reference_score 0, human_host_only false, symptoms [], organism_terms [], max_results 100; then apply anything else in the same message."""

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
        filters["symptoms"] = normalize_symptoms(filters["symptoms"])
        dropped = {str(t).casefold().strip() for t in filters["organism_terms"]} - set(clean_organism_terms(filters["organism_terms"]))
        filters["organism_terms"] = clean_organism_terms(filters["organism_terms"])
        question = plan["assistant_question"] if not plan["should_query"] else None
        # Keep the reply honest: drop the model's notes about organism terms we removed above.
        changes = [
            change for change in plan["change_summary"]
            if not any(re.search(rf"\b{re.escape(term)}\b", change.casefold()) for term in dropped)
        ]
        return filters, changes, question

    @classmethod
    def plan_with_fallback(cls, current: dict, message: str) -> tuple[dict, list[str], str | None, str]:
        scope_question = RequestScopeGuard.clarify(message)
        if scope_question:
            return {**DEFAULT_FILTERS, **current}, [], scope_question, "schema-aware validation"
        if is_reset_only(message):
            return DEFAULT_FILTERS.copy(), ["reset all filters"], None, "schema-aware validation"
        if RESET_PATTERN.search(message.casefold()):
            # "Start over with ..." — plan the rest of the message from defaults, not the old state.
            current = {}
            message = re.sub(RESET_PATTERN.pattern, " ", message, flags=re.IGNORECASE).strip()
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
        "genus_tax_id", "genus_name", "family_tax_id", "family_name", "order_tax_id", "order_name",
        "human_host_evidence", "diseases", "symptoms", "confidence_tiers", "evidence_scope",
        "evidence_assemblies", "evidence_tax_ids", "query_relevance_score", "query_match_basis",
        "selection_reason",
    ]

    @classmethod
    def expanded_terms(cls, symptom: str, mode: str) -> tuple[list[str], list[str]]:
        exact = symptom.casefold().strip()
        concept = SYMPTOM_CONCEPTS.get(exact, {})
        symptom_terms = [exact]
        disease_terms = []
        if mode in {"balanced", "broad"}:
            symptom_terms.extend(concept.get("close", []))
        if mode == "broad":
            disease_terms.extend(concept.get("broad", []))
        return list(dict.fromkeys(symptom_terms)), list(dict.fromkeys(disease_terms))

    @classmethod
    def database_path(cls) -> Path:
        return Path(settings.METADATA_DATABASE_PATH)

    @classmethod
    def build_query(cls, filters: dict, *, count: bool = False, include_limit: bool = True) -> tuple[str, list]:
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
        mode = filters.get("confidence_mode", "balanced")
        exact_terms = []
        symptom_terms = []
        disease_terms = []
        for symptom in filters.get("symptoms", []):
            exact_terms.append(symptom.casefold().strip())
            expanded_symptoms, expanded_diseases = cls.expanded_terms(symptom, mode)
            symptom_terms.extend(expanded_symptoms)
            disease_terms.extend(expanded_diseases)
        symptom_terms = list(dict.fromkeys(symptom_terms))
        disease_terms = list(dict.fromkeys(disease_terms))
        if symptom_terms or disease_terms:
            evidence_clauses = []
            for term in symptom_terms:
                evidence_clauses.append("lower(coalesce(symptoms, '')) LIKE ?")
                params.append(f"%{term}%")
            for term in disease_terms:
                evidence_clauses.append("lower(coalesce(diseases, '')) LIKE ?")
                params.append(f"%{term}%")
            where.append(f"({' OR '.join(evidence_clauses)})")
        if mode == "strict":
            where.append("evidence_scope = 'direct_assembly'")
            where.append("coalesce(confidence_tiers, '') NOT LIKE '%inferred_low%'")
        elif mode == "balanced":
            where.append("evidence_scope IN ('direct_assembly', 'species_inference', 'none')")
            # Direct record evidence, or curated species-level knowledge (Wikidata / Disease Ontology).
            where.append("(confidence_tiers IS NULL OR confidence_tiers LIKE '%direct%' OR confidence_tiers LIKE '%curated%')")

        if count:
            select = "count(*)"
            score_params = []
        else:
            score_parts = []
            score_params = []
            for term in exact_terms:
                score_parts.append("CASE WHEN lower(coalesce(symptoms, '')) LIKE ? THEN 75 ELSE 0 END")
                score_params.append(f"%{term}%")
            for term in symptom_terms:
                if term not in exact_terms:
                    score_parts.append("CASE WHEN lower(coalesce(symptoms, '')) LIKE ? THEN 45 ELSE 0 END")
                    score_params.append(f"%{term}%")
            for term in disease_terms:
                score_parts.append("CASE WHEN lower(coalesce(diseases, '')) LIKE ? THEN 25 ELSE 0 END")
                score_params.append(f"%{term}%")
            evidence_score = f"greatest(0, {', '.join(score_parts)})" if score_parts else "0"
            score_sql = f"least(100, ({evidence_score}) + CASE evidence_scope WHEN 'direct_assembly' THEN 15 WHEN 'species_inference' THEN 5 WHEN 'genus_inference' THEN -10 ELSE 0 END)"
            basis_conditions = []
            if exact_terms:
                basis_conditions.append("WHEN " + " OR ".join("lower(coalesce(symptoms, '')) LIKE ?" for _ in exact_terms) + " THEN 'exact symptom evidence'")
                score_params.extend(f"%{term}%" for term in exact_terms)
            related = [term for term in symptom_terms if term not in exact_terms]
            if related:
                basis_conditions.append("WHEN " + " OR ".join("lower(coalesce(symptoms, '')) LIKE ?" for _ in related) + " THEN 'related symptom evidence'")
                score_params.extend(f"%{term}%" for term in related)
            if disease_terms:
                basis_conditions.append("WHEN " + " OR ".join("lower(coalesce(diseases, '')) LIKE ?" for _ in disease_terms) + " THEN 'related disease evidence'")
                score_params.extend(f"%{term}%" for term in disease_terms)
            basis_sql = "CASE " + " ".join(basis_conditions) + " ELSE 'metadata constraints' END" if basis_conditions else "'metadata constraints'"
            base_columns = [column for column in cls.COLUMNS if column not in {"query_relevance_score", "query_match_basis"}]
            select = f"{', '.join(base_columns)}, {score_sql} AS query_relevance_score, {basis_sql} AS query_match_basis"
        sql = f"SELECT {select} FROM genome_metadata WHERE {' AND '.join(where)}"
        if not count:
            sql += " ORDER BY query_relevance_score DESC, official_reference DESC, reference_suitability_score DESC, assembly"
            score_params.extend(params)
            if include_limit:
                sql += " LIMIT ?"
                score_params.append(filters.get("max_results", 100))
            return sql, score_params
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

    @classmethod
    def stream_csv(cls, filters: dict, *, all_matches: bool, accession_only: bool = False):
        sql, params = cls.build_query(filters, include_limit=not all_matches)
        if accession_only:
            sql = f"SELECT assembly FROM ({sql}) selected"
        connection = duckdb.connect(str(cls.database_path()), read_only=True)
        cursor = connection.execute(sql, params)
        columns = [item[0] for item in cursor.description]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(columns)
        yield output.getvalue()
        try:
            while True:
                rows = cursor.fetchmany(2000)
                if not rows:
                    break
                output.seek(0)
                output.truncate(0)
                writer.writerows(rows)
                yield output.getvalue()
        finally:
            connection.close()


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
                f"{index}. `{row['assembly']}` — {row['scientific_name']} "
                f"(reference score {row['reference_suitability_score']}; "
                f"relevance {row['query_relevance_score']}; "
                f"{row['query_match_basis']}; {row['evidence_scope'].replace('_', ' ')})"
                for index, row in enumerate(rows[:5], 1)
            ) or "No records matched. Try broadening the evidence mode or lowering the score."
            expansion_note = {
                "strict": "exact, direct assembly evidence only",
                "balanced": "exact and closely related evidence, including labeled species-level candidates",
                "broad": "exact, related symptom, related disease, and lower-priority genus evidence for maximum recall",
            }[filters["confidence_mode"]]
            reply = (
                f"Applied: **{'; '.join(change.strip().rstrip('.') for change in changes) or 'updated conversational filters'}**.\n\n"
                f"Found **{count:,}** matching assemblies in **{elapsed:.1f} ms**; showing up to {filters['max_results']:,}.\n\n"
                f"Evidence behavior: **{filters['confidence_mode']}** — {expansion_note}.\n\n"
                f"{preview}\n\nUse **Download CSV** for the ranked accession list, or tell me what to narrow next."
            )
        reply += f"\n\n_Planner: {planner_source}_"
        session.save()
        MessageService.create_message(conversation=conversation, role="assistant", content=reply)
        return reply
