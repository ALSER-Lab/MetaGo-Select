import http.server
import shutil
import ssl
import subprocess
import threading

import pytest

from metago_mcp import datasets, sources
from metago_mcp.store import UserError


def test_profile_finds_messy_values_and_unclear_columns(loaded):
    result = datasets.profile_dataset(loaded, "genomes")
    source = result["columns"]["source type"]
    assert source["missing"] == 3  # two blanks and "Not Provided"
    assert source["counted_as_missing"] == [["Not Provided", 1]]
    assert source["same_value_written_differently"] == [["Human", "human"]]
    assert [c["column"] for c in result["ask_user_about"]] == ["xq"]
    join = next(j for j in result["possible_joins"] if j["column"] == "assembly")
    assert join["also_in_other"] == 1


def test_same_file_is_not_added_twice_and_keeps_meanings(loaded, files):
    datasets.define_column(loaded, ["genomes"], "xq", "lab quality, higher is better", "user")
    again = datasets.add_dataset(loaded, str(files / "genomes.csv"), "other name")
    assert again["already_added"] and again["dataset"] == "genomes"
    assert datasets.profile_dataset(loaded, "genomes")["ask_user_about"] == []


def test_guess_cannot_replace_the_users_answer(loaded):
    datasets.define_column(loaded, ["genomes"], "xq", "quality", "claude_guess")
    assert datasets.profile_dataset(loaded, "genomes")["ask_user_about"]  # a guess does not settle it
    datasets.define_column(loaded, ["genomes"], "xq", "freezer number", "user")
    with pytest.raises(UserError):
        datasets.define_column(loaded, ["genomes"], "xq", "quality", "claude_guess")


def test_users_meaning_is_suggested_for_the_same_column_elsewhere(loaded, files):
    datasets.define_column(loaded, ["genomes"], "xq", "lab quality", "user")
    (files / "third.csv").write_text("assembly,xq\nA,1\nB,2\nC,3\n")
    result = datasets.add_dataset(loaded, str(files / "third.csv"))
    assert result["ask_user_about"][0]["user_said_in_genomes"] == "lab quality"


def test_private_columns_are_not_stored(store, files):
    datasets.add_dataset(store, str(files / "genomes.csv"), exclude_columns=["source type"])
    assert "source type" not in datasets.profile_dataset(store, "genomes")["columns"]


def test_mixed_type_columns_still_load(store, files):
    (files / "mixed.csv").write_text("id,value\n" + "".join(f"{i},{i}\n" for i in range(30000)) + "x,abc\n")
    assert datasets.add_dataset(store, str(files / "mixed.csv"))["rows"] == 30001


def test_files_outside_allowed_places_are_refused(store, files, tmp_path):
    outside = tmp_path / "secret.csv"
    outside.write_text("a,b\n1,2\n")
    (files / "link.csv").symlink_to(outside)
    (files / ".hidden").mkdir()
    (files / ".hidden" / "x.csv").write_text("a\n1\n")
    (files / "key.pem").write_text("secret")
    for bad in (outside, files / "link.csv", files / ".hidden" / "x.csv", files / "key.pem", "relative.csv",
                f"{files}/../secret.csv"):
        with pytest.raises(UserError):
            datasets.add_dataset(store, str(bad))


def test_failed_import_leaves_nothing_behind(store, files):
    (files / "empty.csv").write_text("a,b\n")
    (files / "page.csv").write_text("<!DOCTYPE html><html></html>")
    for bad in ("empty.csv", "page.csv"):
        with pytest.raises(UserError):
            datasets.add_dataset(store, str(files / bad))
    assert list(store.config.datasets_dir.iterdir()) == [] and store.read()["datasets"] == {}
    assert not list(store.config.home.glob("import-*"))


@pytest.mark.parametrize("url", [
    "http://example.com/a.csv", "file:///etc/hosts", "ftp://example.com/a.csv", "https://127.0.0.1/a.csv", "https://localhost/a.csv",
    "https://10.0.0.5/a.csv", "https://192.168.1.1/a.csv", "https://169.254.169.254/latest/meta-data", "https://[::1]/a.csv",
    "https://[::ffff:127.0.0.1]/a.csv", "https://100.64.0.1/a.csv", "https://0.0.0.0/a.csv", "https://user:pw@example.com/a.csv",
    "https://example.com:8443/a.csv", "https://2130706433/a.csv", "HTTP://example.com/a.csv",
])
def test_unsafe_links_are_refused(store, url):
    with pytest.raises(UserError):
        datasets.add_dataset(store, url)


def test_drive_links():
    assert "id=abc_-1&" in sources.direct_link("https://drive.google.com/file/d/abc_-1/view?usp=sharing")
    assert "id=xyz&" in sources.direct_link("https://drive.google.com/open?id=xyz")
    with pytest.raises(UserError):
        sources.direct_link("https://drive.google.com/drive/folders/abc")


@pytest.fixture
def https_site(tmp_path, monkeypatch):
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    key, cert = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days", "1",
                    "-subj", "/CN=data.example.org", "-addext", "subjectAltName=DNS:data.example.org"], check=True, capture_output=True)

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/go":
                self.send_response(302)
                self.send_header("Location", "https://127.0.0.1/secret.csv")
                self.end_headers()
                return
            page = self.path == "/page"
            body = b"<html></html>" if page else (b"x" * 5000 if self.path == "/big.csv" else b"assembly,level\nA,Contig\nB,Contig\n")
            self.send_response(200)
            self.send_header("Content-Type", "text/html" if page else "text/csv")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Site)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real = sources.public_address
    port = server.server_address[1]

    class Local(sources.PinnedHTTPS):
        def __init__(self, host, address, _port):
            super().__init__(host, address, port)
            self._context = ssl.create_default_context(cafile=str(cert))

    monkeypatch.setattr(sources, "PinnedHTTPS", Local)
    monkeypatch.setattr(sources, "public_address", lambda h, p: "127.0.0.1" if h == "data.example.org" else real(h, p))
    yield "https://data.example.org"
    server.shutdown()


def test_link_is_downloaded(store, https_site):
    result = datasets.add_dataset(store, https_site + "/set.csv")
    assert result["dataset"] == "set" and result["rows"] == 2


def test_redirects_to_private_addresses_pages_and_big_files_are_refused(store, https_site):
    object.__setattr__(store.config, "max_bytes", 1000)
    for path in ("/go", "/page", "/big.csv"):
        with pytest.raises(UserError):
            datasets.add_dataset(store, https_site + path)


def test_overview_describes_columns_once_and_counts_every_species(loaded):
    result = datasets.overview(loaded)
    level = result["columns"]["level"]
    assert dict(level["common_values"])["Contig"] == 5  # 4 + 1 across both datasets
    assert result["columns"]["xq"]["only_in"] == ["genomes"] and result["columns"]["xq"]["unclear_because"]
    assert [d["ask_user_about"] != [] for d in result["datasets"]] == [True, False]
    groups = {r[0]: r[1:] for r in result["groups"]["rows"]}
    assert groups["Escherichia coli"] == [3, 1] and groups["Clostridium difficile"] == [1, 0]
    assert result["groups"]["genomes_without_a_name"] == 1
    assert set(datasets.overview(loaded, ["more"])["columns"]) == {"assembly", "organism", "level", "official", "score", "taxid"}
    for bad in ((["nope"], ""), (None, "nope")):
        with pytest.raises(UserError):
            datasets.overview(loaded, *bad)


def test_overview_with_no_data(store):
    assert datasets.overview(store)["datasets"] == []
