Search *Pseudomonas aeruginosa*, *Staphylococcus aureus*, *Klebsiella pneumoniae*, *Acinetobacter baumannii* and *Stenotrophomonas maltophilia* first. These are the top five of 19 tier 1 species. This is a search order, not a diagnosis.

**Assumptions**
- This is late-onset ventilator-associated pneumonia, with resistant hospital bacteria favoured by the earlier antibiotics.
- There is no unusual travel, animal exposure, cystic fibrosis or severe immune suppression.
- Sputum also contains mouth and airway flora, so a match alone doesn't show the cause.

**Tiers** (2,072,992 genomes ranked, none removed)

| Tier | Species | Genomes to search | Why |
|---|---|---|---|
| 1 | The five above, then *Enterobacter hormaechei* and *E. cloacae*, *E. coli*, *Serratia marcescens*, *Klebsiella aerogenes*. Nine close relatives follow: *K. variicola*, *K. quasipneumoniae*, *Acinetobacter pittii* and *nosocomialis*, and five other *Enterobacter* | 95 (5 each) | Main late-onset causes, plus relatives whose reads are easily confused with them |
| 2 | *Haemophilus influenzae*, *Streptococcus pneumoniae* and similar streptococci, *Proteus*, *Citrobacter*, *K. oxytoca* and *michiganensis*, *Corynebacterium striatum*, *Burkholderia*, *Elizabethkingia*, *Legionella pneumophila*, *Morganella*, *Providencia* and a few others | 78 (3 each) | Less common hospital causes, or early-onset causes made less likely by two weeks and antibiotics |
| 3 | Enterococci, oral *Streptococcus* and *Neisseria*, *Mycobacterium tuberculosis*, *Aeromonas*, rarer *Legionella*, *Shigella*, *Salmonella* and others | 29 (1 each) | Colonisers, rare causes, and *E. coli* look-alikes |
| 4 | Everything else (221 groups) | 221 (1 each) | Only if the first three tiers don't explain the reads |

**Start with these reference genomes**
1. *P. aeruginosa* PAO1: GCA_000006765.1
2. *S. aureus* NCTC 8325: GCA_000013425.1
3. *K. pneumoniae* HS11286: GCA_000240185.2
4. *A. baumannii*: GCA_009035845.1
5. *S. maltophilia*: GCA_020641395.2
6. *E. hormaechei*: GCA_019048245.1
7. *E. cloacae*: GCA_905331265.2
8. *E. coli* K-12 MG1655: GCA_000005845.2
9. *S. marcescens*: GCA_030291735.1
10. *K. aerogenes*: GCA_019048125.1

**Where the reasons come from**
- **Data:** Within each species, genomes are ordered by suitability score, then by evidence recorded for that exact genome, then by lung disease terms, then by human host. All 95 tier 1 genomes come from `pathogen_complete`, so search that dataset first. Pneumonia is recorded for the top five species.
- **My knowledge:** The species order and tiers are mine. Most disease text is inferred from the species, so it is weak evidence about any single genome.

**Limits**
- **Missing bacteria:** I found no genomes for *Achromobacter*, *Moraxella*, *Mycoplasma*, *Chlamydia*, *Nocardia*, *Staphylococcus epidermidis*, *Haemophilus parainfluenzae*, *Prevotella*, *Fusobacterium*, *Porphyromonas*, *Veillonella* or *Rothia*. This search can't detect them, and their reads could be assigned to relatives or left unclassified.
- **Fungus in the data:** *Candidozyma auris* is a fungus and falls in tier 4. Skip it in a bacteria-only search.
- **Resistance:** The ranking does not show MRSA, carbapenemase genes or other resistance. That needs a separate resistance-gene search.

I did not export files. No ranking warnings came up.

RANKING_ID: be492c004e80
