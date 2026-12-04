import csv
import os
import subprocess

import duckdb
import pytest
from pydantic import ValidationError

from metago_mcp import datasets
from metago_mcp.export import export_tiers
from metago_mcp.ranking import Changes, Recipe, adjust, explain, load, rank
from metago_mcp.store import UserError


def order(store, result):
    path = store.config.rankings_dir / result["ranking_id"] / "ranking.parquet"
    return duckdb.sql(f"SELECT id, tier, group_name FROM '{path}' ORDER BY position").fetchall()


def run(store, recipe, **changes):
    return rank(store, Recipe.model_validate({**recipe, **changes}))


def test_nothing_is_dropped_and_best_genome_comes_first(loaded, recipe):
    result = run(loaded, recipe)
    rows = order(loaded, result)
    # 11 rows: one has no accession and one repeats an accession. Every real genome is still ranked.
    assert {r[0] for r in rows} == {f"GCA_00000000{i}.1" for i in range(1, 10)}
    assert [r[0] for r in rows[:3]] == ["GCA_000000003.1", "GCA_000000002.1", "GCA_000000001.1"]  # official, complete, contig
    assert any("2 rows were not ranked" in w for w in result["warnings"])
    assert any("no group name" in w for w in result["warnings"])
    assert [t["tier"] for t in result["tiers"]] == [1, 2]


def test_one_per_group_before_seconds(loaded, recipe):
    rows = order(loaded, run(loaded, recipe, tiers=[{"groups": ["Salmonella enterica", "Escherichia coli"], "reason": "both", "basis": "user"}]))
    assert [r[2].split()[0] for r in rows[:3]] == ["Salmonella", "Escherichia", "Escherichia"]


def test_same_recipe_gives_same_list(loaded, recipe):
    first = order(loaded, run(loaded, recipe))
    result = run(loaded, recipe)
    path = loaded.config.rankings_dir / result["ranking_id"]
    (path / "ranking.parquet").unlink()
    again = run(loaded, recipe)
    assert again["ranking_id"] == result["ranking_id"] and order(loaded, again) == first
    assert run(loaded, recipe, rest_per_group=2)["ranking_id"] != result["ranking_id"]


def test_confusable_groups_share_a_tier(loaded, recipe):
    tiers = recipe["tiers"] + [{"groups": ["Salmonella enterica", "Klebsiella pneumoniae"], "reason": "less likely", "basis": "user"}]
    result = run(loaded, recipe, tiers=tiers, keep_together=[["Salmonella enterica", "Klebsiella pneumoniae"], ["Escherichia coli", "Salmonella enterica"]])
    place = {r[2]: r[1] for r in order(loaded, result) if r[2]}
    assert place["Escherichia coli"] == place["Salmonella enterica"] == place["Klebsiella pneumoniae"] == 1
    assert any("Tier 2 is empty" in w for w in result["warnings"])


def test_names_are_matched_loosely_but_misspellings_are_reported(loaded, recipe):
    result = run(loaded, recipe, tiers=[{"groups": ["clostridium  DIFFICILE", "Klebsiela pneumoniae"], "reason": "x y z", "basis": "user"}])
    assert order(loaded, result)[0][0] == "GCA_000000006.1"
    assert any("Klebsiela pneumoniae" in w and "Close names: Klebsiella pneumoniae" in w for w in result["warnings"])


def test_unclear_column_must_be_explained_by_the_user(loaded, recipe):
    rules = {"datasets": ["genomes"], "within_group": [{"column": "xq", "direction": "high_first"}]}
    with pytest.raises(UserError, match="Ask the user"):
        run(loaded, recipe, **rules)
    datasets.define_column(loaded, ["genomes"], "xq", "a guess at quality", "claude_guess")
    with pytest.raises(UserError, match="Ask the user"):
        run(loaded, recipe, **rules)
    datasets.define_column(loaded, ["genomes"], "xq", "quality, higher is better", "user")
    assert run(loaded, recipe, **rules)["genomes_ranked"] == 8


def test_unused_unclear_column_does_not_block(loaded, recipe):
    assert run(loaded, recipe)["genomes_ranked"] == 9


@pytest.mark.parametrize("rule, message", [
    ({"column": "nope", "direction": "high_first"}, "no column"),
    ({"column": "level", "direction": "high_first"}, "mostly text"),
    ({"column": "level"}, "exactly one"),
    ({"column": "level", "order": ["a"], "contains": ["b"]}, "exactly one"),
])
def test_bad_criteria_are_explained(loaded, recipe, rule, message):
    with pytest.raises(UserError, match=message):
        run(loaded, recipe, within_group=[rule])


def test_text_in_a_recipe_cannot_become_sql(loaded, recipe):
    nasty = "x'); DROP VIEW genomes; --"
    result = run(loaded, recipe, tiers=[{"groups": [nasty], "reason": nasty, "basis": "user"}],
                 within_group=[{"column": "level", "order": [nasty]}, {"column": "organism", "contains": [nasty, "%", "_"]}])
    assert result["genomes_ranked"] == 9
    with pytest.raises(ValidationError):
        Recipe.model_validate({**recipe, "sql": "DROP"})


def test_unknown_values_rank_last_not_removed(loaded, recipe):
    rows = order(loaded, run(loaded, recipe, datasets=["genomes"], tiers=[{"groups": ["Escherichia coli"], "reason": "why not", "basis": "user"}],
                             within_group=[{"column": "source type", "order": ["human"]}]))
    assert [r[0] for r in rows if r[2] == "Escherichia coli"] == ["GCA_000000001.1", "GCA_000000002.1", "GCA_000000003.1"]


def test_weighted_mode_and_dataset_preference(loaded, recipe):
    result = run(loaded, recipe, mode="weighted", within_group=[{"column": "score", "direction": "high_first", "weight": 10},
                                                               {"column": "__dataset", "order": ["more", "genomes"], "weight": 1}])
    assert order(loaded, result)[0][0] == "GCA_000000001.1"
    assert result["top"][0]["dataset"] == "more"  # the repeated genome now comes from the preferred dataset


def test_explain(loaded, recipe):
    result = run(loaded, recipe)
    why = explain(loaded, result["ranking_id"], "gca_000000003.1")
    assert why["tier"] == 1 and why["reason_comes_from"] == "claude_knowledge" and why["rank_within_group"] == "1 of 3"
    assert explain(loaded, result["ranking_id"], "GCA_000000005.1")["reason_comes_from"] == "rule: everything else"
    with pytest.raises(UserError):
        explain(loaded, "../x", "a")


def test_export_and_kraken_script(loaded, recipe, tmp_path):
    result = run(loaded, recipe)
    out = export_tiers(loaded, result["ranking_id"])
    folder = loaded.config.exports_dir / result["ranking_id"]
    assert (folder / "tier1_accessions.txt").read_text().split() == ["GCA_000000003.1", "GCA_000000002.1"]
    assert "GCA_000000009.1\t287" in (folder / "tier2_taxids.tsv").read_text()
    with (folder / "ranking.csv").open() as stream:
        assert next(csv.DictReader(stream))["id"] == "GCA_000000003.1"
    assert out["warnings"] and "no TaxID" in out["warnings"][0]

    # Stand-ins for the real tools record how the script calls them and leave one read unidentified.
    tools = tmp_path / "tools"
    tools.mkdir()
    stubs = {
        "datasets": 'while [ $# -gt 0 ]; do case $1 in --inputfile) i=$2;; --filename) f=$2;; esac; shift; done\n'
                    'd=$(mktemp -d); while read -r a; do mkdir -p "$d/ncbi_dataset/data/$a"; printf ">s1 note\\nACGT\\n" > "$d/ncbi_dataset/data/$a/x.fna"; done < "$i"\n'
                    '(cd "$d" && zip -qr "$f" .)',
        "kraken2-build": 'echo "build $*" >> "$LOG"; case "$*" in *download-taxonomy*) mkdir -p "${@: -1}/taxonomy";; *add-to-library*) cat "$2" >> "$LOG";; esac',
        "kraken2": 'echo "kraken2 $*" >> "$LOG"; for a in "$@"; do case $a in *unidentified*) '
                   'case $a in *#*) echo r > "${a/\\#/_1}"; echo r > "${a/\\#/_2}";; *) echo r > "$a";; esac;; esac; done',
    }
    for name, body in stubs.items():
        (tools / name).write_text("#!/usr/bin/env bash\nset -e\n" + body + "\n")
        (tools / name).chmod(0o755)
    for index, reads in enumerate((["r.fastq"], ["r1.fastq", "r2.fastq"])):
        for read in reads:
            (tmp_path / read).write_text("@r\nACGT\n+\nIIII\n")
        log = tmp_path / f"log{index}"
        work = tmp_path / f"work {index}"
        subprocess.run([str(folder / "run_kraken_rounds.sh"), *reads], cwd=tmp_path, check=True, capture_output=True,
                       env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "LOG": str(log), "WORKDIR": str(work)})
        text = log.read_text()
        searches = [line for line in text.splitlines() if line.startswith("kraken2 ")]
        assert len(searches) == 2 and "r" in searches[0]
        assert "tier1.unidentified" in searches[1].split("--unclassified-out")[1]  # round 2 reads only the leftovers
        assert ">s1|kraken:taxid|562" in text
        assert ("--paired" in searches[0]) == (index == 1)


def test_saved_recipe_and_written_out_defaults_give_the_same_id(loaded, recipe):
    first = run(loaded, recipe)["ranking_id"]
    assert rank(loaded, load(loaded, first)[1])["ranking_id"] == first  # rerun from the saved file
    spelled_out = [{**rule, "weight": 1} for rule in recipe["within_group"]]
    assert run(loaded, recipe, within_group=spelled_out, rest_per_group=1, mode="priority")["ranking_id"] == first
    assert run(loaded, recipe, within_group=[{**rule, "weight": 1.0} for rule in recipe["within_group"]])["ranking_id"] == first
    assert run(loaded, recipe, within_group=[{**rule, "weight": 2} for rule in recipe["within_group"]])["ranking_id"] != first
    assert len(list(loaded.config.rankings_dir.iterdir())) == 2


def test_adjust_matches_rewriting_the_recipe_and_keeps_the_original(loaded, recipe):
    first = run(loaded, recipe)
    before = order(loaded, first)
    moved = adjust(loaded, first["ranking_id"], Changes.model_validate({
        "moves": [{"groups": ["klebsiella pneumoniae"], "to_tier": 1, "place": "start", "reason": "hospital patient", "basis": "user"}],
        "per_group": {1: 1}, "rest_per_group": 2}))
    rewritten = run(loaded, recipe, rest_per_group=2, tiers=[{**recipe["tiers"][0], "groups": ["Klebsiella pneumoniae", "Escherichia coli"], "per_group": 1}])
    assert order(loaded, moved) == order(loaded, rewritten) and moved["changed_from"] == first["ranking_id"]
    assert order(loaded, first) == before
    why = explain(loaded, moved["ranking_id"], "GCA_000000005.1")
    assert why["tier_reason"] == "hospital patient" and why["reason_comes_from"] == "user"
    assert explain(loaded, moved["ranking_id"], "GCA_000000003.1")["reason_comes_from"] == "claude_knowledge"


def test_adjust_to_everything_else_and_bad_changes(loaded, recipe):
    tiers = [{**recipe["tiers"][0], "groups": ["Escherichia coli", "Salmonella enterica"]}]
    first = run(loaded, recipe, tiers=tiers)["ranking_id"]
    move = {"groups": ["Salmonella enterica"], "to_tier": 2, "reason": "unlikely here", "basis": "user"}
    down = adjust(loaded, first, Changes.model_validate({"moves": [move]}))
    assert {g: t for _, t, g in order(loaded, down)}["Salmonella enterica"] == 2 and down["genomes_ranked"] == 9
    for bad in ({"moves": [{**move, "to_tier": 5}]}, {"moves": [{**move, "groups": tiers[0]["groups"]}]}, {"per_group": {2: 1}},
                {"per_group": {1: 0}}, {"within_group": []}):
        with pytest.raises(UserError):
            adjust(loaded, first, Changes.model_validate(bad))
    with pytest.raises(UserError):
        adjust(loaded, "nope", Changes())
