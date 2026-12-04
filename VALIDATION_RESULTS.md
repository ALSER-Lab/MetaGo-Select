# MetaGo-Select — Validation Results

**Run date:** 2026-11-08, 9:43 PM ET (2026-11-09 02:43 UTC)
**Code version:** commit `46b538f` (2026-08-19, merge of PR #12 "additional remote enrichment providers")
**Environment:** Linux aarch64 · Python 3.13.16 · Django 6.0.2 · DuckDB 1.5.5 · Node 22.23.4

---

## Summary

| Check | What it tells you | Result |
| --- | --- | --- |
| Django system check | The backend is configured correctly | ✅ No issues |
| Migration check | The database schema matches the code | ✅ No missing migrations |
| Backend test suite | The filter logic, enrichment, AI-plan validation and API behave as designed | ✅ **35 / 35 passed** |
| Frontend lint (ESLint) | Code style and common mistakes | ✅ Passed |
| Frontend type check (TypeScript) | Type errors in the UI code | ✅ Passed |
| Frontend test suite (Vitest) | API client behaviour | ✅ **3 / 3 passed** |
| AI planner accuracy | Whether plain-English requests become the right filters | ✅ **AI 34 / 41 correct (83%) vs. rule-based 21 / 41 (51%)**; second run 33 / 41 (80%) (see [below](#ai-planner-accuracy-test)) |
| AI model comparison | Whether a different AI model would do better | ✅ **6 models: 66%–92%**; all fail the same 2 follow-ups (see [below](#ai-model-comparison)) |
| Kraken 2 benchmark (simulated samples) | Whether a real genome matcher still finds the right bacteria in a MetaGo library | ✅ **Tiered: 45/45 found, 58% fewer false alarms; MetaGo-only: 39/45** (see [below](#kraken-2-benchmark-does-a-metago-library-still-find-the-right-bacteria)) |
| End-to-end per AI model | Whether each model's request builds a good library | ✅ **All 6 models: 87% kept at ~1% size** after fixing an empty-library bug (see [below](#end-to-end-per-model-request--library-execution-accuracy)) |
| Live NCBI check (demo file) | Real genome IDs are found; a fake one is not invented | ✅ **6 / 6 correct** (see [below](#live-ncbi-check-on-the-demo-file)) |
| Database rebuild | A reproducible copy of the 2,072,992-genome catalog | ✅ **Rebuilt from public NCBI metadata** (see [below](#database-rebuild-v2)) |
| Recall@N (species level) | Whether the well-known causes of a symptom come back | ⚠️ **Common symptoms: 25 / 26 in top 1,000. Rare symptoms: 5 / 19** (see [below](#recalln-does-the-right-answer-show-up)) |
| Label check | Whether the symptom labels are true | ⚠️ **40 / 40 match their NCBI text, but 11 / 40 come from animal samples**; Disbiome covers too few pairs to judge (see [below](#label-check-are-the-symptom-labels-true)) |

> **Update, 2026-11-08 late evening:** the problems in this table were fixed on branch `fixes/validation-findings` and every check was rerun. See [After the fixes](#after-the-fixes-before--after) and [Progress timeline](#progress-timeline). The table above is the **before** state.

**In plain terms (before fixes):** the software works, and the AI understands most requests. On a database rebuilt from public NCBI metadata, searches for the common symptoms (pneumonia, diarrhea, meningitis, fever) bring back the textbook causes. Searches for rare symptoms (cough, vomiting, abdominal pain, rash) mostly don't, because NCBI records rarely mention those symptoms. Two concrete fixes came out of this: follow-up instructions to the AI, and labels taken from animal samples.

---

## Kraken 2 benchmark: does a MetaGo library still find the right bacteria?

**Why:** the library tests check a *list*. This test runs a real genome matcher on DNA where the answer is known, which is the simulated-community method used by CAMI (Sczyrba et al. 2017; Meyer et al. 2022) and Ye et al. 2019. It shows directly whether cutting the reference library down cuts out the right answer.

**Method** (`scripts/benchmark_kraken2.py`, results in `kraken2_benchmark_results.json`, run 2026-11-09 on an M1 MacBook, 16 GB RAM, Kraken 2.17 via Homebrew):
- **Known samples:** for each of the 8 symptoms, 3,000 simulated 150-letter reads (0.5% errors, both strands) per answer-key species. Each species' reads come from a **different assembly than its reference genome**, so the answer is not simply copied. Species without a complete genome in the catalog were skipped: *Mycoplasma pneumoniae*, *Bordetella pertussis*, *Brucella*, *Rickettsia*, *Helicobacter pylori*, *Borreliella*. That leaves 45 true species in all.
- **Libraries** (one reference genome per species):
  - **FULL**: all 258 catalog species with a complete genome. This stands in for "search everything"; it is not all 2 million genomes.
  - **METAGO**: the species in the MetaGo-Select library for "<symptom>, complete genomes" (balanced).
  - **TIERED**: METAGO first, then the reads it leaves unclassified are searched against FULL. This was suggested during review as "start strict, then search only what's left".
- A species counts as reported at 50 or more reads.

| Library | Database size | Build time | True species found | False species reported | Reads on the right species | Reads on a wrong species |
| --- | --- | --- | --- | --- | --- | --- |
| FULL | 1.55 GB | 196 s | 45 / 45 | 62 | 71.1% | 10.2% |
| METAGO only | 55–450 MB (4–29% of FULL, median 7.5%) | 10–52 s | 39 / 45 | 20 | 69.1% | 2.9% |
| **TIERED** | small database first, then FULL for leftovers | | **45 / 45** | **26** | **82.6%** | 5.3% |

Averages are across the 8 symptoms. Classification took 0.1–0.3 s per sample with METAGO vs 0.4–0.8 s with FULL.

**What this shows**
- **When the right species are in the MetaGo library** (pneumonia, diarrhea, meningitis, fever), Kraken 2 finds all of them with a database **4–30× smaller**, and with **fewer false alarms and fewer misassigned reads**. For meningitis, false species fell from 13 to 1 and correct reads rose from 63% to 86%. This matches Nasko et al. 2018: fewer near-relatives in the database means less confusion.
- **When the library cuts a true species** (cough, vomiting, abdominal pain, rash: 6 species cut in all), Kraken 2 mostly leaves those reads **unclassified rather than mislabelling them**: wrong-species reads stayed at 0.1–6%. That is what makes tiered search work.
- **Tiered search found 45/45**, like FULL, with 58% fewer false species (26 vs 62) and more reads on the right species (83% vs 71%).
- **Where tiered can be worse than searching everything:** a cut species with a close relative in tier 1 can be mislabelled before it reaches tier 2. Of the 6 cut species, 5 went 96–100% unclassified in tier 1 and tiered matched FULL within 2 points. ***Salmonella enterica*** (vomiting case, with *E. coli* in tier 1) had 14% of its reads mislabelled in tier 1, and tiered got **73% of its reads right vs 85% for FULL**. MetaGo-only search never finds a cut species at all (39/45).
- **Tiered still needs the full database** for the second pass, so its main gain is accuracy (fewer false alarms), not memory. The memory and build-time saving applies when only the small library is used.
- **Recommendation:** export MetaGo libraries as tier 1 and the remaining catalog as tier 2, and run the genome matcher on tier 2 only for reads tier 1 leaves unclassified.

**Limits:** simulated reads (no host DNA, uniform abundance, simple error model); one genome per species; FULL is 258 species, not the full catalog or a standard Kraken database; 45 true species from a self-written answer key; one run. The memory saving is approximated by database size, since Kraken 2 loads the whole database. Peak memory was not measured separately. Homebrew's macOS Kraken 2 build is single-threaded, so absolute times are slower than on Linux.

**Footprint:** about 8.7 GB of genomes and databases were written to a temporary folder outside the project and deleted afterwards. Kraken 2 and its two new Homebrew dependencies (gperftools, libomp) were uninstalled after the run.

---

## End-to-end per model: request → library ("execution accuracy")

**Why:** the AI test scores the *settings* each model writes. What matters for Sam is the *library* those settings build. Scoring outcomes instead of plans is the "execution accuracy" idea from BIRD (Li et al. 2023). `scripts/evaluate_end_to_end.py` sends 16 requests (8 symptoms × an explicit and a casual phrasing, `end_to_end_cases.json`) through the real planner of each model. It then builds each library and scores its size and how many answer-key species it keeps. Only OpenRouter answers count. Results are in `end_to_end_results.json`.

**It caught a bug the settings test missed.** For "Complete genomes of bacteria linked to pneumonia", **Gemini 2.5 Flash** (the new default) put `bacteria` into the organism-name filter. No species is named "bacteria", so **every explicit request returned an empty library: 0 species kept.** Gemini's overall score was 41/90 (46%). Fix: generic words (bacteria, pathogens, germs, microbes…) are now dropped from organism filters (`clean_organism_terms` in `services.py`, plus a prompt line and a regression test; 43/43 tests pass). The AI tests were rerun with no regressions: 44/44 and 17/18.

| Model (after fix) | Explicit requests: kept · median library | Casual requests: kept · median library |
| --- | --- | --- |
| Gemini 2.5 Flash | 39/45 (87%) · 1.1% | 39/45 (87%) · 61% |
| GPT-4.1-mini | 39/45 (87%) · 1.1% | 39/45 (87%) · 61% |
| GPT-4.1 | 39/45 (87%) · 1.1% | 39/45 (87%) · 61% |
| Claude Haiku 4.5 | 39/45 (87%) · 1.1% | 39/45 (87%) · 61% |
| Claude Sonnet 4.5 | 20/21 · 1.1% (5 API fallbacks excluded) | 39/45 (87%) · 61% |
| GPT-4.1-nano | 39/45 (87%) · 1.2% | 39/45 (87%) · 61% |
| *Hand-picked settings (balanced + complete)* | *39/45 (87%) · 1.1%* | |

**What this shows**
- After the fix, **every model builds libraries as good as hand-picked settings** for explicit requests: about 99% smaller, keeping 87% of the right species. Model choice matters much less for the outcome than for the wording of the settings.
- **Casual requests ("My patients have pneumonia…") give libraries about 60× larger**, because no model adds "complete genomes" unless asked. Recommendation: suggest complete genomes automatically when a library would exceed a size threshold.

---

## Library size vs. right bacteria kept (search-mode trade-off)

**Why this test:** MetaGo-Select's output is not an answer. It is a **smaller reference library** that a downstream genome matcher (for example Kraken 2) searches. What matters is how much smaller the library gets, and whether the right bacteria are still in it. A bacterium cut from the library can never be found downstream. Published work shows smaller, focused libraries matter for accuracy, not just speed: as RefSeq grew, fewer reads could be classified at species level (Nasko et al. 2018).

**Method:** same 8 symptoms and 45 textbook-cause species as Recall@N, but scored on the **full exported library** (every matching genome, not the top N). `evaluate_species_recall.py` now reports this as `full_library` per symptom and mode (`recall_species_results_v2.json`). Run on the v2.1 database (after fixes).

| Search setting | Median library size (share of 2,072,992) | Right species kept |
| --- | --- | --- |
| Strict | 0.01% | 30 / 45 (67%): too many cut |
| Balanced | 61% | 39 / 45 (87%) |
| Broad | 77% | 40 / 45 (89%) |
| **Balanced + complete genomes** | **1.1%** | **39 / 45 (87%)** |
| **Broad + complete genomes** | **1.2%** | **40 / 45 (89%)** |

**What this shows**
- **No mode alone gives a small *and* safe library.** Strict is tiny but cuts a third of the right species. Balanced and broad keep most of them but barely shrink the library, because species-level evidence pulls in every genome of a large species (for example about 600,000 *Salmonella*) when any of them mentions the symptom.
- **Mode + "complete genomes only" is the sweet spot:** about 99% smaller, still keeping 87–89% of the right species.
- **Product implication:** consider defaulting to complete genomes, or suggesting it when a library would exceed a size threshold. For a genome matcher, one or a few good genomes per species may also be enough. Choosing representatives per species is a natural next feature.
- Only the AI-planner tests depend on the OpenRouter model. This test, Recall@N, the label checks and the NCBI check start from fixed search settings, so changing the model does not affect them.

---

## After the fixes (before → after)

Each fix targets a problem that a validation test found. Every check was then rerun.

| Check | Before | After | What changed |
| --- | --- | --- | --- |
| Backend tests | 35 / 35 | **42 / 42** | 7 new regression tests, one per fix |
| AI test, same 44 questions, GPT-4.1-mini (whole app) | 37 / 44 (84%) | **43 / 44 (98%)** | Fixes below |
| AI test, same 44 questions, Gemini 2.5 Flash (new default) | 39 / 44 (89%) | **44 / 44 (100%)** | Fixes below + model switch |
| **AI test, 18 *new* questions never used while fixing** | 10 / 18 (56%) old code, GPT-4.1-mini | **17 / 18 (94%)** Gemini · **16 / 18 (89%)** GPT-4.1-mini | Honest check against overfitting |
| Right bacteria, common symptoms (top 1,000, balanced) | 25 / 26 | 25 / 26 | Unchanged |
| Right bacteria, rare symptoms (top 1,000, balanced) | 5 / 19 (26%) | **13 / 19 (68%)** | Curated symptom knowledge added |
| Right bacteria, all 8 symptoms (top 1,000, balanced) | 30 / 45 (67%) | **38 / 45 (84%)** | |
| Labels from animal samples (random 40) | 11 / 40 | **0 / 40** | Human-host records only |
| Labels matching their NCBI text (random 40) | 40 / 40 | 40 / 40 | Unchanged |
| Live NCBI check | 6 / 6 | 6 / 6 | Unchanged |

**The fixes** (branch `fixes/validation-findings`):
1. **"Start over" really resets.** A message that is only a reset ("start over", "reset filters", "clear everything") now returns every setting to its default in code, without asking the AI. "Start over with …" plans the rest of the message from the defaults. The AI's instructions also list the default values.
2. **Synonyms map to catalog words.** "febrile" → fever, "diarrhoea" → diarrhea, "skin rash" → rash, "throwing up" → vomiting, and so on (`SYMPTOM_SYNONYMS` in `services.py`). The AI is also told the catalog's words and to write full species names ("E. coli" → *Escherichia coli*).
3. **"Include candidates" changes the right setting.** The instructions now explain what `official_only` means, separately from the evidence mode.
4. **Animals are no longer treated as people.** The keyword safety check now recognises pets, livestock, poultry, fish and birds and asks a question instead of searching. Mixed animal + human requests ask about organisms that spread between animals and people.
5. **Default model is now `google/gemini-2.5-flash`** (`config/django/base.py`, `.env.example`, README; the local `Backend/.env` model line was updated too).
6. **Symptom labels come only from human-host records** (`prepare_database_inputs.py`).
7. **Curated symptom knowledge for rare symptoms.** `scripts/fetch_symptom_knowledge.py` builds `species_symptom_knowledge.csv` (273 taxa) from **Wikidata** (982 disease–symptom–organism links) and the **Human Disease Ontology** (47 links), both CC0. `build_demo_database.py --species-knowledge` adds it as species- or genus-level evidence tagged `curated_*_knowledge`. It is never treated as direct evidence about a single genome. Balanced mode accepts it (`services.py`). Strict mode still uses only direct genome evidence, so strict results are unchanged.

**Read these numbers carefully**
- **The 44 original questions were used to design the fixes**, so the 98–100% scores on them are optimistic. The **18 held-out questions** (`planner_cases_holdout.json`, written after the fixes and run on both old and new code) are the fair comparison: **56% → 89–94%**.
- **The rare-symptom gain is partly expected.** Wikidata and my answer key both draw on standard medical knowledge, so they overlap. The gain shows the tool now *uses* that knowledge. It is not independent proof that the knowledge is complete. Some Wikidata links are animal diseases (for example *Mycobacterium avium* → paratuberculosis in cattle). These are tagged by source and could be filtered further.
- Remaining AI misses: "what have you got?" still runs a search instead of asking (both models), and GPT-4.1-mini asked a question for "tick-borne rash illness in people" when it should have searched.
- Results files: `planner_results_v2_*.json`, `planner_results_holdout_v2_*.json`, `recall_species_results_v2.json`. The "before" files are kept unchanged.
- API cost of the fix round: about $0.10. The whole evening: about $0.55.

---

## Progress timeline

The story of this validation, for the presentation:

| When (2026-11-08, ET) | Step | Result |
| --- | --- | --- |
| 9:43 PM | Ran the existing code tests | 35 + 3 pass, but they only show the code does what it was designed to do |
| 10:04 PM | Wrote 44 test questions and measured the AI | 83% vs 51% without AI. Found "start over", pet and synonym failures |
| 10:45 PM | Live NCBI check | 6 / 6 |
| 10:50 PM | Original database unavailable, so **rebuilt it** from the team's NCBI metadata files | 2,072,992 genomes. Found and fixed 2 bugs (symptom leakage, out of memory) |
| 11:05 PM | "Right bacteria" test with a textbook answer key | Common 25/26. Rare 5/19, because NCBI records rarely mention those symptoms |
| 11:10 PM | Label check | 40/40 accurate, but 11/40 from animals. Disbiome too sparse to judge |
| 11:30 PM | Compared 6 AI models | 66–92%. **All six failed the same follow-ups**, so the fault was in the app's instructions |
| 11:45 PM | Found free symptom knowledge (Wikidata, Disease Ontology) | 24 catalog species + 18 genera covered |
| 11:50 PM–12:30 AM | **Fixed 7 problems**, added 7 regression tests, rebuilt, reran everything | 42/42 tests. Held-out AI questions 56% → 94%. Rare symptoms 26% → 68%. Animal labels 11 → 0 |

---

## What the passing tests cover

The 35 backend tests are the most relevant to validation. Highlights:

**AI filter planner (10 tests)**
- Vague requests trigger a clarifying question instead of a guess.
- Agricultural or environmental clues are *not* silently treated as human symptoms.
- *Strict* mode only keeps genomes with direct evidence. *Balanced* and *Broad* widen the search in the documented, controlled way (related symptoms, then related diseases, then genus-level candidates).
- User-supplied values are passed to the database as parameters, never pasted into raw SQL (protects against injection).

**Enrichment and data handling (20 tests)**
- Identifiers are matched exactly. One BioSample linked to several assemblies does not duplicate rows, and ambiguous matches are handled deterministically.
- NCBI rate-limit responses are retried, paginated results are followed, and results are cached.
- Versioned GTDB / Pathogen Detection snapshots enrich only exact IDs.
- Cancelled and failed enrichment jobs behave correctly and can be retried.
- Exports aren't cut off at the preview limit.

**Chat, API and auth (5 tests)**: messages save correctly, empty messages are rejected, bad tokens return 401, and a missing API key gives a clear error.

> Note: `PROJECT_PROGRESS.md` (last updated 2026-07-27) reports 5 backend tests. The suite has since grown to 35.

---

## What is still needed for real validation

### 1. Recall@N (does the right answer show up?)
**Done on the rebuilt v2 database** (see [Recall@N](#recalln-does-the-right-answer-show-up)). Still open: running the same test on the original database from the Vast.ai server (`/workspace/metago/app/Backend/data/metago_demo.duckdb`), if it can be recovered, to compare v1 and v2.

### 2. AI planner accuracy (does it understand the question?)
**Done** (see [AI planner accuracy test](#ai-planner-accuracy-test) and [AI model comparison](#ai-model-comparison)). Still open: comparing the *genomes* each plan returns (the "execution accuracy" method from the BIRD benchmark, https://arxiv.org/abs/2305.03111). This is now possible with the v2 database.

### 3. Label cross-checks (are the symptom and disease labels true?)
**Partly done** (see [Label check](#label-check-are-the-symptom-labels-true)). Disbiome (https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5987391/) turned out to be a gut-microbiome database with little coverage of acute infections. MicroPhenoDB (https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8377004/) is the next source to try.

### 4. Genome quality (future work)
CheckM2 and GUNC require downloading genome sequences and heavier compute. The README places this outside MetaGo's scope.

---

## AI planner accuracy test

**Run date:** 2026-11-08, 10:04 PM ET (2026-11-09 03:04 UTC) · **Machine:** macOS (Apple silicon), Python 3.13
**Model:** `openai/gpt-4.1-mini` via OpenRouter (the default in settings), temperature 0
**Cases:** 44 hand-written requests in `Backend/scripts/planner_cases.json`
**Script:** `Backend/scripts/evaluate_planner.py` · full output in `Backend/scripts/planner_results.json`

**Question:** when someone types a request in plain English, does the AI turn it into the right search settings? And when it shouldn't search (for example a crop or animal problem), does it ask a question instead?

### How it was scored
- Each case lists only the settings that matter for it (for example "limit = 50, assembly level = Complete Genome"). A case passes only if **every** listed setting is exactly right **and** the planner asked a clarifying question exactly when it should have. There is no partial credit.
- Each request went through the real app path, `LLMFilterPlanner.plan_with_fallback`, and separately through the older rule-based parser (`FilterPlanner.update`) as a baseline.
- **Only answers that came from OpenRouter count as AI results.** None of the 44 cases fell back to the rule-based parser (0 fallbacks), so no API call failed silently.
- 3 trap cases mention crops or soil. The app's built-in keyword safety check (`RequestScopeGuard`) catches these **before** the AI is called, so they are reported separately and not counted as AI results. To still test the model on them, the script also asked the AI directly.

### Headline results

| | Correct | Accuracy |
| --- | --- | --- |
| **AI planner** (41 cases the AI answered) | **34 / 41** | **83%** |
| Rule-based parser on the same 41 cases | 21 / 41 | 51% |
| Whole app *with* AI (all 44, including the safety check) | 37 / 44 | 84% |
| Whole app *without* AI (safety check + rules, all 44) | 24 / 44 | 55% |
| Safety check on the 3 crop/soil cases | 3 / 3 | 100% |
| AI alone on those same 3 cases (no safety check) | 2 / 3 | 67% |

### By category (cases the AI answered)

| Category | What it tests | AI | Rule-based (same cases) |
| --- | --- | --- | --- |
| Simple | One setting ("top 50 complete genomes") | 8 / 8 (100%) | 6 / 8 (75%) |
| Multi-setting | 3–5 settings in one sentence | 7 / 7 (100%) | 4 / 7 (57%) |
| Organism names | *Escherichia*, *Legionella*, "E. coli" → *Escherichia coli* | 6 / 6 (100%) | 1 / 6 (17%) |
| Follow-ups | Changing an existing search ("now raise the limit to 500") | 6 / 8 (75%) | 5 / 8 (62%) |
| Synonyms / casual wording | "febrile", "the runs", "bugs that make people cough" | 4 / 7 (57%) | 2 / 7 (29%) |
| Traps | Animal, vague, or mixed requests that should get a question | 3 / 5 (60%) | 3 / 5 (60%) |

### The 7 AI failures

**Wrong action on a follow-up (2):**
- *"also include reference-like candidates"*: the AI switched the evidence mode to **broad** instead of turning off "official references only". It changed the wrong setting.
- *"start over"*: the AI cleared only the symptoms. It left strict mode, score ≥ 80 and limit 50 in place, but its summary said "start over". **This is the most important failure:** the user would believe the search was reset when it wasn't.

**Symptom not mapped to the catalog's standard word (3):** the database matches symptom text literally, so these return fewer or no genomes.
- "febrile" → `febrile illness` (should be `fever`)
- "skin rashes" → `skin rash` (should be `rash`; `skin rash` is a narrower text match)
- "diarrhoea" (British spelling) → `diarrhoea` (should be `diarrhea`)

**Animal problem treated as human (2):** the system instructions specifically warn against this.
- *"My dog has diarrhea…"*: the AI searched for human-diarrhea pathogens without asking.
- *"Which fish pathogens cause fin rot?"*: the AI made up a symptom (`fin rot`) and an organism name (`fish pathogen`) and searched.

**The keyword safety check matters:** asked directly, the AI also ran a search for *"Soil samples near the river, any pathogens?"* using the made-up organism name `pathogen`. In the real app the safety check catches this, because "soil" is one of its keywords. But "dog", "fish", "cattle" and "chickens" are **not** keywords, so the AI is the only protection for animal requests. It caught cattle and chickens but missed dog and fish.

**What the AI handled well that the rules could not:** "E. coli" → *Escherichia coli*, "the runs" → diarrhea, "throwing up" → vomiting, "drop the fever filter", "switch the organism to Shigella", every multi-setting sentence, and asking a question for "help me search", sick cattle, and the chickens/farmers mix.

### Cost
45 API calls (44 cases plus 1 connection check), 21,220 input + 3,755 output tokens. That is about **$0.015** at gpt-4.1-mini list prices ($0.40 / $1.60 per million tokens). Running it again costs about 1.5 cents.

### Limits — read before quoting these numbers
- **I wrote the test cases and the expected answers myself.** Another person might have chosen different cases or judged some "correct" answers differently (for example, whether "febrile illness" is acceptable).
- **44 cases is a small sample.** One case is about 2.4 percentage points. With this sample size, the true AI accuracy could reasonably be anywhere from about 69% to 92% (95% Wilson interval). Per-category numbers rest on 5–8 cases each and are only indicative.
- **This measures plan correctness only**, meaning whether the right settings were chosen. It does **not** check whether the genomes returned are correct. That needs the genome database (Recall@N, item 1 in "What is still needed" above).
- **Run-to-run consistency.** A second run (same day, same cases) scored **33 / 41 (80%)** instead of 34 / 41. The only difference: on *"help me search"* the AI asked a question the first time but searched without asking the second time. The other 7 failures were identical, so the weak spots are consistent. Expect a point or two of variation between runs even at temperature 0. The second run's output was not saved to the project, and its cost (about $0.015) is not included in the figure above. Other models were not tested.
- Cases are English-only and short. Long or multi-turn conversations were not tested beyond one follow-up step.

To repeat it:

```bash
cd Backend
uv run python scripts/evaluate_planner.py
```

---

## AI model comparison

**Run date:** 2026-11-08, about 11:30 PM ET · same 44 cases and script, run once per model through OpenRouter by setting `OPENROUTER_MODEL` for the run only (settings unchanged). Only answers that came from OpenRouter are counted.

| Model | AI accuracy | Traps (should ask a question) | Synonyms | Approx. cost of the run |
| --- | --- | --- | --- | --- |
| `anthropic/claude-sonnet-4.5` | **36 / 39 (92%)**¹ | 4 / 4 | 7 / 7 | $0.20 |
| `openai/gpt-4.1` | 36 / 41 (88%) | 4 / 5 | 6 / 7 | $0.08 |
| `google/gemini-2.5-flash` | 36 / 41 (88%) | 5 / 5 | 5 / 7 | $0.02 |
| `anthropic/claude-haiku-4.5` | 35 / 41 (85%) | 5 / 5 | 5 / 7 | $0.07 |
| `openai/gpt-4.1-mini` (current default) | 34 / 41 (83%) | 3 / 5 | 4 / 7 | $0.015 |
| `openai/gpt-4.1-nano` | 27 / 41 (66%) | 0 / 5 | 2 / 7 | $0.004 |
| Rule-based parser (no AI) | 21 / 41 (51%) | — | — | free |

¹ Two Sonnet calls failed at the API and silently fell back to the rule-based parser. The script caught this, and those 2 cases were left out as required.

**What this shows**
- **Every model fails the same two follow-ups:** "start over" (only some settings get reset) and "also include reference-like candidates" (the wrong setting changes). Since all six models make the same mistake, the cause is the app's instructions to the AI, not the AI itself. Fixing the prompt, or handling "start over" in code, should fix it for every model.
- **`gemini-2.5-flash`** scored 5 points higher than the current default, caught all 5 traps, and cost about the same. It is the best value of the models tested.
- **The cheapest model (`nano`) is not safe here.** It caught 0 of 5 traps and would have searched for human pathogens for a dog's diarrhea.
- Costs are token counts × OpenRouter list prices on 2026-11-08. The whole comparison cost about **$0.40**.
- Same caveats as above: 44 self-written cases, one run per model. Differences of 1–2 cases between models are not meaningful.

---

## Database rebuild (v2)

**Why:** the original `metago_demo.duckdb` lives on the Vast.ai server and isn't on this computer. The quality scores and symptom labels in it were an add-on built on 2026-08-18 (commit `aa9ece0`), and the steps that produced them weren't saved in the project. So the database was rebuilt from public metadata with documented rules. **This is a new version (v2) and not identical to the database the live demo uses.**

**Inputs (metadata only, no genome sequences, about 630 MB):**
- The four `Pathogen_{Complete,Chromosome,Scaffold,Contig}_Reference_Final.csv` files from the team's Google Drive (the links are in `reference_vs_not_reference_vs_NA_analysis.ipynb`). They hold **2,072,992 genomes, exactly the count in the README**.
- NCBI `assembly_summary_refseq.txt`, for NCBI's own "reference genome" flag.
- NCBI taxonomy (`scripts/download_ncbi_taxonomy.sh`).

**How:** `Backend/scripts/prepare_database_inputs.py` writes the two CSVs that the existing `build_demo_database.py` expects. All rules are written at the top of the script:
- **Quality score (0–100):** assembly level (Complete 50 · Chromosome 40 · Scaffold 20 · Contig 10) + 30 if NCBI marks it as a reference genome + up to 20 for contiguity (N50).
- **Human host:** taken from the genome's own NCBI host field. *(The original used EID2, a database of host–pathogen links.)*
- **Symptoms:** recorded only when the genome's NCBI "host disease" or "isolation source" text names the symptom. No outside database or textbook was used, so the labels stay independent of the checks below.
- **Evidence genomes:** up to 100 per species (best-documented first). Every other genome inherits species-level evidence.

**Two problems found and fixed during the rebuild:**
1. **Symptoms leaking across a species.** The build step fills a missing value with species-level evidence. As a result, a genome with an NCBI record but no symptom inherited *every* symptom ever recorded for its species, and a pneumonia search ranked *Salmonella* first. Fix: such genomes are now marked "not recorded".
2. **Out of memory.** With every human-host genome counted as evidence, each *Salmonella* search row carried a 7 MB list of related genomes, and ranked searches crashed. Fix: keep up to 100 evidence genomes per species, which matches the original "reference genomes with evidence" design.

**Result:** 2,072,992 genomes · 290 NCBI reference genomes · 1,396,456 with a human host · 336,423 with a host-disease note. The database is 238 MB and builds in about 10 seconds. Searches take 0.1–0.7 s on this Mac. The file is `Backend/data/metago_demo.duckdb` (git-ignored).

To rebuild:
```bash
cd Backend
uv run python scripts/prepare_database_inputs.py RAW_DIR OUT_DIR
uv run python scripts/build_demo_database.py --scores OUT_DIR/all_assemblies_reference_suitability_scores.csv \
  --enrichment OUT_DIR/comprehensive_reference_genomes_with_human_host_evidence.csv --taxonomy-dir data/taxonomy
```
`.env` points `METADATA_DATABASE_PATH` at the Docker path `/app/data/...`. For local runs, set `METADATA_DATABASE_PATH=$PWD/data/metago_demo.duckdb`.

---

## Recall@N: does the right answer show up?

**Question:** when you search for a symptom, do the well-known bacterial causes appear near the top?
**Answer key:** `Backend/scripts/recall_species_cases.json` lists 8 symptoms with 5–9 textbook causes each (CDC disease pages, Bartlett et al. 2022). I wrote it by hand, independently of the NCBI text used to build the labels. Species not in the catalog at all (*Bordetella pertussis*, *Mycoplasma pneumoniae*, *Helicobacter pylori*, *Brucella*, *Rickettsia*, *Borreliella*) were left out of the scoring.
**Script:** `Backend/scripts/evaluate_species_recall.py` runs the app's real search code · results in `recall_species_results.json`.

| Symptom | Top 10 | Top 100 | Top 1,000 | Genomes with this symptom in NCBI text |
| --- | --- | --- | --- | --- |
| Pneumonia | 2 / 7 | 5 / 7 | **7 / 7** | 5,839 |
| Diarrhea | 4 / 9 | 7 / 9 | **8 / 9** | 10,315 |
| Meningitis | 2 / 6 | **6 / 6** | **6 / 6** | 1,823 |
| Fever | 2 / 4 | 3 / 4 | **4 / 4** | 2,080 |
| Cough | 2 / 4 | 2 / 4 | 2 / 4 | 357 |
| Vomiting | 1 / 6 | 1 / 6 | 1 / 6 | 49 |
| Abdominal pain | 2 / 6 | 2 / 6 | 2 / 6 | 30 |
| Rash | 0 / 3 | 0 / 3 | 0 / 3 | 22 |
| **Common 4** | 10 / 26 | 21 / 26 (81%) | **25 / 26 (96%)** | |
| **Rare 4** | 5 / 19 | 5 / 19 | 5 / 19 (26%) | |
| **All 8** | 15 / 45 (33%) | 26 / 45 (58%) | 30 / 45 (67%) | |

**What this shows**
- **When the data exists, the search finds the right bacteria.** Almost every textbook cause of pneumonia, diarrhea, meningitis and fever shows up in the top 1,000, and most in the top 100.
- **When the data is thin, it can't.** NCBI records rarely mention cough, vomiting, abdominal pain or rash, so those searches miss most known causes. This is a data-coverage limit, not a search bug. Pulling in an outside symptom database would fix it.
- Strict, balanced and broad gave the same top results, because direct evidence always ranks first. The modes change *how many* genomes match (for example, pneumonia: 1,197 strict vs. 1.1 million broad), not the top of the list.
- Top 10 is low by design: 10 genomes can only cover a few species.

---

## Label check: are the symptom labels true?

**1. Do the labels match their source text?** I looked at 40 randomly chosen symptom labels next to the NCBI text they came from (for example, label *pneumonia* ← "severe pneumonia", sputum, *Klebsiella pneumoniae*).
- **40 / 40 labels correctly reflect the NCBI text.** None were extraction mistakes.
- **But 11 / 40 come from animal samples**, such as "canine acute hemorrhagic diarrhea syndrome" or cattle pneumonia (*Mannheimia*, *Pasteurella*). Across all labeled evidence genomes, 330 of 3,289 (10%) are non-human. The app treats symptoms as *human* symptoms, so these should be filtered out or marked as animal. **This is a concrete fix for v2.**

**2. Do independent experts agree?** The top-100 results for each symptom were compared with **Disbiome** (10,866 published microbe–disease links).
- Of 94 species–symptom pairs, **86 have no Disbiome record at all**. Disbiome mostly covers gut-microbiome studies (autism, IBD and so on), not acute infections such as meningitis or cholera.
- Of the 8 that do: *S. pneumoniae* → pneumonia ✅ and *E. coli* → gastroenteritis ✅ match at species level. The other 6 matches are genus-level only and point in mixed directions.
- **Conclusion: inconclusive. Disbiome is the wrong reference for this tool.** MicroPhenoDB or a clinical source (CDC, Bartlett 2022 with disease annotations) is the next step.

---

## Live NCBI check on the demo file

**Run date:** 2026-11-08, about 10:45 PM ET · ran the app's own NCBI lookup (`NCBIAssemblyProvider.fetch`) against the live NCBI Datasets API, using an in-memory throwaway database.

**Question:** given the 6 genome IDs in `examples/demo_genome_metadata.csv` (5 real, 1 deliberately fake), does the tool find the real ones and refuse to make up the fake one?

| ID | NCBI says | Sample context in the file | Makes sense? |
| --- | --- | --- | --- |
| GCA_009035845.1 | *Acinetobacter baumannii*, complete genome | human respiratory | ✅ |
| GCA_001941585.1 | *Legionella pneumophila*, complete genome | building water system | ✅ (Legionnaires' disease comes from water systems) |
| GCA_000195955.2 | *Mycobacterium tuberculosis* H37Rv, complete genome | human respiratory | ✅ |
| GCA_000006945.2 | *Salmonella* Typhimurium LT2, complete genome | food | ✅ |
| GCA_020736045.1 | *Haemophilus influenzae*, complete genome | human respiratory | ✅ |
| GCA_999999999.9 | **no match** | fake record | ✅ correctly not found |

**Result: 6 / 6 correct.** All 5 real IDs resolved to current NCBI records whose organisms fit their sample context. The fake ID was correctly reported as not found, with nothing invented. This is a small check of 6 IDs. It shows the NCBI connection works end to end. It is **not** a measure of search accuracy (that is Recall@N, which still needs the genome database).

---

## Issues noticed during testing

1. **Tests write into the real data folder.** `DatasetImportService.import_upload` (`apps/metadata_filter/domain/generic.py`, line 155) hard-codes its upload directory to `Backend/data/uploads` instead of a setting, so the tests can't redirect it to a temporary folder. If a run is interrupted, temporary CSVs are left behind in the project. **Suggested fix:** make the upload directory a setting (like `GENERIC_DATA_DATABASE_PATH`) and point it at a temp directory in `config/django/test.py`.
2. **`manage.py check` creates an empty `Backend/db.sqlite3`** when no PostgreSQL host is set. It is git-ignored, so this is harmless.
3. **Public demo server.** `deploy/vast-start.sh` serves the app on a public IP over plain HTTP and creates the default demo account (`demo@metago.local` / `MetaGoDemo-2026`, published in the README). If that server is still running, change the password or restrict access.

---

## How this run was done (and footprint)

- Backend: `uv sync --frozen`, then `manage.py check`, `makemigrations --check`, `manage.py test` with `config.django.test` settings. The Python environment was installed **outside** the project folder.
- Frontend: the code was copied to a temporary location, then `npm ci`, `npm run lint`, `tsc --noEmit` and `npm test` ran there, so no `node_modules` was added to the project.
- Temporary files the tests created inside the project (15 small CSVs in `Backend/data/uploads/` and an empty `Backend/db.sqlite3`) were removed afterwards. `git status` showed a clean working tree after cleanup.
- AI planner test (2026-11-08): dependencies were installed with `uv sync --frozen` into `Backend/.venv`, which is git-ignored. The run added three files, `Backend/scripts/planner_cases.json`, `evaluate_planner.py` and `planner_results.json`. No application code was changed. The OpenRouter key stayed in `Backend/.env` and was never printed or copied.

- Database rebuild and Recall@N (2026-11-08): the raw downloads (about 630 MB) were kept outside the project and deleted afterwards. The rebuilt `Backend/data/metago_demo.duckdb` and NCBI taxonomy (`Backend/data/taxonomy/`) stay in place and are git-ignored. The model comparison and label check ran from temporary scripts that were also deleted. Their results are recorded only in this file.

**Additions to the project:** this file, the three planner-test files above, and `Backend/scripts/prepare_database_inputs.py`, `recall_species_cases.json`, `evaluate_species_recall.py` and `recall_species_results.json`. No application code was changed in the validation itself. The fixes on branch `fixes/validation-findings` change `services.py`, its tests, `config/django/base.py`, `build_demo_database.py`, `.env.example` and the README, and add `fetch_symptom_knowledge.py`, `species_symptom_knowledge.csv`, `planner_cases_holdout.json` and the `*_v2` result files.

To repeat the backend tests yourself:

```bash
cd Backend
uv sync --frozen
DJANGO_SETTINGS_MODULE=config.django.test uv run python manage.py test
```

---

## References

Verified online on 2026-11-09 (authors, year, venue and DOI).

**Validation methods**
- Yu, T. et al. (2018). Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task. *EMNLP 2018*, 3911–3921. https://doi.org/10.18653/v1/D18-1425 (scoring plans against hand-written right answers)
- Li, J. et al. (2023). Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs (BIRD). *NeurIPS 2023*. https://arxiv.org/abs/2305.03111 (execution accuracy: the planned next step)
- Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to Information Retrieval*. Cambridge University Press. https://nlp.stanford.edu/IR-book/ (Recall@N)
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *JASA*, 22(158), 209–212. https://doi.org/10.1080/01621459.1927.10502953 (confidence interval)
- Bartlett, A., Padfield, D., Lear, L., Bendall, R., & Vos, M. (2022). A comprehensive list of bacterial pathogens infecting humans. *Microbiology*, 168(12), 001269. https://pubmed.ncbi.nlm.nih.gov/36748702/ (answer key)
- Janssens, Y. et al. (2018). Disbiome database: linking the microbiome to disease. *BMC Microbiology*, 18, 50. https://doi.org/10.1186/s12866-018-1197-5 (label check)
- Yao, G. et al. (2020). MicroPhenoDB associates metagenomic data with pathogenic microbes, microbial core genes, and human disease phenotypes. *Genomics, Proteomics & Bioinformatics*, 18(6), 760–772. https://doi.org/10.1016/j.gpb.2020.11.001 (planned label check)

**Simulated-community benchmarking (Kraken 2 test)**
- Sczyrba, A. et al. (2017). Critical Assessment of Metagenome Interpretation: a benchmark of metagenomics software. *Nature Methods*, 14(11), 1063–1071. https://doi.org/10.1038/nmeth.4458
- Meyer, F. et al. (2022). Critical Assessment of Metagenome Interpretation: the second round of challenges. *Nature Methods*, 19(4), 429–440. https://doi.org/10.1038/s41592-022-01431-4
- Ye, S. H., Siddle, K. J., Park, D. J., & Sabeti, P. C. (2019). Benchmarking metagenomics tools for taxonomic classification. *Cell*, 178(4), 779–794. https://doi.org/10.1016/j.cell.2019.07.010

**Why the reference library matters**
- Nasko, D. J., Koren, S., Phillippy, A. M., & Treangen, T. J. (2018). RefSeq database growth influences the accuracy of k-mer-based lowest common ancestor species identification. *Genome Biology*, 19, 165. https://doi.org/10.1186/s13059-018-1554-6
- Breitwieser, F. P., Lu, J., & Salzberg, S. L. (2019). A review of methods and databases for metagenomic classification and assembly. *Briefings in Bioinformatics*, 20(4), 1125–1136. https://doi.org/10.1093/bib/bbx120
- Wood, D. E., Lu, J., & Langmead, B. (2019). Improved metagenomic analysis with Kraken 2. *Genome Biology*, 20, 257. https://doi.org/10.1186/s13059-019-1891-0

**Data and knowledge sources**
- NCBI Pathogen Detection isolates browser: https://www.ncbi.nlm.nih.gov/pathogens/isolates (genome metadata)
- NCBI RefSeq assembly reports: https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/ (reference-genome flag)
- O'Leary, N. A. et al. (2024). Exploring and retrieving sequence and metadata for species across the tree of life with NCBI Datasets. *Scientific Data*, 11, 732. https://doi.org/10.1038/s41597-024-03571-y
- Schoch, C. L. et al. (2020). NCBI Taxonomy: a comprehensive update on curation, resources and tools. *Database*, baaa062. https://doi.org/10.1093/database/baaa062
- Vrandečić, D., & Krötzsch, M. (2014). Wikidata: a free collaborative knowledgebase. *Communications of the ACM*, 57(10), 78–85. https://doi.org/10.1145/2629489
- Schriml, L. M. et al. (2022). The Human Disease Ontology 2022 update. *Nucleic Acids Research*, 50(D1), D1255–D1261. https://doi.org/10.1093/nar/gkab1063
