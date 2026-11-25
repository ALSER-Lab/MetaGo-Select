Search the 65 tier 1 genomes first, starting with *Vibrio vulnificus* (`GCA_002224265.1`). All 2,072,992 genomes are ranked and nothing was removed. This is a search order, not a diagnosis.

## Tier 1: search first
There are 13 species with 5 genomes each. The table shows the top genome for each, which is also its official reference.

| # | Species | Top genome | Why |
|---|---|---|---|
| 1 | *Vibrio vulnificus* | GCA_002224265.1 | Best fit for the exposure and speed. The data list necrotizing fasciitis and wound infection. |
| 2 | *Streptococcus pyogenes* | GCA_900475035.1 | Common cause of fast-spreading skin infection. The data list erysipelas and Fournier gangrene. |
| 3 | *Staphylococcus aureus* | GCA_000013425.1 | Very common in any hand wound (my knowledge). |
| 4 | *Aeromonas hydrophila* | GCA_000014805.1 | Water wounds. The data list skin and soft tissue infection. |
| 5 | *Aeromonas dhakensis* | GCA_002285935.1 | The data list necrotizing fasciitis and cellulitis. |
| 6 | *Photobacterium damselae* | GCA_038086725.1 | Severe marine wound infection (my knowledge; the data say "not recorded"). All five genomes are subsp. *damselae*, the one that infects people. |
| 7 | *Vibrio parahaemolyticus* | GCA_000196095.1 | Seafood species. The data mention only diarrhea; its wound role is my knowledge. |
| 8 | *Vibrio alginolyticus* | GCA_023650915.1 | The data list wound infection. |
| 9 | *Aeromonas veronii* | GCA_008693705.1 | Water wounds (my knowledge). |
| 10 | *Streptococcus iniae* | GCA_000831485.1 | Hand cellulitis after handling fish (my knowledge; the data say "not recorded"). |
| 11 | *Shewanella algae* | GCA_009183365.2 | The data list wound and skin infection. |
| 12 | *Vibrio diabolicus* | GCA_011801455.1 | Included mainly because it is easily confused with *V. alginolyticus*. |
| 13 | *Vibrio antiquarius* | GCA_000024825.1 | Same reason. Only one complete genome exists, so its other four are drafts. |

## Later tiers
- **Tier 2 (23 species, 69 genomes):**
  - Other water or fish species, including *V. cholerae*, *V. harveyi*, *V. fluvialis* and *Edwardsiella tarda*.
  - Close relatives that could take tier 1 reads.
  - *Streptococcus agalactiae*, *Clostridium perfringens*, *Pseudomonas aeruginosa* and the *Klebsiella pneumoniae* relatives.
- **Tier 3 (31 species, 62 genomes):** wound colonizers, contaminants and mixed-infection partners. *E. coli*, *Shigella* and *Salmonella* are kept together here.
- **Tier 4 (228 groups, 228 genomes):** everything else. It includes the fungus *Candidozyma auris*, which you can ignore.

## Assumptions
- The infection began in the community within hours to days, with saltwater or brackish exposure.
- There was no recent hospital care, unusual travel or known antibiotic use, and immune status is unknown.
- Liver disease or immune suppression would strengthen *V. vulnificus*. Freshwater exposure would move *Aeromonas* up.

## How genomes were ordered
- **Within a species:** official reference first, then assembly completeness, subsp. *damselae* (affects only *P. damselae*), suitability score, and direct clinical evidence.
- **Ties:** many complete genomes score the same, so the order among non-reference ones means little.
- **Source:** 61 of the 65 tier 1 genomes come from `pathogen_complete`.

## What the data can't show
- **Missing species:** I found no genomes for these, so this search cannot identify them:
  - Seafood or water: *Erysipelothrix* (classic in fish handlers), *Mycobacterium marinum* (usually slow), *Aeromonas caviae*, *Vibrio* (now *Grimontia*) *hollisae*.
  - Other skin or soft tissue: *Streptococcus dysgalactiae*, *Clostridium septicum*.
  - Skin flora: *Staphylococcus epidermidis*, *Cutibacterium*.
- **Effect on reads:** DNA from a missing species may be left unclassified or assigned to a relative. A negative result does not rule it out.
- **Disease text:** most entries are inferred from the species rather than recorded for that genome. I treated "not recorded" as unknown.

I did not export files; the next step is exporting this ranking to get the accession lists and Kraken script. If this is a current patient, the search shouldn't delay urgent care, because these infections can worsen within hours.

RANKING_ID: 7520c83d7ae7
