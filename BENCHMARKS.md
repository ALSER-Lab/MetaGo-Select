# MetaGo Select benchmark

Measured on an Apple Silicon laptop against the complete 2,072,992-row demo
database. Each database scenario was run 12 times. The LLM planner was measured
with three representative prompts through OpenRouter using
`openai/gpt-4.1-mini`.

| Scenario | Matching rows | Median | p95 |
| --- | ---: | ---: | ---: |
| Unfiltered top 100 | 2,072,894 | 27.85 ms | 29.58 ms |
| Official complete references | 133 | 8.26 ms | 8.55 ms |
| Human-host evidence + fever | 44 | 8.19 ms | 8.54 ms |
| High-quality candidates | 34,282 | 9.91 ms | 10.37 ms |

LLM planning median: **1,942.54 ms** (individual requests: 2,828.23,
1,583.68, and 1,942.54 ms). Repeat with:

```bash
cd Backend
uv run python scripts/benchmark_metadata.py
```

Counts are dataset- and filter-dependent. `reference_suitability_score` is a
ranking heuristic, not a calibrated probability.
