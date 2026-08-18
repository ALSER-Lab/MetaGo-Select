# MetaGo Select benchmark

Measured on an Apple Silicon laptop against the complete 2,072,992-row demo
database. Each database scenario was run 12 times. The LLM planner was measured
with three representative prompts through OpenRouter using
`openai/gpt-4.1-mini`.

| Scenario | Matching rows | Median | p95 |
| --- | ---: | ---: | ---: |
| Balanced baseline, top 100 | 2,048,769 | 57.12 ms | 60.19 ms |
| Official complete references | 133 | 10.63 ms | 11.04 ms |
| Human-host evidence + fever | 1,589,691 | 897.11 ms | 909.89 ms |
| High-quality candidates | 32,846 | 17.33 ms | 17.90 ms |

LLM planning median: **1,937.41 ms**. Repeat with:

```bash
cd Backend
uv run python scripts/benchmark_metadata.py
```

Counts are dataset- and filter-dependent. `reference_suitability_score` is a
ranking heuristic, not a calibrated probability.

Symptom queries now propagate explicitly labeled evidence to assemblies with
the same species TaxID and record that scope in the export. Strict mode retains
only direct assembly evidence; balanced and broad progressively increase recall.
