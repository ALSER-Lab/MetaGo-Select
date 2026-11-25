Search the Tier 1 genomes first: **250 genomes from 25 species, 190 of them complete genomes**. The ranking is saved and all names matched the data. It is a search order, not a diagnosis.

## Search order

| Tier | Species, in order | Genomes to search |
|---|---|---|
| **1. Main causes** | *Streptococcus pneumoniae*, *Neisseria meningitidis*, *Streptococcus agalactiae* (group B strep), *Listeria monocytogenes*, *Haemophilus influenzae*, *Escherichia coli*, *Mycobacterium tuberculosis*, *Salmonella enterica* | 80 (10 per species) |
| **1. Look-alikes** | 17 relatives: other *Neisseria* and *Streptococcus*, *Listeria innocua*, *Shigella*, other *Escherichia*, *Mycobacterium canettii* (two spellings) | 170 (10 per name) |
| **2. Depends on the patient** | 46 species, including *Streptococcus suis*, *Staphylococcus aureus*, *Klebsiella*, *Acinetobacter*, *Pseudomonas aeruginosa*, *Cronobacter*, *Elizabethkingia*, *Treponema pallidum* and *Citrobacter koseri* | 230 (5 per species) |
| **3. Flora, contaminants, rare causes** | 42 species, including *Corynebacterium striatum*, *Streptococcus mutans*, harmless *Neisseria* and *Pseudomonas putida* | 84 (2 per species) |
| **4. Everything else** | 182 groups; nothing was removed | 182 (1 per group) |

The look-alikes are there to keep their reads from being credited to the wrong species. They are not likely causes.

**First genome to use for each main cause:**

| Species | Official reference |
|---|---|
| *S. pneumoniae* | GCA_001457635.1 |
| *N. meningitidis* | GCA_022869645.1 |
| *S. agalactiae* | GCA_001552035.1 |
| *L. monocytogenes* | GCA_000196035.1 |
| *H. influenzae* | GCA_020736045.1 |
| *E. coli* | GCA_000005845.2 |
| *M. tuberculosis* | GCA_000195955.2 |
| *S. enterica* | GCA_000006945.2 |

Within a species, official references come first, then assembly level (complete genomes first), then genomes with their own disease record, then those mentioning meningitis. The last tie-breaker is the suitability score.

## Assumptions
- The sample is spinal fluid (CSF) from human patients.
- Age, travel, antibiotics, immune status and hospital or surgery history are unknown, so I covered all of them.
- Tuberculosis is in Tier 1 because missing it would be serious.

## Where the reasons come from
- **From the data:** Counting only records tied to a specific genome, meningitis is mentioned most for *N. meningitidis* (97), *Listeria* (93), group B strep (77), *S. suis* (61) and *H. influenzae* (19). *E. coli* has 6, and *S. pneumoniae* and *M. tuberculosis* have 4 each.
- **From my knowledge:** The tier order, look-alikes and contaminants. I put *S. pneumoniae*, *E. coli*, *M. tuberculosis* and *Salmonella* high despite few records, and *S. suis* in Tier 2 because it mostly follows pig contact.

## Cautions
- **Most disease labels are copied across a species.** Nearly every *E. coli* genome says "meningitis", so I did not use those labels to choose species.
- **Not every Tier 1 genome is from meningitis.** After the few matching genomes, others fill the remaining places; for example, the third *H. influenzae* is from otitis media.
- **Some causes are missing from the data:** *Borrelia*, *Leptospira*, *Brucella*, *Nocardia*, *Mycoplasma*/*Ureaplasma*, *Rickettsia*, *Bartonella*, *Staphylococcus epidermidis*, *Cutibacterium*, *Streptococcus gallolyticus* and the *S. anginosus* group. A negative search cannot rule these out. *S. epidermidis* and *Cutibacterium* matter most if there is a shunt or recent surgery.
- **One fungus is present.** *Candidozyma auris* could not be removed, so it sits in Tier 4; ignore it for this search.
- **CSF contains little DNA.** Include the human genome and a negative control, and confirm hits by culture or PCR. Don't delay treatment for this search.
- **There are no contamination or completeness measurements** for these genomes.

Newborns, a shunt or surgery, pig contact, or weakened immunity would each move some Tier 2 species up.

RANKING_ID: 406893c9bdd4
