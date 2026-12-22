# One example: from input text to Kraken 2 + Bracken

A short, good-case example. The MetaGo-Select input and output below are real (ranking ID `se324dbfcab5`; files in
[example_throat_swab/](example_throat_swab/)). The Kraken 2 and Bracken commands show the intended use and **have not
been run on real reads yet**. For the full rules and error cases, see [walkthrough.md](walkthrough.md).

```
input text -> search fields -> syndrome -> ranked species -> best genomes -> Kraken 2 -> Bracken
|------------------------- MetaGo-Select (metadata only) ----------------|  |--- reads DNA ---|
```

## 1. Input text

> "Throat swab from a 19-year-old. Sore throat and fever for 3 days, no antibiotics."

## 2. Processing steps

| Step | What happens | Result for this sample |
| --- | --- | --- |
| 1. Read the text | The chat model fills the search fields and adds medical terms | host = `human`; symptoms = `sore throat, fever, pharyngitis, tonsillitis` |
| 2. Match a syndrome | Exact synonyms first, then similar meaning | `sore throat`, `pharyngitis`, `tonsillitis` -> **Pharyngitis**. `fever` alone is too general, so it is not used |
| 3. Find bacteria | Count PubMed papers tagged with both the syndrome and the species | *S. pyogenes* 2,290 papers, *S. aureus* 171, *H. influenzae* 143, ... |
| 4. Rank into tiers | More evidence means an earlier tier. Easily confused species stay together | 1 species in tier 1, 8 in tier 2, 27 in tier 3, everything else last |
| 5. Pick genomes | Complete genomes and official references first | 3 + 16 + 27 = 46 genomes, from a catalog of 2,072,992 |

## 3. Output

| Tier | Search order | Species |
| --- | --- | --- |
| 1 | first | *Streptococcus pyogenes* |
| 2 | first | *S. aureus*, *H. influenzae*, *S. pneumoniae*, *S. agalactiae*, *N. gonorrhoeae*, *S. mitis*, *S. oralis*, *S. pseudopneumoniae* |
| 3 | next | 27 species, such as *E. coli*, *P. aeruginosa*, *N. meningitidis* |
| rest | last | everything else. Nothing is removed |

It also returns follow-ups for the user. Here: "fever" is too general, and *Fusobacterium necrophorum* is a likely cause
(229 papers) but has no genomes in the catalog.

The export has two tables for downstream tools (some columns left out here), plus `context.json`, which records how the
result was made.

`candidates.tsv`, which species to search first:

```
tier  ncbi_taxid  species                   pubmed_papers
1     1314        Streptococcus pyogenes    2290
2     1280        Staphylococcus aureus     171
2     727         Haemophilus influenzae    143
rest  *           everything else in your reference database
```

`genomes.tsv`, which genomes to use for them:

```
tier  ncbi_taxid  species                   accession         assembly_level
1     1314        Streptococcus pyogenes    GCA_900475035.1   Complete Genome
2     1280        Staphylococcus aureus     GCA_000013425.1   Complete Genome
2     727         Haemophilus influenzae    GCA_020736045.1   Complete Genome
```

## 4. Using it with Kraken 2 + Bracken

`ncbi_taxid` is the link: Kraken 2 and Bracken report the same NCBI tax IDs. Run these in the export folder. Remove human
reads from the sample first.

### Option A: search the likely species first

**Get the tier 1-2 genomes (19 here)** with NCBI's `datasets` tool:

```bash
awk -F'\t' '$1==1 || $1==2 {print $4}' genomes.tsv > accessions.txt
datasets download genome accession --inputfile accessions.txt --include genome
unzip ncbi_dataset.zip
```

**Build a small database.** Kraken 2 needs the tax ID in each sequence header:

```bash
kraken2-build --download-taxonomy --skip-maps --db small_db
awk -F'\t' '$1==1 || $1==2 {print $4, $2}' genomes.tsv | while read acc taxid; do
  sed "/^>/ s/^>\([^ ]*\)/>\1|kraken:taxid|$taxid/" ncbi_dataset/data/$acc/*.fna > $acc.fna
  kraken2-build --add-to-library $acc.fna --db small_db
done
kraken2-build --build --db small_db
bracken-build -d small_db -k 35 -l 150      # 150 = your read length
```

**First pass** on the small database, then **second pass** on the full one with whatever is left:

```bash
kraken2 --db small_db --paired --report pass1.kreport --output pass1.kraken \
        --unclassified-out left#.fq reads_1.fq reads_2.fq
bracken -d small_db -i pass1.kreport -o pass1.bracken -r 150 -l S

kraken2 --db full_db --paired --report pass2.kreport --output pass2.kraken left_1.fq left_2.fq
bracken -d full_db -i pass2.kreport -o pass2.bracken -r 150 -l S
```

**Watch out:** a small database can pull in reads from related species that are not in it. Treat the first pass as a quick
look, and confirm its hits against the full database. Bracken's fractions are per pass, so do not compare them across the
two files.

### Option B: search everything once, read the likely species first

This is the safer option. It saves no search time, but puts the most relevant results on top. Run Kraken 2 + Bracken on
the full database as usual (`sample.bracken`), then add the tier to each row:

```bash
awk -F'\t' -v OFS='\t' 'NR==FNR {tier[$2]=$1; next}
  FNR==1 {print "tier", $0; next}
  {print (($2 in tier) ? tier[$2] : "rest"), $0}' candidates.tsv sample.bracken > sample.tiered.tsv
```

The result looks like this. **These read counts are made up to show the format:**

| tier | name | taxonomy_id | new_est_reads | fraction_total_reads |
| --- | --- | --- | --- | --- |
| 1 | Streptococcus pyogenes | 1314 | 8,200 | 0.82 |
| 2 | Streptococcus oralis | 1303 | 1,100 | 0.11 |
| rest | Rothia mucilaginosa | 43675 | 700 | 0.07 |

Here the top-ranked species is also the most abundant, so the ranking pointed to the right place. *Rothia* was not ranked
but is still reported.

## What this does and does not show

- MetaGo-Select gives a **search order, not a diagnosis**. It never reads DNA; Kraken 2 and Bracken decide what is there.
- Still to be measured on real samples: how much time the first pass saves, and whether accuracy holds.
