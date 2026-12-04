**Search *E. coli* first, then *Klebsiella pneumoniae*, *Proteus mirabilis*, *Enterococcus faecalis* and *Streptococcus agalactiae* (group B strep).** Start with the 84-genome Tier 1 file. All 2,072,992 genomes are ranked and none were removed. This is a search order, not a diagnosis.

**Main gap:** *Staphylococcus saprophyticus*, a common outpatient UTI cause, is absent. Add its genome before relying on a negative result.

## Assumptions
- Adult human with a community-acquired infection and a voided (non-catheter) sample.
- No known recent antibiotics, hospital stay, travel or immune problem.
- `species_tax_id` is the NCBI species ID, and `official_reference = true` means the preferred reference. I did not save any column meanings.

## Tiers

| Tier | Species, in order | Genomes per species | Search file |
|---|---|---|---|
| **1. Likely** | The five above, plus lookalikes | 6 | 84 |
| **2. Plausible** | *Pseudomonas aeruginosa*, *S. aureus*, *K. oxytoca* group, *K. aerogenes*, *Citrobacter koseri* and *freundii*, *Enterobacter* species, *E. faecium*, *Morganella*, *N. gonorrhoeae*, *Serratia*, *Providencia*, *Acinetobacter*, plus lookalikes | 3 | 75 |
| **3. Rare or contaminant** | 28 species, such as *Pluralibacter gergoviae*, *Streptococcus urinalis*, *Corynebacterium*, oral streptococci, *Stenotrophomonas* and *M. tuberculosis* | 2 | 56 |
| **4. Everything else** | 228 remaining groups | 1 | 228 |

Tier 1 lookalikes are *K. variicola*, *K. quasipneumoniae*, *E. fergusonii*, *E. albertii*, four *Shigella* species and *Salmonella enterica*. They keep shared reads from being forced onto the wrong species, so a weak hit to one is not evidence that it caused the infection.

## First genomes to search

| Species | First choice | Next |
|---|---|---|
| *E. coli* | GCA_000005845.2 (K-12 MG1655) | GCA_000008865.2 (O157:H7 Sakai), GCA_000007445.1 (CFT073), GCA_000013265.1 (UTI89), GCA_000013305.1 (536), GCA_000285655.3 (ST131) |
| *K. pneumoniae* | GCA_000240185.2 (HS11286) | GCA_026153495.1 |
| *P. mirabilis* | GCA_000069965.1 (HI4320) | GCA_000783575.2 |
| *E. faecalis* | GCA_000393015.1 (scaffold only) | GCA_022691465.1 (complete) |
| *S. agalactiae* | GCA_001552035.1 | GCA_949788565.1 |

Search `pathogen_complete` first: it supplies 82 of the 84 Tier 1 genomes.

Within a species, the order is official reference, the four *E. coli* strains below, suitability score, UTI text, then direct evidence over species-level inference.

## Where the reasons come from
- **Data:** official references, assembly quality, and UTI records tied directly to individual genomes, for example in *E. faecalis*, *P. mirabilis* and *K. pneumoniae*.
- **My knowledge:** how common each species is in outpatients, the lookalikes, the contaminants, and the four *E. coli* strains. Both official *E. coli* references are non-urinary, so I added CFT073, UTI89, 536 and an ST131 genome.

## Limits
- **Other gaps:** I found no *S. epidermidis*, *Aerococcus*, *Gardnerella*, *Lactobacillus*, *Ureaplasma*, *Actinotignum* or *Chlamydia*. A *Staphylococcus* signal could therefore be mislabelled as *S. aureus*.
- **Weak disease text:** it is mostly copied across a whole species, so only two *E. coli* complete genomes carry a direct UTI record. I did not count missing UTI text against a species.
- **Uneven data:** genome counts (390,091 *E. coli*) reflect sequencing effort, not how likely a species is.
- **One fungus remains:** *Candidozyma auris* cannot be removed here. It sits in Tier 4, whose search file takes one genome per group, so drop it for a bacteria-only search.
- **Not exported:** I have not written the search files or Kraken script. A catheter, recent antibiotics or a hospital stay would move *Pseudomonas*, *E. faecium*, *Providencia* and *Enterobacter* up.

RANKING_ID: d906945806dc
