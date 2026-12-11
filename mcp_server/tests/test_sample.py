"""rank_sample on a tiny fake catalog, a small PubMed table and a word-overlap embedder (no model download)."""

import csv
import json
import shutil
from dataclasses import replace
from pathlib import Path

import duckdb
import numpy as np
import pytest

from metago_mcp import sample
from metago_mcp.catalog import Catalog
from metago_mcp.knowledge import Knowledge, Link, normalize
from metago_mcp.sample import SampleRequest, tier_for
from metago_mcp.store import Store, UserError

REAL_KNOWLEDGE = Path(__file__).resolve().parents[1] / "knowledge"

# taxid, name, genus taxid, genus, human, genomes as (accession, level, official, score)
SPECIES = [
    (1314, "Streptococcus pyogenes", 1301, "Streptococcus", True,
     [("GCA_1", "Contig", False, 90), ("GCA_2", "Complete Genome", False, 50), ("GCA_3", "Complete Genome", True, 40),
      ("GCA_4", "Chromosome", False, 99)]),
    (1313, "Streptococcus pneumoniae", 1301, "Streptococcus", True, [("GCA_10", "Complete Genome", True, 80)]),
    (28037, "Streptococcus mitis", 1301, "Streptococcus", True, [("GCA_11", "Contig", False, 30)]),
    (562, "Escherichia coli", 561, "Escherichia", True, [("GCA_20", "Complete Genome", True, 90), ("GCA_21", "Contig", False, 10)]),
    (623, "Shigella flexneri", 620, "Shigella", True, [("GCA_22", "Complete Genome", False, 70)]),
    (573, "Klebsiella pneumoniae", 570, "Klebsiella", True, [("GCA_30", "Complete Genome", True, 90)]),
    (727, "Haemophilus influenzae", 724, "Haemophilus", True, [("GCA_40", "Scaffold", False, 60)]),
    (99001, "Fusobacterium rarum", 848, "Fusobacterium", True, [("GCA_50", "Contig", False, 20)]),
    (1280, "Staphylococcus aureus", 1279, "Staphylococcus", True, [("GCA_60", "Complete Genome", True, 95), ("GCA_61", "Contig", False, 5), ("GCA_62", "Contig", False, 6)]),
    (90370, "Salmonella fishonly", 590, "Salmonella", False, [("GCA_70", "Contig", False, 20)]),
]

# syndrome, level, taxid, name, papers_both, papers_taxon
LINKS = [
    ("pharyngitis", "species", 1314, "Streptococcus pyogenes", 4000, 20000),
    ("pharyngitis", "species", 1313, "Streptococcus pneumoniae", 300, 40000),
    ("pharyngitis", "species", 727, "Haemophilus influenzae", 200, 15000),
    ("pharyngitis", "species", 1280, "Staphylococcus aureus", 6, 90000),
    ("pharyngitis", "species", 90370, "Salmonella fishonly", 900, 1000),
    ("pharyngitis", "genus", 848, "Fusobacterium", 400, 5000),
    ("pharyngitis", "outside_catalog", "outside:Mycoplasma pneumoniae", "Mycoplasma pneumoniae", 1500, 9000),
    ("uti", "species", 562, "Escherichia coli", 9000, 300000),
    ("uti", "species", 573, "Klebsiella pneumoniae", 2000, 30000),
]


class WordEmbedder:
    """Bag of words over a fixed vocabulary: phrases sharing words are close."""
    name = "test-words"

    def __init__(self):
        self.vocab: dict[str, int] = {}

    def encode(self, texts):
        rows = []
        for text in texts:
            vector = np.zeros(512)
            for word in normalize(text).split():
                vector[self.vocab.setdefault(word, len(self.vocab)) % 512] += 1
            rows.append(vector / (np.linalg.norm(vector) or 1))
        return np.vstack(rows)


@pytest.fixture
def world(tmp_path):
    db = tmp_path / "catalog.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("""CREATE TABLE genome_metadata (assembly VARCHAR, scientific_name VARCHAR, species_tax_id BIGINT,
            level VARCHAR, official_reference BOOLEAN, reference_suitability_score DOUBLE, genus_tax_id BIGINT,
            genus_name VARCHAR, human_host_evidence BOOLEAN, symptoms VARCHAR, diseases VARCHAR, evidence_scope VARCHAR)""")
        for taxid, name, gid, genus, human, genomes in SPECIES:
            for accession, level, official, score in genomes:
                symptoms = "fever;cough" if taxid == 1280 else "fever"
                scope = "direct_assembly" if taxid == 1280 else "species_inference"
                con.execute("INSERT INTO genome_metadata VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            [accession, f"{name} strain X", taxid, level, official, score, gid, genus, human,
                             symptoms, "", scope])
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    for name in ("syndromes.json", "look_alikes.json", "catalog_fields.json"):
        shutil.copy(REAL_KNOWLEDGE / name, knowledge / name)
    with (knowledge / "pubmed_cooccurrence.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["syndrome_id", "mesh", "level", "taxid", "name", "papers_both", "papers_taxon", "papers_syndrome"])
        for sid, level, taxid, name, both, total in LINKS:
            writer.writerow([sid, sid, level, taxid, name, both, total, 50000])
    with (knowledge / "pubmed_taxa.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["taxid", "name", "papers_total"])
        for taxid, name, *_ in SPECIES:
            writer.writerow([taxid, name, 0 if taxid == 99001 else 1000])
    from metago_mcp.config import Config
    config = Config(home=tmp_path / "home", allowed_dirs=(), catalog=db, knowledge_dir=knowledge, match_cutoff=0.6)
    store = Store(config)
    return store, Catalog(config), Knowledge(config, WordEmbedder())


def run(world, **fields):
    store, catalog, knowledge = world
    out = sample.rank_sample(store, catalog, knowledge, SampleRequest(**fields))
    return out, sample.load_result(store, out["ranking_id"])


def tiers(result):
    return {c["species"]: c["tier"] for c in result["candidates"]}


def test_tier_rule():
    link = lambda n, total: Link("x", "species", "1", "x", n, total, 100)
    assert tier_for(link(1000, 100000), 4000) == 1        # a quarter of the top
    assert tier_for(link(25, 100), 4000) == 1             # most of its papers are about this
    assert tier_for(link(150, 100000), 4000) == 2         # 3.75% of the top
    assert tier_for(link(30, 100000), 4000) == 3          # many papers overall, few on this
    assert tier_for(link(6, 200), 4000) == 2
    assert tier_for(link(6, 90000), 4000) == 3
    assert tier_for(link(4, 10), 4000) is None


def test_sore_throat(world):
    out, result = run(world, symptoms=["sore throat"], host="human")
    t = tiers(result)
    assert out["matched_syndromes"] == ["Pharyngitis (bacteria)"]
    assert t["Streptococcus pyogenes"] == 1
    assert t["Streptococcus pneumoniae"] == 2
    assert t["Haemophilus influenzae"] == 2
    assert t["Staphylococcus aureus"] == 3
    # Look-alike of S. pneumoniae comes along at the same tier.
    assert t["Streptococcus mitis"] == 2
    # Genus fallback: the species has no papers of its own.
    fuso = next(c for c in result["candidates"] if c["species"] == "Fusobacterium rarum")
    assert (fuso["tier"], fuso["evidence"]) == (3, "genus")
    # Host filter: never recorded in humans, so left to the last tier.
    assert "Salmonella fishonly" not in t
    assert any("Mycoplasma pneumoniae" in f for f in out["follow_ups"])
    assert any("no record in humans" in f for f in out["follow_ups"])


def test_best_genomes_complete_and_official_first(world):
    _, result = run(world, symptoms=["pharyngitis"], host="human")
    picked = [g["accession"] for g in result["genomes"] if g["species"] == "Streptococcus pyogenes"]
    assert picked == ["GCA_3", "GCA_2", "GCA_4"]          # 3 for tier 1: official complete, complete, chromosome
    _, result = run(world, symptoms=["pharyngitis"], host="human", genome_quality="any", official_reference="ignore")
    picked = [g["accession"] for g in result["genomes"] if g["species"] == "Streptococcus pyogenes"]
    assert picked == ["GCA_4", "GCA_1", "GCA_2"]          # by score only


def test_missing_mandatory_fields_still_search(world):
    out, result = run(world, symptoms=["burning when I pee"])
    assert result["applied"]["missing_mandatory"] == ["host"]
    assert result["applied"]["host"] == "human"
    assert any(f.startswith("Missing: host") for f in out["follow_ups"])
    t = tiers(result)
    assert t["Escherichia coli"] == 1 and t["Shigella flexneri"] == 1   # E. coli/Shigella kept together
    out, result = run(world, symptoms=["burning when I pee"], optional_fields=["host"])
    assert result["applied"]["missing_mandatory"] == []


def test_nothing_given_still_returns(world):
    out, result = run(world)
    assert result["candidates"] == []
    assert set(result["applied"]["missing_mandatory"]) == {"host", "symptoms"}
    assert any("search everything" in f for f in out["follow_ups"])


def test_virus_is_out_of_scope(world):
    out, _ = run(world, symptoms=["flu"], host="human")
    assert out["matched_syndromes"] == ["Influenza, Human (virus)"]
    assert any("virus" in f and "bacteria only" in f for f in out["follow_ups"])


def test_user_organisms_and_llm_suggestions(world):
    _, result = run(world, organisms=["Klebsiella pneumoniae", "Nonexistus bacterium"], host="human",
                    llm_suggestions=[{"species": "Staphylococcus aureus", "reason": "skin flora"}])
    by_name = {c["species"]: c for c in result["candidates"]}
    assert (by_name["Klebsiella pneumoniae"]["tier"], by_name["Klebsiella pneumoniae"]["evidence"]) == (1, "user")
    assert (by_name["Staphylococcus aureus"]["tier"], by_name["Staphylococcus aureus"]["evidence"]) == (2, "llm")
    assert any("Nonexistus" in f for f in result["follow_ups"])


def test_unmatched_symptom_falls_back_to_catalog_records(world):
    out, result = run(world, symptoms=["a bad cough"], host="human")
    assert out["matched_syndromes"] == []
    by_name = {c["species"]: c for c in result["candidates"]}
    assert by_name["Staphylococcus aureus"]["evidence"] == "catalog"
    assert any("matched no known syndrome" in f for f in out["follow_ups"])


def test_same_input_same_id(world):
    a, _ = run(world, symptoms=["sore throat"], host="human")
    b, _ = run(world, symptoms=["sore throat"], host="human")
    c, _ = run(world, symptoms=["sore throat"], host="any")
    assert a["ranking_id"] == b["ranking_id"] != c["ranking_id"]


def test_unknown_optional_field(world):
    with pytest.raises(UserError):
        run(world, optional_fields=["location"])


def test_export_files(world):
    store = world[0]
    out, result = run(world, symptoms=["sore throat"], host="human")
    exported = sample.export_candidates(store, out["ranking_id"])
    folder = Path(exported["folder"])
    assert exported["files"] == ["candidates.tsv", "context.json", "genomes.tsv"]
    rows = list(csv.DictReader((folder / "candidates.tsv").open(), delimiter="\t"))
    assert rows[-1]["tier"] == "rest"
    assert rows[0]["ncbi_taxid"] == "1314" and rows[0]["tier"] == "1"
    assert [r["tier"] for r in rows[:-1]] == sorted(r["tier"] for r in rows[:-1])
    genomes = list(csv.DictReader((folder / "genomes.tsv").open(), delimiter="\t"))
    assert len(genomes) == len(result["genomes"]) and genomes[0]["accession"].startswith("GCA_")
    context = json.loads((folder / "context.json").read_text())
    assert context["applied"]["host"] == "human" and "candidates.tsv" in context["files"]
    with pytest.raises(UserError):
        sample.export_candidates(store, "s000000000000")
    with pytest.raises(UserError):
        sample.load_result(store, "../../etc")


def test_describe(world):
    _, catalog, knowledge = world
    described = catalog.describe(knowledge.fields)
    assert described["genomes"] == sum(len(s[5]) for s in SPECIES)
    assert described["unclear_columns"] == []
    assert {f["name"] for f in described["search_fields"]} >= {"host", "symptoms"}


def test_no_catalog_configured(tmp_path):
    from metago_mcp.config import Config
    with pytest.raises(UserError):
        Catalog(Config(home=tmp_path, allowed_dirs=(), catalog=None))


def test_too_general_words_do_not_pick_a_syndrome(world):
    out, _ = run(world, symptoms=["Fever", "sore throat"], host="human")
    assert out["matched_syndromes"] == ["Pharyngitis (bacteria)"]
    assert any("'Fever' is too general" in f for f in out["follow_ups"])


def test_genus_fallback_uses_papers_not_explained_by_named_species(world):
    store, catalog, knowledge = world
    # Streptococcus genus papers that are all about S. pyogenes must not lift other streptococci.
    knowledge.links["pharyngitis"].append(Link("pharyngitis", "genus", "1301", "Streptococcus", 4100, 90000, 50000))
    _, result = run(world, symptoms=["sore throat"], host="human")
    assert tiers(result)["Streptococcus mitis"] == 2      # only as S. pneumoniae's look-alike
    evidence = {c["species"]: c["evidence"] for c in result["candidates"]}
    assert evidence["Streptococcus mitis"] == "look_alike"
