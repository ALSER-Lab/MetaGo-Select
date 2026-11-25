The ranking is done; here is what it shows.

**Search the Tier 1 genomes first (75 genomes, 15 species names).** All 2,072,992 genomes are ranked and none were removed. This is a search order, not a diagnosis.

**The data has no genomes for several common causes of cough:**
- *Bordetella pertussis* (whooping cough)
- *Mycoplasma pneumoniae*
- *Chlamydia pneumoniae* and *C. psittaci*
- *Moraxella catarrhalis*
- *Nocardia*, *Coxiella* and non-tuberculous mycobacteria such as *M. abscessus*

A negative result can't rule these out. Their reads may go unclassified or match a relative. If whooping cough or an atypical pneumonia is possible, add those genomes or test separately.

| Tier | What to search | Genomes in search file |
|---|---|---|
| **1. Likely** | *S. pneumoniae*, *H. influenzae*, *M. tuberculosis*, *L. pneumophila*, *S. aureus*, *K. pneumoniae*, *P. aeruginosa*, plus lookalikes (*S. mitis*, *S. oralis*, *S. pseudopneumoniae*, *S. infantis*, *K. variicola*, *K. quasipneumoniae*, *M. canettii*/"*canetti*") | 75 (5 per name) |
| **2. Plausible** | *Acinetobacter*, *Enterobacter*, *Stenotrophomonas*, *Serratia*, *S. pyogenes*, *Burkholderia cepacia* complex, other *Legionella*, *E. coli* with *Shigella*, and others | 90 (up to 3 per name) |
| **3. Usually flora or contaminants** | *Neisseria* (including *N. meningitidis*), *S. mutans*, *Enterococcus*, *Providencia*, and others | 36 (up to 2 per name) |
| **4. Everything else** | 232 remaining names | 232 (1 each) |

**First genome for each main Tier 1 pathogen**

| Species | Accession |
|---|---|
| *S. pneumoniae* | GCA_001457635.1 |
| *H. influenzae* | GCA_020736045.1 |
| *M. tuberculosis* | GCA_000195955.2 |
| *L. pneumophila* | GCA_001941585.1 |
| *S. aureus* | GCA_000013425.1 |
| *K. pneumoniae* | GCA_000240185.2 |
| *P. aeruginosa* | GCA_000006765.1 |

**Why this order**
- **From the data:** These seven species have 53–98 genome records each, out of 100 with direct disease or symptom records, that mention respiratory illness (*M. tuberculosis* 98, *S. pneumoniae* 97, *L. pneumophila* 53).
- **From my knowledge:** I set the tier placement, the lookalike groups, and TB as a must-not-miss. *Acinetobacter* scored 96 but is in Tier 2 because it is mainly a hospital cause.
- **Within each species:** Official references come first, then suitability score, human-host evidence, direct disease records and respiratory disease wording.

**Limits of the data**
- Most disease and symptom text is copied from the species, not recorded for that genome. *S. pneumoniae* and *S. aureus* never list "cough", so I did not count its absence against them.
- The direct records appear capped at about 100 for most species, so they don't show how common a cause is.
- *H. influenzae* is the only *Haemophilus*, so harmless relatives may be counted as it.
- "*M. canetti*" and "*M. canettii*" look like one species under two spellings, so it gets 10 slots.
- The fungus *Candidozyma auris* remains in Tier 4. Ignore any match to it.

**Assumptions**
- The sample is sputum or similar from human patients.
- Community or hospital setting, antibiotics, travel, animal contact and immune status are unknown.
- Hospital-onset, ventilator or cystic fibrosis patients would move parts of Tier 2 up.

If TB is clinically possible, start TB testing and precautions without waiting for this search. I haven't exported the search files.

RANKING_ID: e3d23b045d56
