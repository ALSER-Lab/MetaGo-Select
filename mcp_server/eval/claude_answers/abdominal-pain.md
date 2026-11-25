Start with the 19 species in Tier 1, using the 114 genomes chosen for them. 112 of these come from `pathogen_complete`. **None of your four datasets contains *Helicobacter pylori*, the best-known bacterial cause of stomach pain, so this search cannot find it.** Add *H. pylori* genomes or run a separate test for it.

## Assumptions
- "Stomach pain" means abdominal pain of unknown cause.
- The sample is stool or another gut specimen from human patients.
- I assumed nothing about hospital stay, recent antibiotics, travel, food exposure or weakened immunity.
- A stomach biopsy would make the missing *Helicobacter* even more important.

## Search order

| Tier | Search | Genomes | Why |
|---|---|---|---|
| **1. First** | *Campylobacter jejuni, C. coli; Salmonella enterica; E. coli;* four *Shigella* species; *Yersinia enterocolitica; Clostridioides difficile; Clostridium perfringens; Vibrio parahaemolyticus; Bacillus cereus; E. albertii* | 114 (6 per species) | Main gut pathogens that cause pain or cramps |
| **2. Next** | *V. cholerae* and other vibrios, *Aeromonas*, other campylobacters, *Staphylococcus aureus, Listeria monocytogenes, Klebsiella oxytoca, Clostridium botulinum, Sarcina ventriculi, Mycobacterium tuberculosis* and others (28 species) | 84 (up to 3 each) | Less common, or depend on exposure or toxins |
| **3. Background** | *Enterococcus, Klebsiella pneumoniae, Enterobacter, Citrobacter, Proteus*, mouth streptococci, *Pseudomonas* and others (35 species) | 69 (up to 2 each) | Flora and contaminants that could cause false matches |
| **4. Rest** | The other 213 groups | 213 (1 each) | Nothing was deleted |

- **Close relatives:** Tier 1 also includes *E. fergusonii* and four *B. cereus* relatives (*paranthracis, cytotoxicus, thuringiensis, anthracis*). They are mainly there to help tell similar reads apart.
- **Choosing genomes:** I sorted by suitability score, then official reference status, then evidence of a human host. For ties, I preferred well-known strains so different disease types are covered, such as Typhi, Paratyphi A and Enteritidis for *Salmonella*.

## Where the reasons come from
- **Your data:** Abdominal pain is recorded for *C. jejuni, Salmonella, E. coli, Shigella, Yersinia* and *B. cereus*. Nearly all of these tags are inferred for the whole species, and only seven of the records I checked had evidence from the genome itself.
- **My knowledge:** I added *C. difficile, C. perfringens, C. coli* and *V. parahaemolyticus* to Tier 1. Tier 2, most of Tier 3 and the preferred strains are also my choices.
- **Where I overrode the data:** *Streptococcus pyogenes* and *Neisseria gonorrhoeae* carry the pain tag, but usually from throat or pelvic infection. They are in Tier 3.

## Before you run it
- **Other gaps:** I also found no *Yersinia pseudotuberculosis, Tropheryma whipplei, Plesiomonas, Arcobacter* or *Bacteroides*. With so little normal gut flora, expect many unclassified reads and some false matches.
- **What a match means:** *E. coli*, *C. difficile*, *C. perfringens* and *S. aureus* can be harmless carriage. Confirm toxin or virulence genes, because Kraken 2 cannot reliably separate *E. coli* from *Shigella*.
- ***B. anthracis*:** Treat any match as a likely *B. cereus* relative until a specific test confirms it.
- **Fungus in Tier 4:** *Candidozyma auris* is a fungus, so remove it for a bacteria-only search.
- **Mislabelled group:** `GCA_050524305.1` is an unnamed *B. cereus* group species that was placed under *B. cereus*.

This is a search order, not a diagnosis. I have not exported any files or run Kraken 2. Specimen type, recent antibiotics, travel and seafood exposure would change the order most.

RANKING_ID: 8d4a495857df
