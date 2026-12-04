import pytest

from metago_mcp.engine import run_query
from metago_mcp.store import UserError


def test_select_works(loaded):
    result = run_query(loaded, "SELECT level, count(*) n FROM genomes GROUP BY 1 ORDER BY n DESC, level")
    assert result["rows"][0] == ["Complete Genome", 4]
    assert run_query(loaded, "-- a note\nWITH x AS (SELECT 1 a) SELECT * FROM x;")["rows"] == [[1]]


@pytest.mark.parametrize("sql", [
    "DROP VIEW genomes", "INSERT INTO ds0.main.data SELECT * FROM ds0.main.data", "UPDATE ds0.main.data SET level='x'",
    "DELETE FROM ds0.main.data", "SELECT 1; DROP VIEW genomes", "CREATE TABLE t AS SELECT 1", "COPY (SELECT 1) TO '/tmp/metago_x.csv'",
    "ATTACH '/tmp/metago_x.db'", "SET enable_external_access=true", "RESET lock_configuration", "INSTALL httpfs", "LOAD httpfs",
    "PRAGMA database_list", "CALL pragma_database_list()", "EXPLAIN ANALYZE SELECT 1", "EXPORT DATABASE '/tmp/metago_x'",
    "SELECT * FROM read_text('/etc/hosts')", "SELECT * FROM '/etc/hosts.csv'", "SELECT * FROM read_csv('/etc/hosts')",
    "SELECT * FROM glob('/Users/*')", "SELECT * FROM read_csv('https://example.com/a.csv')", "SELECT * FROM store",
    "SELECT * FROM connection", "SELECT * FROM query('DROP VIEW genomes')", "", "not sql",
])
def test_everything_else_is_refused(loaded, sql):
    with pytest.raises(UserError):
        run_query(loaded, sql)
    assert run_query(loaded, "SELECT count(*) FROM genomes")["rows"] == [[9]]


def test_slow_queries_stop(loaded):
    with pytest.raises(UserError, match="longer than"):
        run_query(loaded, "SELECT count(*) FROM range(100000000000) a, range(1000) b")


def test_results_are_limited(loaded):
    result = run_query(loaded, "SELECT repeat('x', 100000) t FROM range(1000)", max_rows=10_000)
    assert len(result["rows"]) <= 200 and result["more_rows_not_shown"]
    assert len(result["rows"][0][0]) < 400


def test_errors_do_not_show_server_paths(loaded):
    with pytest.raises(UserError) as error:
        run_query(loaded, "SELECT * FROM read_text('/etc/hosts')")
    assert "/etc" not in str(error.value)
