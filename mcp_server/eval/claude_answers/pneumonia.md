Start with Tier 1: 135 genomes covering 8 likely pneumonia bacteria plus the close relatives most easily confused with them. Then search Tiers 2 and 3. I ranked all 2,072,992 genomes, with no warnings. I haven't exported any files or run Kraken.

**Important gap:** several real pneumonia causes have no genomes in these four datasets, so a negative search can't rule them out:
- **Atypical causes:** *Mycoplasma*, *Chlamydia*/*Chlamydophila*, *Coxiella* and *Bordetella*.
- **Other airway causes:** *Moraxella*, *Nocardia* and *Achromobacter*.
- **Exposure-related causes:** *Burkholderia pseudomallei*, *Yersinia pestis*, *Francisella* and *Legionella longbeachae*.
- **Non-TB mycobacteria:** *M. avium*, *M. abscessus* and *M. kansasii*.
- **Aspiration-related and oral bacteria:** *Fusobacterium*, *Prevotella*, *Veillonella* and *Streptococcus anginosus*.

Add references for these before relying on a negative result.

## Search order

| Tier | Groups | Genomes to search | Likely causes or role |
|---|---|---|---|
| 1 | 27 | 135 (up to 5 each) | *S. pneumoniae, H. influenzae, S. aureus, K. pneumoniae, P. aeruginosa, L. pneumophila, A. baumannii, E. coli*, plus relatives |
| 2 | 31 | 93 (up to 3 each) | *M. tuberculosis, Serratia, Stenotrophomonas, Enterobacter*, other *Klebsiella*, *S. pyogenes, S. agalactiae, Proteus, Citrobacter, B. cepacia* complex, *Elizabethkingia, N. meningitidis*, plus relatives |
| 3 | 29 | 58 (up to 2 each) | Oral flora, colonisers, contaminants and rare causes: *Enterococcus, Corynebacterium striatum*, other *Neisseria*, other *Legionella, Pasteurella, B. cereus/anthracis* |
| 4 | 208 | 208 (1 each) | Everything else |

**Best genome for each main Tier 1 species:**

| Species | Accession |
|---|---|
| *S. pneumoniae* | GCA_001457635.1 |
| *H. influenzae* | GCA_020736045.1 |
| *S. aureus* | GCA_000013425.1 |
| *K. pneumoniae* | GCA_000240185.2 |
| *P. aeruginosa* | GCA_000006765.1 |
| *L. pneumophila* | GCA_001941585.1 |
| *A. baumannii* | GCA_009035845.1 |
| *E. coli* | GCA_000005845.2 |

**Relatives in Tier 1:** these include *S. mitis* and *S. pseudopneumoniae* for pneumococcus, and *Shigella* and *Salmonella* for *E. coli*. They are there to reduce misassigned reads, and most are not suspected causes. Reads from the pneumococcus group need confirmation, because *S. mitis* and related species are normal mouth flora.

**TB:** *M. tuberculosis* leads Tier 2 (GCA_000195955.2). Search Tiers 1 and 2 together if TB is plausible.

## Where the reasons come from
- **Data:** within each species, I ordered genomes by suitability score, then completeness, pneumonia record, whether that record is for the genome itself, and human host. All 27 Tier 1 groups have complete genomes, and 127 of the 135 chosen are complete.
- **My biology knowledge:** tier placement, relatives, normal flora and the list of missing species.
- **Weak evidence:** only 1,009 genomes have a direct pneumonia record. About 1.1 million others with one only inherit it from their species or genus. It even appears for 100% of *Mannheimia haemolytica*, mainly a livestock pathogen, so I didn't use it alone to set tiers. Genome counts don't show how common a cause is.

## Assumptions
- The sample is human, probably sputum or deep-airway fluid.
- The setting is unknown, so I covered both community and hospital causes.
- Age, immune status, travel, exposures and recent antibiotics are also unknown.
- Human DNA needs to be removed or included as a Kraken reference.
- Viruses and fungi are out of scope, but the fungus *Candidozyma auris* is in the data and falls in Tier 4. Remove it for a strictly bacterial search.

This is a search order, not a diagnosis. If you can answer one thing later, tell me the setting and specimen: hospital or ventilated versus community, and sputum versus BAL. That would change the order most.

RANKING_ID: 65b9d8d3b67a
