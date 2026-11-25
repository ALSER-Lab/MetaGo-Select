Search Tier 1 first: 270 genomes from 45 species, mostly complete genomes. I ranked all 2,072,992 genomes, but this is a search order, not a diagnosis. I haven't exported any files yet.

## What I assumed
- The patients are human, and their fever has no known source.
- Specimen type, hospital or community setting, travel, animal contact, antibiotics and immune status are all unknown.
- The sample is mixed DNA, so each close relative that shares reads with a likely cause is in the same tier.

## Search order

| Tier | Species | Genomes to search | What it holds |
|---|---|---|---|
| **1. Likely and dangerous** | 45 | 270 (up to 6 each) | Common or severe causes, plus close relatives |
| **2. Plausible** | 50 | 150 (up to 3 each) | Less common, or dependent on exposure, hospital stay or weak immunity |
| **3. Flora or contaminants** | 19 | 38 (up to 2 each) | Mouth, skin, gut or environmental bacteria that occasionally cause fever |
| **4. Everything else** | 181 | 181 (1 each) | Nothing was removed |

**Tier 1 main species, in order:**
1. *Escherichia coli*
2. *Staphylococcus aureus*
3. *Klebsiella pneumoniae*
4. *Salmonella enterica*
5. *Streptococcus pneumoniae*
6. *Streptococcus pyogenes*
7. *Neisseria meningitidis*
8. *Streptococcus agalactiae*
9. *Haemophilus influenzae*
10. *Pseudomonas aeruginosa*
11. *Enterococcus faecalis*
12. *Enterococcus faecium*
13. *Acinetobacter baumannii*
14. *Enterobacter hormaechei*
15. *Listeria monocytogenes*
16. *Mycobacterium tuberculosis*
17. *Legionella pneumophila*

**Tier 1 close relatives:** these include *Shigella*, other *Klebsiella*, *Enterobacter* and *Acinetobacter* species, the *S. mitis* group, *N. gonorrhoeae* and *S. argenteus*.

**Tier 2 examples:** *Campylobacter*, *Yersinia enterocolitica*, *Proteus*, *Serratia*, *Citrobacter*, *Burkholderia cepacia* complex, *Vibrio*, *Bacillus anthracis* and *B. cereus*, *Treponema pallidum*, and *Streptococcus suis*.

## Why
- **From the data:** most main Tier 1 species have fever, sepsis, meningitis or pneumonia records. Within a species, genomes sort by reference suitability score, then my preferred strains, then evidence tied to that genome.
- **From my knowledge:** I chose the tiers, species order and close relatives. I also favored named strains that the top references would miss: Typhi CT18, Paratyphi A ATCC 9150, and blood and urine *E. coli* such as CFT073. I confirmed that CT18 and CFT073 are in the Tier 1 search file.

## Limits
- **Some fever causes are missing from the data:** a search can't find them, so a negative result doesn't rule them out. I checked scientific names and found none of these:
  - *Brucella*, *Rickettsia*, *Orientia*, *Coxiella*, *Leptospira*, *Borrelia* and *Bartonella*
  - *Ehrlichia*, *Anaplasma*, *Francisella*, *Yersinia pestis*, *Burkholderia pseudomallei* and *Bordetella*
  - *Mycoplasma*, *Chlamydia*, *Bacteroides*, *Fusobacterium*, *Kingella*, *Nocardia*, *Streptococcus dysgalactiae* and *Staphylococcus epidermidis*
- **Symptom evidence is weak:** most records are inferred for the whole species, and many are "not recorded". I did not count a missing symptom against a species.
- **One fungus remains:** *Candidozyma auris* is in Tier 4 because the server removes nothing. For a bacteria-only search, drop `GCA_003013715.2`, its highest-scoring genome, or any other *C. auris* entry in the Tier 4 list.
- **Some pairs may not separate:** *E. coli* and *Shigella*, *B. anthracis* and *B. cereus*, and *S. pneumoniae* and *S. mitis* need confirmation by another test.
- **Simplified tie-breaks:** the first run failed because the server couldn't write a temporary file. I dropped the disease-text, human-host and official-reference tie-breaks, so genomes with equal scores may be in arbitrary order.

Specimen type and travel or animal exposure would change this ranking most.

RANKING_ID: a4cd1f7b629d
