import re
import tempfile
from pathlib import Path
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from apps.metadata_filter.domain.generic import locked_duckdb


GTDB_BASE = "https://data.gtdb.ecogenomic.org/releases/latest/"
PATHOGEN_BASE = "https://ftp.ncbi.nlm.nih.gov/pathogen/Results/"


def download(url: str, destination: Path):
    with requests.get(url, stream=True, timeout=120, headers={"User-Agent": "MetaGo-Select/1.0 metadata synchronization"}) as response:
        response.raise_for_status()
        with destination.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                output.write(chunk)


class Command(BaseCommand):
    help = "Synchronize versioned GTDB taxonomy and selected NCBI Pathogen Detection metadata snapshots."

    def add_arguments(self, parser):
        parser.add_argument("--skip-gtdb", action="store_true")
        parser.add_argument("--pathogen-group", action="append", default=[])

    def handle(self, *args, **options):
        destination = Path(settings.REMOTE_ENRICHMENT_DATABASE_PATH)
        destination.parent.mkdir(parents=True, exist_ok=True)
        retrieved = timezone.now().isoformat()
        with tempfile.TemporaryDirectory(prefix="metago-remote-") as temporary:
            temporary = Path(temporary)
            with locked_duckdb(destination) as connection:
                if not options["skip_gtdb"]:
                    notes_response = requests.get(urljoin(GTDB_BASE, "RELEASE_NOTES.txt"), timeout=45)
                    notes_response.raise_for_status()
                    notes = notes_response.text
                    release_match = re.search(r"Release\s+([\d.]+)", notes)
                    release = release_match.group(1) if release_match else "unknown"
                    imports = []
                    for filename in ("bac120_taxonomy.tsv.gz", "ar53_taxonomy.tsv.gz"):
                        archive = temporary / filename
                        download(urljoin(GTDB_BASE, filename), archive)
                        escaped = str(archive).replace("'", "''")
                        imports.append((escaped, urljoin(GTDB_BASE, filename)))
                    connection.execute("DROP TABLE IF EXISTS gtdb_taxonomy_next")
                    connection.execute("CREATE TABLE gtdb_taxonomy_next (assembly_accession VARCHAR, gtdb_release VARCHAR, gtdb_domain VARCHAR, gtdb_phylum VARCHAR, gtdb_class VARCHAR, gtdb_order VARCHAR, gtdb_family VARCHAR, gtdb_genus VARCHAR, gtdb_species VARCHAR, gtdb_source_url VARCHAR, gtdb_retrieved_at VARCHAR)")
                    for escaped, source_url in imports:
                        connection.execute(f"""INSERT INTO gtdb_taxonomy_next SELECT
                            regexp_replace(accession, '^(RS_|GB_)', ''), ?,
                            split_part(taxonomy, ';', 1), split_part(taxonomy, ';', 2),
                            split_part(taxonomy, ';', 3), split_part(taxonomy, ';', 4),
                            split_part(taxonomy, ';', 5), split_part(taxonomy, ';', 6),
                            split_part(taxonomy, ';', 7), ?, ?
                            FROM read_csv('{escaped}', delim='\\t', header=false,
                            columns={{'accession': 'VARCHAR', 'taxonomy': 'VARCHAR'}}, compression='gzip')
                        """, [release, source_url, retrieved])
                    connection.execute("CREATE OR REPLACE TABLE gtdb_taxonomy AS SELECT * FROM gtdb_taxonomy_next")
                    connection.execute("DROP TABLE gtdb_taxonomy_next")
                    connection.execute("CREATE INDEX IF NOT EXISTS gtdb_assembly_idx ON gtdb_taxonomy (assembly_accession)")
                    count = connection.execute("SELECT count(*) FROM gtdb_taxonomy").fetchone()[0]
                    self.stdout.write(self.style.SUCCESS(f"GTDB {release}: {count:,} assembly taxonomy records"))
                for group in options["pathogen_group"]:
                    metadata_index = urljoin(PATHOGEN_BASE, f"{group}/latest_snps/Metadata/")
                    index_response = requests.get(metadata_index, timeout=45)
                    index_response.raise_for_status()
                    index = index_response.text
                    match = re.search(r'href="([^"]+\.metadata\.tsv)"', index)
                    if not match:
                        raise CommandError(f"No current metadata TSV found for Pathogen Detection group {group}")
                    url = urljoin(metadata_index, match.group(1))
                    snapshot = match.group(1).removesuffix(".metadata.tsv")
                    source = temporary / f"{group}.tsv"
                    download(url, source)
                    escaped = str(source).replace("'", "''")
                    connection.execute(f"CREATE OR REPLACE TEMP TABLE pd_import AS SELECT * FROM read_csv('{escaped}', delim='\\t', header=true, all_varchar=true, nullstr='NULL', ignore_errors=true)")
                    connection.execute("""CREATE TABLE IF NOT EXISTS pathogen_detection (
                        assembly_accession VARCHAR, pd_snapshot VARCHAR, pd_scientific_name VARCHAR,
                        pd_biosample_accession VARCHAR, pd_bioproject_accession VARCHAR, pd_sra_runs VARCHAR,
                        pd_outbreak VARCHAR, pd_amr_genotypes VARCHAR, pd_ast_phenotypes VARCHAR,
                        pd_stress_genotypes VARCHAR, pd_virulence_genotypes VARCHAR, pd_amrfinder_version VARCHAR,
                        pd_refgene_db_version VARCHAR, pd_source_url VARCHAR, pd_retrieved_at VARCHAR,
                        pd_organism_group VARCHAR)
                    """)
                    connection.execute("DELETE FROM pathogen_detection WHERE pd_organism_group = ?", [group])
                    connection.execute("""INSERT INTO pathogen_detection SELECT
                        asm_acc, ?, scientific_name, biosample_acc, bioproject_acc, "Run", outbreak,
                        AMR_genotypes, AST_phenotypes, stress_genotypes, virulence_genotypes,
                        amrfinder_version, refgene_db_version, ?, ?, ? FROM pd_import WHERE asm_acc IS NOT NULL
                    """, [snapshot, url, retrieved, group])
                    for name, column in (("pd_assembly_idx", "assembly_accession"), ("pd_biosample_idx", "pd_biosample_accession"), ("pd_bioproject_idx", "pd_bioproject_accession"), ("pd_sra_idx", "pd_sra_runs")):
                        connection.execute(f"CREATE INDEX IF NOT EXISTS {name} ON pathogen_detection ({column})")
                    count = connection.execute("SELECT count(*) FROM pathogen_detection WHERE pd_organism_group = ?", [group]).fetchone()[0]
                    self.stdout.write(self.style.SUCCESS(f"Pathogen Detection {snapshot}: {count:,} {group} records"))
