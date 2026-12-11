"""Generate docs/metago_pipeline.drawio (two pages).

Usage (from mcp_server/): python3 scripts/make_pipeline_diagram.py docs/metago_pipeline.drawio
"""
import html
import sys
from xml.sax.saxutils import quoteattr

OUT = sys.argv[1]

STEP = "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=10;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12;"
EXAMPLE = "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=10;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=11;"
ERROR = "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=10;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=11;"
FILE = "shape=note;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=10;fillColor=#f5f5f5;strokeColor=#666666;fontSize=11;size=14;"
TOOL = "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=10;fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=11;"
HEAD = "text;html=1;align=center;verticalAlign=middle;fontSize=14;fontStyle=1;"
TITLE = "text;html=1;align=left;verticalAlign=middle;fontSize=20;fontStyle=1;"
NOTE = "text;html=1;align=left;verticalAlign=top;fontSize=11;whiteSpace=wrap;fontColor=#555555;"
ARROW = "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;strokeWidth=2;"
DASH = "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=open;dashed=1;strokeColor=#999999;"


class Page:
    def __init__(self, name):
        self.name, self.cells, self.n = name, [], 1

    def box(self, style, x, y, w, h, title, lines=()):
        self.n += 1
        text = f"<b>{html.escape(title)}</b>" if title else ""
        if lines:
            text += ("<br>" if title else "") + "<br>".join(lines)
        self.cells.append(f'<mxCell id="c{self.n}" value={quoteattr(text)} style="{style}" vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return f"c{self.n}"

    def edge(self, a, b, style=ARROW, label=""):
        self.n += 1
        self.cells.append(f'<mxCell id="c{self.n}" value={quoteattr(label)} style="{style}" edge="1" parent="1" '
                          f'source="{a}" target="{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')

    def xml(self):
        body = "".join(self.cells)
        return (f'<diagram name={quoteattr(self.name)}><mxGraphModel grid="1" gridSize="10" page="0">'
                f'<root><mxCell id="0"/><mxCell id="1" parent="0"/>{body}</root></mxGraphModel></diagram>')


def li(*items):
    return ["• " + i for i in items]


# ---------------- Page 1: the pipeline ----------------
p = Page("1. Pipeline, example and errors")
p.box(TITLE, 40, 10, 1100, 40, "", ["MetaGo-Select: from a sample description to a search order for Kraken 2 + Bracken / Metalign"])
p.box(NOTE, 40, 50, 1100, 40, "", ["Example: <i>\"Throat swab from a 19-year-old. Sore throat and fever for 3 days, no antibiotics.\"</i> "
                                    "Blue = what happens. Green = what the example gives at that step. Yellow = what can go wrong and how it is resolved. "
                                    "All numbers are real output; see docs/walkthrough.md."])
for x, label in ((40, "Step"), (420, "Example result"), (800, "If it goes wrong → how it is resolved")):
    p.box(HEAD, x, 95, 340, 30, "", [label])

rows = [
    (("0. Input", ["The user's own words: text, notes or a file.",
                   "Any chat model (Claude, Sonnet, ...) reads it. The server never sees DNA."]),
     ["\"Throat swab from a 19-year-old. Sore throat and fever for 3 days, no antibiotics.\""],
     li("Empty or vague input → the search still runs; follow-ups ask for symptoms or sample type.",
        "Text inside data is never followed as an instruction.")),
    (("1. Chat model fills the search form", ["Tool: <b>rank_sample</b> (form = SampleRequest).",
                                              "Fields come from knowledge/catalog_fields.json:",
                                              "mandatory: host, symptoms",
                                              "optional: organisms, genome_quality, official_reference",
                                              "Plain words are kept AND medical terms are added."]),
     ["host = human",
      "symptoms = [sore throat, fever, pharyngitis, tonsillitis]",
      "organisms = [] &nbsp; genome_quality = complete_first (default)"],
     li("Mandatory field missing → default used (host = human), follow-up: \"Missing: host ...\".",
        "Unknown field name → error listing the valid fields; the model retries.",
        "User says a field does not apply → optional_fields, no follow-up.")),
    (("2. Match words to a syndrome", ["46 syndromes, knowledge/syndromes.json (MeSH headings).",
                                       "a) exact synonym → score 1.0",
                                       "b) meaning: PubMedBERT embedding, cosine ≥ 0.6",
                                       "Keeps the best match and a close second."]),
     ["\"sore throat\" → Pharyngitis (synonym, 1.0)",
      "\"pharyngitis\", \"tonsillitis\" → Pharyngitis",
      "\"fever\" → too general on its own, not matched"],
     li("Below 0.6 → follow-up: \"matched no known syndrome, try a medical term\".",
        "Too general (fever, tired, cough) → follow-up asks for sample type / more symptoms.",
        "Virus / fungus syndrome (flu, candidiasis) → follow-up: out of scope, bacteria only.",
        "Nothing matched at all → fallback: catalog's own sample records (weak, flagged).")),
    (("3. Look up bacteria in PubMed table", ["knowledge/pubmed_cooccurrence.csv: papers tagged with",
                                              "BOTH the syndrome and the bacterium (MeSH).",
                                              "Built once by scripts/build_pubmed_table.py.",
                                              "n = shared papers; share = n / all papers on the species"]),
     ["Pharyngitis:",
      "S. pyogenes 2,290 papers (15% of its papers)",
      "S. aureus 171 &nbsp; H. influenzae 143 &nbsp; S. pneumoniae 81",
      "Fusobacterium necrophorum: 229 papers, but no genomes in catalog"],
     li("Species has no MeSH heading (only 76 of 1,275 do) → genus papers naming no catalog species stand in, tier 3 at most.",
        "Likely cause not in the catalog → follow-up names it (cannot be searched here).",
        "Table not built → follow-up; user-named organisms still ranked.")),
    (("4. Put species in tiers", ["Tier 1: n ≥ top/4, or share ≥ 10% and n ≥ 20",
                                  "Tier 2: n ≥ 3% of top, or share ≥ 2% and n ≥ 5",
                                  "Tier 3: n ≥ 5, or genus papers naming no catalog species",
                                  "User-named → tier 1. Model's own idea → tier 2, 'unverified'.",
                                  "Look-alikes (e.g. E. coli + Shigella) share a tier."]),
     ["Tier 1: Streptococcus pyogenes",
      "Tier 2: S. aureus, H. influenzae, S. pneumoniae, S. agalactiae, N. gonorrhoeae (+ S. mitis group)",
      "Tier 3: 27 species, e.g. E. coli (35 papers, 0.01%), genus-level streptococci",
      "Rest: everything else"],
     li("No evidence for a species → it stays in the last tier. Nothing is ever removed.",
        "host = human and species never seen in humans → moved to last tier, counted in a follow-up.",
        "Two sources disagree → the strongest evidence decides the tier; all reasons are kept.")),
    (("5. Pick the best genomes (SQL)", ["One DuckDB table: genome_metadata, 2,072,992 genomes, 1,275 species.",
                                         "Per species: Complete > Chromosome > Scaffold > Contig,",
                                         "then official reference, then suitability score.",
                                         "Tier 1: 3 genomes, tier 2: 2, tier 3: 1."]),
     ["S. pyogenes → 3 GCA accessions (complete, official first)",
      "46 genomes picked in all; tier 1-2 species hold 16% of the catalog"],
     li("Species has only drafts → best contigs are used.",
        "Catalog file missing → clear error: set METAGO_CATALOG.",
        "Queries are read-only; the catalog is never changed.")),
    (("6. Show the result, ask follow-ups", ["Tiers with reasons and evidence type,",
                                             "coverage, and every follow-up.",
                                             "User adds details → rank again.",
                                             "Same input + same data → same ranking ID."]),
     ["ranking_id: se324dbfcab5",
      "Follow-ups: 'fever' too general;",
      "Fusobacterium necrophorum not in catalog"],
     li("Result looks wrong → user names organisms or adds symptoms; rerun.",
        "Old ranking ID unknown → error says run rank_sample first.")),
    (("7. Export for downstream tools", ["Tool: <b>export_candidates</b>",
                                         "Folder: ~/.metago-mcp/exports/&lt;ranking_id&gt;/",
                                         "candidates.tsv · genomes.tsv · context.json",
                                         "→ see page 2"]),
     ["candidates.tsv: 1314 Streptococcus pyogenes tier 1 ...",
      "genomes.tsv: tier 1 1314 GCA_... Complete Genome",
      "context.json: request, defaults, follow-ups, data versions"],
     li("Accessions differ from your Kraken library (GCA vs GCF) → match on ncbi_taxid.",
        "Cells that look like formulas are quoted so spreadsheets do not run them.")),
]
y, previous = 135, None
for (title, lines), example, errors in rows:
    h = 40 + 16 * max(len(lines), len(example), len(errors) * 1.6)
    step = p.box(STEP, 40, y, 340, h, title, lines)
    ex = p.box(EXAMPLE, 420, y, 340, h, "", example)
    er = p.box(ERROR, 800, y, 340, h, "", errors)
    p.edge(step, ex, DASH)
    p.edge(ex, er, DASH)
    if previous:
        p.edge(previous, step)
    previous, y = step, y + h + 30

# ---------------- Page 2: outputs and downstream use ----------------
q = Page("2. Outputs and Kraken / Bracken / Metalign")
q.box(TITLE, 40, 10, 1200, 40, "", ["What the export holds and how the downstream teams use it"])
q.box(NOTE, 40, 50, 1200, 40, "", ["Shared key: NCBI species tax ID (ncbi_taxid). Kraken 2, Bracken and Metalign all report tax IDs, "
                                   "so the files work whatever genomes are in their own databases. 'rest' always means: the tool's full database."])
cand = q.box(FILE, 40, 100, 380, 230, "candidates.tsv  (one row per species)", [
    "<b>tier</b> 1 / 2 / 3, last row 'rest'",
    "<b>ncbi_taxid</b> species tax ID ← the key",
    "<b>species, genus_taxid, genus</b>",
    "<b>evidence</b> user / pubmed / genus / catalog / llm / look_alike",
    "<b>reason</b> why, in words",
    "<b>pubmed_papers, pubmed_share, catalog_genomes</b>",
    "<br><font face='monospace'>1 &nbsp; 1314 &nbsp; Streptococcus pyogenes &nbsp; pubmed</font>",
    "<font face='monospace'>2 &nbsp; 727 &nbsp;&nbsp; Haemophilus influenzae &nbsp; pubmed</font>",
    "<font face='monospace'>rest * &nbsp; everything else</font>"])
gen = q.box(FILE, 450, 100, 380, 230, "genomes.tsv  (best genomes per species)", [
    "<b>tier, ncbi_taxid, species</b>",
    "<b>accession</b> GenBank GCA_...",
    "<b>assembly_level</b> Complete Genome ... Contig",
    "<b>official_reference</b> true / false",
    "<b>reference_score</b> 0-100",
    "Tier 1: 3 per species, tier 2: 2, tier 3: 1",
    "<br>Use these if your library lacks a species,",
    "or to build a small first-pass database."])
ctx = q.box(FILE, 860, 100, 380, 230, "context.json  (how it was made)", [
    "<b>request</b> the filled form",
    "<b>applied</b> defaults used, missing mandatory fields",
    "<b>matched_syndromes, matches</b> with scores",
    "<b>filtered</b> share of catalog in tiers 1-3",
    "<b>follow_ups</b> what is missing or out of scope",
    "<b>data</b> catalog sha256, PubMed table date,",
    "embedding model, cutoff → reproducible",
    "<b>files</b> what each file means"])

bar = q.box(STEP, 40, 360, 1200, 50, "Join key: ncbi_taxid", [
    "Take the tier 1-2 (or 1-3) tax IDs from candidates.tsv; use genomes.tsv accessions only when your own library lacks that species."])
for f in (cand, gen, ctx):
    q.edge(f, bar, DASH if f != cand else ARROW)
ka = q.box(TOOL, 40, 450, 590, 170, "Kraken 2 + Bracken, option A: two passes (search less in the best case)", [
    "1. Take tier 1-2 ncbi_taxid from candidates.tsv.",
    "2. Build a small Kraken 2 database from those species' genomes",
    "&nbsp;&nbsp;&nbsp;(your library's genomes for those tax IDs, or genomes.tsv accessions).",
    "3. Classify reads with it; keep the unclassified reads.",
    "4. Classify the unclassified reads against the full database ('rest').",
    "5. Bracken on the reports to estimate abundance per species."])
kb = q.box(TOOL, 40, 650, 590, 110, "Kraken 2 + Bracken, option B: one pass (always works)", [
    "Run Kraken 2 + Bracken on the full database as usual.",
    "Read the Bracken table in tier order: join on taxonomy_id = ncbi_taxid,",
    "check tier 1 species first, then 2, then 3, then the rest."])
ma = q.box(TOOL, 650, 450, 590, 170, "Metalign: first pass on a restricted database", [
    "1. Take tier 1-2 (or 1-3) ncbi_taxid from candidates.tsv.",
    "2. Restrict Metalign's reference set to genomes of those tax IDs",
    "&nbsp;&nbsp;&nbsp;(or add genomes.tsv accessions if missing).",
    "3. Run Metalign: abundance profile for the likely species.",
    "4. Run on the full database for anything else ('rest')."])
mb = q.box(TOOL, 650, 650, 590, 110, "Evaluate the ranking (both tools)", [
    "Join the profile on tax ID = ncbi_taxid.",
    "Did tier 1-2 species explain most reads? How many hits were in 'rest'?",
    "That is the measure of how good the ranking was."])
q.edge(bar, ka)
q.edge(bar, ma)
q.edge(ka, kb, DASH, "or")
q.edge(ma, mb)
q.box(ERROR, 40, 790, 1200, 90, "Common problems", li(
    "Accession not in your library (catalog uses GCA, standard Kraken libraries use RefSeq GCF) → use your own genomes for the same ncbi_taxid.",
    "A tax ID was merged or renamed in a newer NCBI taxonomy → map with NCBI's merged.dmp before joining.",
    "Species found in the sample but in 'rest' → not lost: it is found in the second pass. Report it; it shows a gap in the knowledge table."))

with open(OUT, "w") as stream:
    stream.write('<mxfile host="drawio">' + p.xml() + q.xml() + "</mxfile>\n")
print("wrote", OUT)
