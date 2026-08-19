#!/usr/bin/env python3
"""Measure genome candidate recall at configured cutoffs using known positives."""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")

import django

django.setup()

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path, help="JSON array containing filters and expected_assemblies")
    parser.add_argument("--cutoffs", default="100,1000,10000", help="Comma-separated Recall@N cutoffs")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())
    cutoffs = sorted({int(item) for item in args.cutoffs.split(",")})
    hits = {cutoff: 0 for cutoff in cutoffs}
    details = []
    for index, case in enumerate(cases, 1):
        expected = set(case["expected_assemblies"])
        filters = {**DEFAULT_FILTERS, **case["filters"], "max_results": max(cutoffs)}
        rows, total, elapsed = MetadataQueryService.execute(filters)
        ranked = [row["assembly"] for row in rows]
        case_hits = {}
        for cutoff in cutoffs:
            found = bool(expected.intersection(ranked[:cutoff]))
            hits[cutoff] += int(found)
            case_hits[str(cutoff)] = found
        details.append({"case": case.get("name", index), "matches": total, "query_ms": round(elapsed, 2), "hits": case_hits})
    count = len(cases)
    print(json.dumps({
        "cases": count,
        "recall_at": {str(cutoff): round(hits[cutoff] / count, 4) if count else None for cutoff in cutoffs},
        "details": details,
    }, indent=2))


if __name__ == "__main__":
    main()
