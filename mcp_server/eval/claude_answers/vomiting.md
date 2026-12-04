Search the 110 Tier 1 genomes first. They cover 22 species, and all are complete genomes. I ranked all 2,072,992 genomes on the server and removed none. This is a search order, not a diagnosis, and I haven't run Kraken or exported any files.

**Assumptions:** human patients with acute vomiting, and a stool or vomit sample. Setting, travel, food, antibiotics, age and immune status are unknown.

| Tier | Species | Genomes to search | Why |
|---|---|---|---|
| **1. Search first** | *S. aureus*, *B. cereus*, *B. paranthracis*, *Salmonella*, *E. coli*, *V. parahaemolyticus*, *V. cholerae*, *C. perfringens*, *Campylobacter jejuni* and *coli*, four *Shigella* species, plus close relatives | 110 (5 per species) | Vomiting toxins and gut infection |
| **2. Plausible** | *C. difficile*, *Yersinia enterocolitica*, *Listeria*, *C. botulinum*, other *Vibrio*, *Aeromonas* and *Campylobacter*, *Cronobacter*, *Sarcina ventriculi*, and others | 99 (3 per species) | Less common, or tied to an exposure |
| **3. Outside the gut, and normal flora** | Meningitis, throat, lung and urinary bacteria; *Klebsiella*, *Enterococcus*, mouth streptococci, and others | 52 (2 per species) | Vomiting from infection elsewhere, or species expected in the sample |
| **4. Everything else** | 214 groups | 214 (1 per group) | Nothing is dropped |

**First genome for the leading species**

| Species | Accession |
|---|---|
| *S. aureus* | GCA_000013425.1 |
| *B. cereus* | GCA_006094295.1 |
| *B. paranthracis* | GCA_024296885.1 |
| *Salmonella enterica* | GCA_000006945.2 |
| *E. coli* | GCA_000005845.2 (harmless lab strain K-12), then GCA_000008865.2 (O157:H7) |
| *V. parahaemolyticus* | GCA_000196095.1 |
| *V. cholerae* | GCA_008369605.1 |

**Where the reasons come from**
- **From the data:** the order within each species. Complete genomes come first, then official references, then strains whose own record mentions vomiting, diarrhoea or gastroenteritis.
- **From my knowledge:** Tiers 2 and 3. Tier 1 is a mix of the data and my knowledge.
- **Correction I made:** three complete *B. paranthracis* genomes come from emetic (vomiting) illness but list symptoms as "not recorded". I re-ranked using disease text as well, so the strain-level emetic records now count; GCA_052947595.1 is now second in its species.

**Be careful with**
- **Viruses:** norovirus and rotavirus are common causes of vomiting, and this bacteria-only search cannot find them.
- **Toxins:** a *S. aureus* or *B. cereus* match doesn't show that toxin was made. Toxin illness can also leave little bacterial DNA.
- **Species matches:** *E. coli* and *Shigella* are hard to separate, as are *B. cereus* and *B. anthracis*. *B. anthracis* is in Tier 1 mainly to tell them apart, so confirm any anthrax match independently. A plain *E. coli* match may just be normal flora.
- **Symptom text:** nearly all of it is copied across a whole species. Missing symptoms don't rule a species out.
- **Gaps:** I found no *Helicobacter*, *Plesiomonas*, *Arcobacter*, *Yersinia pseudotuberculosis*, *Aeromonas caviae* or *Bacteroides* by name. Human DNA isn't included either.
- **One fungus:** *Candidozyma auris* falls in Tier 4. Remove it for a strict bacteria-only search.

**What would change the order:** recent antibiotics or a hospital stay would move *C. difficile* up. Seafood or travel would raise *Vibrio* and *Aeromonas*, and infants would raise *Cronobacter*. Fever with a stiff neck would raise the meningitis bacteria, and needs urgent clinical assessment regardless of this search.

RANKING_ID: 2a4f3f0dd73a
