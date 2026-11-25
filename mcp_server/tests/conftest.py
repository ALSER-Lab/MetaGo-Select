import pytest

from metago_mcp import datasets
from metago_mcp.config import Config
from metago_mcp.store import Store

GENOMES = """assembly,organism,level,official,score,source type,xq,taxid
GCA_000000001.1,Escherichia coli K-12,Contig,false,90,human,3,562
GCA_000000002.1,Escherichia coli O157,Complete Genome,false,50,Human,1,562
GCA_000000003.1,Escherichia coli B,Complete Genome,true,40,food,2,562
GCA_000000004.1,Salmonella enterica,Complete Genome,true,80,Not Provided,3,28901
GCA_000000005.1,Klebsiella pneumoniae,Scaffold,false,70,,2,573
GCA_000000006.1,[Clostridium] difficile,Complete Genome,false,,human,1,1496
GCA_000000007.1,,Contig,false,99,,1,
,Listeria monocytogenes,Contig,false,10,food,1,1639
GCA_000000008.1,Listeria monocytogenes,Contig,false,10,food,4,1639
"""
MORE = """assembly,organism,level,official,score,taxid
GCA_000000001.1,Escherichia coli K-12,Contig,false,90,562
GCA_000000009.1,Pseudomonas aeruginosa,Chromosome,false,60,287
"""


@pytest.fixture
def config(tmp_path):
    files = tmp_path / "files"
    files.mkdir()
    (files / "genomes.csv").write_text(GENOMES)
    (files / "more.csv").write_text(MORE)
    return Config(home=tmp_path / "home", allowed_dirs=(files.resolve(),), query_seconds=3)


@pytest.fixture
def store(config):
    return Store(config)


@pytest.fixture
def files(config):
    return config.allowed_dirs[0]


@pytest.fixture
def loaded(store, files):
    datasets.add_dataset(store, str(files / "genomes.csv"))
    datasets.add_dataset(store, str(files / "more.csv"))
    return store


@pytest.fixture
def recipe():
    return {
        "purpose": "test sample", "datasets": ["genomes", "more"], "id_column": "assembly", "group_column": "organism",
        "group_as": "species_name", "taxid_column": "taxid",
        "tiers": [{"groups": ["Escherichia coli"], "reason": "likely", "basis": "claude_knowledge", "per_group": 2}],
        "within_group": [{"column": "level", "order": ["Complete Genome", "Chromosome", "Scaffold", "Contig"]},
                         {"column": "official", "direction": "high_first"}, {"column": "score", "direction": "high_first"}],
    }
