Search these 30 genomes first: five each from six species. I ranked all 2,072,992 genomes in the four datasets and deleted none. This is a search order, not a diagnosis.

## My assumptions
- The sample is human skin (swab, lesion or biopsy), possibly with some blood.
- Patients are from the community, with unknown immune status, travel, animal or water exposure, and antibiotic use.
- More than one patient has the rash, so contagious causes got extra weight.

## Search first (tier 1)

| Species | Start with | Why | Reason comes from |
|---|---|---|---|
| *Staphylococcus aureus* | GCA_000013425.1 | Impetigo, toxin rashes | Data (rash listed) and my knowledge |
| *Streptococcus pyogenes* | GCA_900475035.1 | Scarlet fever, cellulitis | Data (rash listed) and my knowledge |
| *Neisseria meningitidis* | GCA_022869645.1 | Petechiae or purpura; urgent to rule out | Data (rash listed) and my knowledge |
| *Treponema pallidum* | GCA_000410535.2 | Secondary syphilis, yaws | Syphilis and yaws in data; rash link is my knowledge |
| *Staphylococcus argenteus* | GCA_000236925.1 | Easily mistaken for *S. aureus* | My knowledge |
| *Neisseria gonorrhoeae* | GCA_013030075.1 | Disseminated infection; easily mistaken for *N. meningitidis* | Disseminated infection in data; rash link is my knowledge |

Within each species, I put official NCBI references first. The order after that is suitability score, disease recorded for that exact genome, rash recorded, and human host.

## Search next

| Tier | Search list | What it holds |
|---|---|---|
| 2 | 41 species, 123 genomes | **Possible causes:** *Pseudomonas aeruginosa*, *Salmonella*, *Vibrio vulnificus*, group B strep, leprosy bacteria, *Corynebacterium*, *Bacillus anthracis*, *Yersinia enterocolitica* and animal-contact species. *E. coli* and *Shigella* are here as *Salmonella* look-alikes. |
| 3 | 30 species, 60 genomes | **Colonizers, contaminants and rare causes:** *Enterococcus*, *Acinetobacter*, *Klebsiella*, *Stenotrophomonas* and others, mostly from my knowledge. |
| 4 | 218 groups, 218 genomes | **Everything else.** It includes *Candidozyma auris*, a fungus, so remove it for a bacteria-only search. |

## What to watch for
- **Missing causes:** I found no genomes for *Borrelia* (Lyme), *Rickettsia*, *Orientia*, *Bartonella*, *Leptospira*, *Ehrlichia*, *Francisella*, *Brucella*, *Mycoplasma*, *Streptobacillus*, *Erysipelothrix*, *Streptococcus dysgalactiae*, *Mycobacterium marinum*, *M. ulcerans* or *Haemophilus ducreyi*. A negative search can't rule these out.
- **Missing skin flora:** *Staphylococcus epidermidis*, *Cutibacterium* and *Micrococcus* are also absent. Their reads could be assigned to relatives such as *S. aureus*, so add references for them before trusting a *S. aureus* hit.
- **Weak rash evidence:** Almost all rash labels are inferred from the species or genus. Only four genomes have rash recorded directly: one *S. aureus* (GCA_038449155.1, included in tier 1), one *V. vulnificus* and two *C. auris*. I did not treat missing symptoms as evidence against a species.
- **Limited strain variety:** Two *S. pyogenes* picks (GCA_001014285.1 and GCA_001014305.1) look near-identical. The *T. pallidum* picks are all the syphilis subspecies, with no yaws or bejel.
- ***Salmonella* Typhi:** The lead *Salmonella* reference is Typhimurium. If you suspect typhoid, add a Typhi genome.
- **Not covered:** Viruses and fungi also cause many rashes.

Specimen type, tick or travel exposure, and fever or purpura would change this order most. I haven't exported the search files or run Kraken.

RANKING_ID: 73c0df5ab4d7
