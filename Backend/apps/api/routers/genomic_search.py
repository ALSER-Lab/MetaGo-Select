from __future__ import annotations

import csv
import io
import json
import re
import time
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import requests

from django.conf import settings
from ninja import File, Form, Router, Schema, UploadedFile


router = Router(tags=["Genomic search experiments"])

DATASETS = {
    "direct": "comprehensive_direct_only_associations.csv",
    "comprehensive": "comprehensive_reference_disease_symptom_associations.csv",
    "assemblies": "comprehensive_reference_genomes_with_human_host_evidence.csv",
}
METHODS = {"token_overlap", "weighted_fields", "fuzzy_text"}
TOKEN_RE = re.compile(r"[a-z0-9]+")


class SearchInput(Schema):
    query: str = ""
    symptoms: str = ""
    specimen_context: str = ""
    methods: str = "weighted_fields"
    dataset: str = "comprehensive"
    row_limit: int = 0
    result_limit: int = 10
    use_llm: bool = False


EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "host": {"type": ["string", "null"]},
        "specimen_type": {"type": ["string", "null"]},
        "symptoms": {"type": "array", "items": {"type": "string"}},
        "collection_context": {"type": "array", "items": {"type": "string"}},
        "suspected_categories": {"type": "array", "items": {"type": "string"}},
        "key_terms": {"type": "array", "items": {"type": "string"}},
        "uncertainties": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "host",
        "specimen_type",
        "symptoms",
        "collection_context",
        "suspected_categories",
        "key_terms",
        "uncertainties",
    ],
}


def _tokens(value: str) -> set[str]:
    return {token for token in TOKEN_RE.findall((value or "").lower()) if len(token) > 1}


def _dataset_path(dataset: str) -> Path:
    filename = DATASETS.get(dataset)
    if not filename:
        raise ValueError("Unknown dataset selection.")
    path = Path(settings.BIO_TEST_DATASET_DIR).expanduser() / filename
    if not path.is_file():
        raise FileNotFoundError(
            f"Dataset not found: {path}. Set BIO_TEST_DATASET_DIR to the Bio-Test outputs directory."
        )
    return path


def _load_rows(dataset: str, row_limit: int) -> list[dict[str, str]]:
    with _dataset_path(dataset).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for index, row in enumerate(reader):
            if row_limit > 0 and index >= row_limit:
                break
            rows.append(row)
        return rows


def _score(row: dict[str, str], query: str, method: str) -> tuple[float, list[str]]:
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0, []

    fields = {
        "symptom": row.get("symptom_name") or row.get("symptoms", ""),
        "disease": row.get("disease_name") or row.get("diseases", ""),
        "organism": " ".join(
            [row.get("Scientific name", ""), row.get("Organism group", "")]
        ),
        "context": " ".join(
            [
                row.get("Host", ""),
                row.get("Host disease", ""),
                row.get("Isolation source", ""),
                row.get("Source type", ""),
            ]
        ),
    }
    field_tokens = {name: _tokens(value) for name, value in fields.items()}
    matched = sorted(query_tokens & set().union(*field_tokens.values()))

    if method == "token_overlap":
        score = len(matched) / len(query_tokens)
    elif method == "weighted_fields":
        weights = {"symptom": 4.0, "disease": 3.0, "organism": 2.0, "context": 1.5}
        numerator = sum(
            weights[name] * len(query_tokens & tokens)
            for name, tokens in field_tokens.items()
        )
        denominator = len(query_tokens) * sum(weights.values())
        score = numerator / denominator if denominator else 0.0
    elif method == "fuzzy_text":
        normalized_query = " ".join(sorted(query_tokens))
        ratios = [
            SequenceMatcher(None, normalized_query, " ".join(sorted(tokens))).ratio()
            for tokens in field_tokens.values()
            if tokens
        ]
        score = 0.65 * (len(matched) / len(query_tokens)) + 0.35 * max(ratios or [0.0])
    else:
        raise ValueError(f"Unsupported method: {method}")
    return score, matched


def _rank(rows: list[dict[str, str]], query: str, method: str, limit: int) -> list[dict]:
    grouped: dict[str, dict] = {}
    for row in rows:
        score, matched = _score(row, query, method)
        if score <= 0:
            continue
        assembly = row.get("Assembly", "") or "unknown"
        current = grouped.get(assembly)
        if current is None or score > current["score"]:
            grouped[assembly] = {
                "assembly": assembly,
                "scientific_name": row.get("Scientific name", ""),
                "organism_group": row.get("Organism group", ""),
                "disease": row.get("disease_name") or row.get("diseases", ""),
                "symptom": row.get("symptom_name") or row.get("symptoms", ""),
                "confidence_tier": row.get("confidence_tier") or row.get("confidence_tiers", ""),
                "evidence_source": row.get("evidence_source") or row.get("evidence_sources", ""),
                "score": score,
                "matched_terms": matched,
            }
    ranked = sorted(grouped.values(), key=lambda item: (-item["score"], item["assembly"]))
    for item in ranked[:limit]:
        item["score"] = round(item["score"], 4)
    return ranked[:limit]


def _inspect_fastq(upload: UploadedFile | None) -> dict | None:
    if upload is None:
        return None
    max_bytes = settings.BIO_TEST_MAX_UPLOAD_MB * 1024 * 1024
    if upload.size and upload.size > max_bytes:
        raise ValueError(f"Upload exceeds the {settings.BIO_TEST_MAX_UPLOAD_MB} MB experiment limit.")
    raw = upload.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(f"Upload exceeds the {settings.BIO_TEST_MAX_UPLOAD_MB} MB experiment limit.")
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    looks_fastq = len(lines) >= 4 and lines[0].startswith("@") and lines[2].startswith("+")
    reads = len(lines) // 4 if looks_fastq else 0
    lengths = [len(lines[i]) for i in range(1, len(lines), 4)] if looks_fastq else []
    return {
        "name": Path(upload.name).name,
        "bytes": len(raw),
        "format": "FASTQ" if looks_fastq else "unknown",
        "reads_inspected": reads,
        "mean_read_length": round(sum(lengths) / len(lengths), 1) if lengths else None,
        "retained": False,
        "sequence_used_for_ranking": False,
    }


def _interpret_metadata(description: str) -> dict:
    prompt = (
        "Extract only facts explicitly stated by the user into the supplied schema. "
        "Do not diagnose, propose an organism, or fill missing facts. Use null or an "
        "empty list when information is absent. Preserve symptom and collection wording.\n\n"
        f"User description:\n{description}"
    )
    response = requests.post(
        f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
        json={
            "model": settings.OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": EXTRACTION_SCHEMA,
            "options": {"temperature": 0},
        },
        timeout=45,
    )
    response.raise_for_status()
    content = response.json().get("message", {}).get("content", "")
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("The local model returned an invalid metadata object.")
    return parsed


def _interpretation_query(interpreted: dict) -> str:
    values = [interpreted.get("host"), interpreted.get("specimen_type")]
    for field in ("symptoms", "collection_context", "suspected_categories", "key_terms"):
        value = interpreted.get(field, [])
        if isinstance(value, list):
            values.extend(str(item) for item in value)
    return " ".join(str(value).strip() for value in values if value and str(value).strip())


@router.get("/options")
def options(request):
    return {
        "success": True,
        "data": {
            "methods": sorted(METHODS),
            "datasets": list(DATASETS),
            "dataset_directory": str(Path(settings.BIO_TEST_DATASET_DIR).expanduser()),
            "max_upload_mb": settings.BIO_TEST_MAX_UPLOAD_MB,
        },
        "error": None,
    }


@router.post("/run")
def run_search(
    request,
    payload: Form[SearchInput],
    sample: File[UploadedFile] = None,
):
    if not request.user.is_authenticated:
        return 401, {"success": False, "data": None, "error": {"message": "Authentication required"}}
    try:
        methods = [item.strip() for item in payload.methods.split(",") if item.strip()]
        if not methods or any(method not in METHODS for method in methods):
            raise ValueError("Select one or more supported methods.")
        combined_query = " ".join(
            value.strip() for value in [payload.query, payload.symptoms, payload.specimen_context] if value.strip()
        )
        if not combined_query:
            raise ValueError("Provide symptoms, specimen context, or other known information.")
        interpretation = None
        interpretation_error = None
        ranking_query = combined_query
        if payload.use_llm:
            try:
                interpretation = _interpret_metadata(combined_query)
                extracted_query = _interpretation_query(interpretation)
                if extracted_query:
                    ranking_query = extracted_query
            except (requests.RequestException, ValueError, KeyError) as exc:
                interpretation_error = f"Local interpretation unavailable; raw text fallback used ({type(exc).__name__})."
        rows = _load_rows(payload.dataset, max(0, payload.row_limit))
        fastq = _inspect_fastq(sample)
        runs = []
        for method in methods:
            started = time.perf_counter()
            results = _rank(rows, ranking_query, method, min(max(payload.result_limit, 1), 50))
            elapsed_ms = (time.perf_counter() - started) * 1000
            runs.append(
                {
                    "method": method,
                    "elapsed_ms": round(elapsed_ms, 3),
                    "rows_scanned": len(rows),
                    "results": results,
                }
            )
        return {
            "success": True,
            "data": {
                "query": combined_query,
                "ranking_query": ranking_query,
                "interpretation": interpretation,
                "interpretation_error": interpretation_error,
                "interpreter": settings.OLLAMA_MODEL if payload.use_llm else None,
                "dataset": payload.dataset,
                "runs": runs,
                "sample": fastq,
                "research_use_only": True,
                "limitations": [
                    "Rankings are metadata associations, not diagnoses.",
                    "The uploaded sequence is inspected and discarded but is not yet used for ranking.",
                    "Low-confidence organism-group inferences may be present in the comprehensive dataset.",
                ],
            },
            "error": None,
        }
    except (ValueError, FileNotFoundError) as exc:
        return 400, {"success": False, "data": None, "error": {"message": str(exc)}}
