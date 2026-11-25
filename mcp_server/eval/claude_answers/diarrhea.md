Start with the 156 genomes in tier 1, then add tiers 2 and 3. I ranked all 2,072,992 genomes and removed none. This is a search order, not a diagnosis, and I haven't exported any files.

**Assumptions:** human stool, mixed DNA, bacteria only, acute diarrhea. Setting, antibiotics, travel, food and immune status are unknown, so I covered all of them.

| Tier | Search | Genomes in search file | Why |
|---|---|---|---|
| 1 | *Salmonella enterica*, *E. coli*, *Campylobacter jejuni* and *C. coli*, *C. difficile*, 4 *Shigella* species, *Vibrio cholerae* and *V. parahaemolyticus*, *Yersinia enterocolitica*, *E. albertii* | 156 (12 per species) | Established causes |
| 2 | *C. perfringens*, *Bacillus cereus* and relatives, *S. aureus*, *Aeromonas*, other *Campylobacter* and *Vibrio*, *Klebsiella oxytoca* and others | 108 (4 per species) | Toxin-related, less common or exposure-dependent causes |
| 3 | *Klebsiella pneumoniae*, *Enterococcus*, *Citrobacter*, *Proteus*, *Enterobacter* and others | 50 (2 per species) | Gut carriage or hospital overgrowth; a hit is usually not the cause |
| 4 | All 230 other groups | 230 (1 each) | Safety net |

**Within each species:** a hand-picked strain panel comes first, then NCBI reference genomes, then assembly completeness. After that come records with evidence for that exact genome, then diarrhea text.
- **Panel:** for *E. coli* it includes O157:H7, O104:H4, O26, O111, O103, ETEC, EAEC and EPEC strains; for *Salmonella*, Typhi, Paratyphi A, Enteritidis, Typhimurium and others. I checked that the panel accessions exist, and the strain choices come from my knowledge.
- **Sources:** 154 of the 156 tier 1 genomes are complete, 1 is chromosome-level and 1 is contig-level (*S. boydii*).

**From the data:** assembly quality, reference status and some symptom support. Among complete genomes, diarrhea or other GI terms appear on records for that exact genome for *E. coli* (90), *C. jejuni* (51) and *S. enterica* (31).

**From my knowledge:** most tier placement and which relatives stay together. *Shigella* and *E. coli* are kept in one tier because their DNA is nearly identical.

**Check before using:**
- **Symptoms are mostly inferred:** most records carry species-level text, so it adds little for individual genomes.
- **No coverage found:** *Yersinia pseudotuberculosis*, *Plesiomonas*, *Arcobacter*, *Helicobacter* and *Bacteroides* are absent from the species listing or searches I ran, as is *Hafnia alvei*. A negative search can't rule these out. Most normal gut anaerobes also appear to be missing, so use a broader background database to avoid false matches.
- **Fungus in tier 4:** *Candidozyma auris* is in the data. Drop it for a bacteria-only search.
- **Pathotypes:** *E. coli* is a normal gut resident, so confirm toxin and virulence genes (such as *stx*, *eae*, *elt/est*) and *C. difficile* toxin genes. Kraken labels won't settle those.
- **Not covered:** viruses and parasites, both common causes of diarrhea.

**What would change the order:** recent antibiotics or hospitalization (*C. difficile* first), seafood or travel (*Vibrio*, *Shigella* and ETEC up), bloody stool (Shiga toxin *E. coli*, *Shigella* and *Campylobacter* up).

RANKING_ID: 19ee67eafc74
