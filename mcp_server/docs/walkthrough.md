# Walkthrough: one sample through MetaGo-Select

This follows one real input through every step, with the server's real output on the full catalog (2,072,992 genomes,
1,275 species) and the PubMed table built on 2026-12-04. The exported files are in
[example_throat_swab/](example_throat_swab/). The diagram is [metago_pipeline.drawio](metago_pipeline.drawio).

> **Input:** "Throat swab from a 19-year-old. Sore throat and fever for 3 days, no antibiotics."

---

## Step 1. The chat model fills the search form

Any chat model (Claude Sonnet, Opus, ...) reads the text and calls `rank_sample`. It keeps the user's words and adds the
medical terms.

| Field | Mandatory? | Example value | If missing |
| --- | --- | --- | --- |
| host | yes | `human` | default `human`, and a follow-up says it was missing |
| symptoms | yes | `sore throat, fever, pharyngitis, tonsillitis` | the search still runs; a follow-up asks for them |
| organisms | no | none | none |
| genome_quality | no | not given → `complete_first` | default |
| official_reference | no | not given → `prefer` | default |

Which fields are mandatory is set by a person in `knowledge/catalog_fields.json`, not by the model.

**Errors:**
- A field name that does not exist → the server returns the list of valid fields, and the model retries.
- The user says a mandatory field does not apply → `optional_fields: ["host"]`, so there is no follow-up about it.

## Step 2. Words to a syndrome

| Phrase | Result | How |
| --- | --- | --- |
| sore throat | Pharyngitis | exact synonym, score 1.0 |
| pharyngitis | Pharyngitis | exact synonym, score 1.0 |
| tonsillitis | Pharyngitis | exact synonym, score 1.0 |
| fever | not matched | on the "too general" list |

Phrases that are not exact synonyms are compared by meaning with the `NeuML/pubmedbert-base-embeddings` model. They need a
score of at least 0.6. For example, "stiff neck and fever" matches bacterial meningitis at 0.83, and "ventilated ICU
patient day 6 fever" matches ventilator-associated pneumonia at 0.64.

**Errors:**
- Below 0.6 → follow-up: "matched no known syndrome, try a medical term".
- Too general ("fever", "tired", "cough") → follow-up asking for the sample type or more symptoms.
- A virus, fungus or parasite syndrome → follow-up: out of scope, bacteria only. Real run for "the patient has the flu":
  *"Influenza, Human is usually caused by a virus. This catalog holds bacteria only ..."*
- Nothing matched at all → fallback to the catalog's own sample records (weak, flagged). Real run for "just fever":
  15 species in tier 2 marked `catalog`, with a follow-up saying the evidence is weak.

## Step 3. Syndrome to bacteria (PubMed table)

`knowledge/pubmed_cooccurrence.csv` counts the PubMed papers tagged with both MeSH headings. Real rows for Pharyngitis:

| Species | Shared papers (n) | Share of its own papers |
| --- | --- | --- |
| Streptococcus pyogenes | 2,290 | 15.0% |
| Staphylococcus aureus | 171 | 0.2% |
| Haemophilus influenzae | 143 | 1.0% |
| Streptococcus pneumoniae | 81 | 0.3% |
| Streptococcus agalactiae | 77 | 0.8% |
| Neisseria gonorrhoeae | 72 | 0.6% |
| Escherichia coli | 35 | 0.01% |
| *Fusobacterium necrophorum* | 229 | no genomes in the catalog |

**Errors and gaps:**
- Only 76 of the 1,275 catalog species have their own MeSH heading. For a species without one, the papers on its genus
  stand in. Only papers that name no catalog species count, so *S. pyogenes* papers do not lift every other
  *Streptococcus*. This evidence is tier 3 at most, and unnamed "sp." taxa are left out.
- A likely cause with no genomes in the catalog → follow-up. Real: *"Fusobacterium necrophorum (Pharyngitis, 229
  papers)"*.
- Table not built → follow-up. Species the user names are still ranked.

## Step 4. Tiers

top = the most shared papers of any catalog species for this syndrome (here 2,290).

| Tier | Rule |
| --- | --- |
| 1 | n ≥ 25% of top, or share ≥ 10% with n ≥ 20 |
| 2 | n ≥ 3% of top, or share ≥ 2% with n ≥ 5 |
| 3 | n ≥ 5, or genus-level evidence |
| rest | everything else, searched last |

Also:
- A species the user names → tier 1.
- A species the chat model suggests → tier 2, marked unverified.
- Look-alikes (`knowledge/look_alikes.json`) share a tier.
- With host "human", species never recorded in humans move to the last tier.

Real result:

| Tier | Species |
| --- | --- |
| 1 | *Streptococcus pyogenes* |
| 2 | *S. aureus*, *H. influenzae*, *S. pneumoniae*, *S. agalactiae*, *N. gonorrhoeae*, plus look-alikes *S. mitis*, *S. oralis*, *S. pseudopneumoniae* |
| 3 | 27 species: *E. coli*, *P. aeruginosa*, *N. meningitidis*, *K. pneumoniae*, ... and genus-level streptococci, staphylococci and others |
| rest | the other ~1,240 species |

No species is ever removed. Weak or missing evidence only means a later tier.

## Step 5. Best genomes per species

SQL on the single table `genome_metadata` picks 3 genomes per tier-1 species, 2 per tier-2 species and 1 per tier-3
species. Order: Complete Genome, Chromosome, Scaffold, Contig; then official reference; then suitability score.
Result: 46 genomes, for example:

```
tier  ncbi_taxid  species                  accession        assembly_level   official_reference  reference_score
1     1314        Streptococcus pyogenes   GCA_900475035.1  Complete Genome  true                100.0
1     1314        Streptococcus pyogenes   GCA_000006785.2  Complete Genome  false               70.0
2     1280        Staphylococcus aureus    GCA_000013425.1  Complete Genome  true                100.0
```

How much is covered: the tier species hold this many of the catalog's genomes:

| Tier | Genomes |
| --- | --- |
| 1 | 51,006 |
| 2 | 285,930 |
| 3 | 1,362,323 |

Tier 3 is large because *E. coli* (390,095 genomes) and *Salmonella* are there. If downstream tools search only tiers 1-2,
they search 16% of the catalog's genomes. If they use only the picked genomes, they search 46.

**Errors:** a species with only draft genomes → its best drafts are used. No catalog file → error: set `METAGO_CATALOG`.

## Step 6. What the user sees

The tiers with reasons, the coverage, and these real follow-ups:

1. *"'fever' is too general to point to a syndrome on its own. The sample type (throat swab, urine, blood, ...) or other
   symptoms would narrow it."*
2. *"Likely causes with no genomes in this catalog, so they cannot be searched here: Fusobacterium necrophorum
   (Pharyngitis, 229 papers)."*

The user can add details and rank again. The same input on the same data gives the same ranking ID (`se324dbfcab5`).

## Step 7. Export

`export_candidates` writes three files to `~/.metago-mcp/exports/<ranking_id>/`:

### candidates.tsv: one row per species

| Column | Meaning |
| --- | --- |
| tier | 1, 2 or 3. The last row is `rest` and means everything else |
| ncbi_taxid | NCBI species tax ID, **the join key for Kraken 2, Bracken and Metalign** |
| species, genus_taxid, genus | names and the genus tax ID |
| evidence_level, evidence | user (0), pubmed (1), genus (2), catalog (3), llm (4), look_alike |
| reason | why, in words |
| pubmed_papers, pubmed_share | the counts behind the tier |
| catalog_genomes | how many genomes the catalog holds for this species |

### genomes.tsv: the best genomes per species

tier, ncbi_taxid, species, accession (GenBank GCA), assembly_level, official_reference, reference_score.

### context.json: how the result was made

The request, the defaults applied, missing mandatory fields, matched syndromes with scores, follow-ups, and versions:
the catalog's sha256, the PubMed table's build date, the embedding model and the cutoff. Keep it next to the results so a
run can be reproduced.

## Using it downstream

Every tool reports NCBI tax IDs, so join on `ncbi_taxid`. The catalog lists GenBank (GCA) accessions, while standard
Kraken and Bracken libraries are built from RefSeq (GCF). An accession may differ while the species is the same, so do
not join on accession.

### Kraken 2 + Bracken

**Option A, two passes (search less, best case):**
1. `awk -F'\t' '$1==1 || $1==2 {print $2}' candidates.tsv > first_pass_taxids.txt`
2. Build a small Kraken 2 database from your library's genomes for those tax IDs. If a species is missing from your
   library, download its accessions from `genomes.tsv`.
3. Classify with the small database: `kraken2 --db small_db --unclassified-out unclassified#.fq ...`
4. Classify the unclassified reads with the full database (the `rest` tier).
5. Run Bracken on both reports.

**Option B, one pass (always works):** run Kraken 2 + Bracken on the full database as usual. Then join the Bracken table's
`taxonomy_id` to `ncbi_taxid` and read tier 1 species first, then tier 2, then tier 3, then the rest.

### Metalign

1. Take the tier 1-2 (or 1-3) tax IDs.
2. Restrict Metalign's reference set to genomes of those tax IDs for a first pass.
3. Run on the full database for anything else.

### Evaluating the ranking

For each test sample: how many of the classified reads fall in tier 1-2 species, and how many truly present species were
only found in `rest`? A species found only in `rest` is not lost, because the second pass finds it. It points to a gap
in the knowledge table, so report it.

**Downstream problems:**
- A tax ID merged in a newer NCBI taxonomy → map it with NCBI's `merged.dmp` before joining.
- An accession not in your library → use your own genomes for the same tax ID.

## The other real examples

| Input | Tier 1 | Follow-ups |
| --- | --- | --- |
| Urine, "burns when I pee" | *E. coli* + *Shigella* look-alikes, *Proteus mirabilis* | *S. saprophyticus* has no genomes in the catalog |
| Ventilated ICU patient, day 6, new fever | *P. aeruginosa*, *A. baumannii* complex, *S. aureus*, *K. pneumoniae* complex | none |
| "The patient has the flu" | none | flu is a virus; host missing; search everything |
| "Just fever" | none (15 species in tier 2 from catalog records) | too general; weak evidence |
