Search tier 1 first: 55 genomes from 11 species, led by *S. aureus*, *Enterococcus* and the oral streptococci. All four datasets are in the ranking (2,072,992 genomes). This is a search order, not a diagnosis. Nothing has been exported, and Kraken has not been run.

## What to search, in order

| Tier | Search-file genomes | Species | Why they are here |
|---|---|---|---|
| **1** | 55 (5 per species) | *S. aureus*, *E. faecalis*, *S. mitis*, *S. oralis*, *S. mutans*, *E. faecium*, *S. agalactiae*, plus lookalikes *S. argenteus*, *S. schweitzeri*, *S. pneumoniae*, *S. pseudopneumoniae* | Main causes |
| **2** | 84 (3 per species) | *S. pyogenes*, *S. equi*, *S. suis*, other streptococci, *E. hirae*, *S. pseudintermedius*, *Corynebacterium striatum*, *H. influenzae*, several *Neisseria*, *Campylobacter fetus*, *Pseudomonas*, *Serratia*, *E. coli*/*Shigella*, *Klebsiella*, *Listeria*, *Salmonella*, *Edwardsiella tarda* | Less common causes and relatives |
| **3** | 64 (2 per species) | *Acinetobacter*, *Enterobacter*, *Proteus*, *Stenotrophomonas*, *Bacillus cereus*, *Legionella*, *Mycobacterium tuberculosis* and others | Rare causes, other bloodstream bacteria, contaminants |
| **4** | 224 (1 per species) | Everything else | Safety net |

First genome for each main tier 1 species:

| Species | Assembly |
|---|---|
| *S. aureus* | GCA_000013425.1 |
| *E. faecalis* | GCA_046845785.1 |
| *S. mitis* | GCA_001281025.1 |
| *S. oralis* | GCA_900637025.1 |
| *S. mutans* | GCA_019048645.1 |
| *E. faecium* | GCA_009734005.2 |
| *S. agalactiae* | GCA_001552035.1 |

## Data versus my knowledge
- **From the data:** genomes directly recorded as endocarditis include *S. oralis* (68), *S. mitis* (15), *S. mutans* (8) and *C. fetus* (3). *E. faecium*, *S. equi*, *E. tarda* and *N. elongata* have one each.
- **From my knowledge:** *S. aureus*, *E. faecalis* and *S. agalactiae* have no endocarditis records in the data. I put them in tier 1 anyway because most disease text is copied across a species, so absence proves little. Most of tier 2 and all of tier 3 are also my judgement.
- **Within a species:** I ranked by suitability score, then assembly completeness, official reference status, direct evidence, and endocarditis or bloodstream wording.

## Missing from the data
A negative search **can't rule out** these, so get references for them before relying on one:
- **Coagulase-negative staphylococci:** *S. epidermidis* and *S. lugdunensis*. They matter most with prosthetic valves or devices.
- **Streptococci and relatives:** *S. gallolyticus*, *S. sanguinis*, *S. gordonii*, the *anginosus* group, *Abiotrophia*, *Granulicatella* and *Gemella*.
- **HACEK group:** *Aggregatibacter*, *Cardiobacterium*, *Eikenella* and *Kingella*. *H. influenzae* and *N. elongata* are only distant or partial stand-ins.
- **Culture-negative causes:** *Bartonella*, *Coxiella*, *Brucella* and *Tropheryma*.
- **Skin flora:** *Cutibacterium*.

## Assumptions and cautions
- **Patient:** I assumed an adult, with valve type, device, drug use, travel, animal contact and antibiotics all unknown.
- **Lookalikes:** a *S. mitis*/*oralis*/*pneumoniae* call needs confirming because they share much of their sequence.
- **Human DNA:** remove human reads first. Blood DNA is mostly human, and no human genome is in these datasets.
- **One fungus:** *Candidozyma auris* remains in tier 4 because the ranking deletes nothing. Ignore or drop it.
- **Draft reference:** the official *E. faecalis* reference (GCA_000393015.1) is a scaffold, so complete genomes outrank it.

RANKING_ID: b5f96a26f39a
