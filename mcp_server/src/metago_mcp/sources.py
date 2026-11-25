"""Get a dataset file from a local path or a link, without letting a link reach private networks."""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import re
import shutil
import socket
import ssl
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from .config import Config
from .store import UserError

SUFFIXES = (".csv", ".tsv", ".parquet", ".pq", ".csv.gz", ".tsv.gz")
DOWNLOAD_SECONDS = 1800


def suffix_of(name: str) -> str | None:
    return next((s for s in sorted(SUFFIXES, key=len, reverse=True) if name.casefold().endswith(s)), None)


def local_file(raw: str, config: Config) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise UserError("Give the full path to the file, or a https:// link.")
    path = path.resolve()  # follows symlinks, so a link cannot point outside the allowed folders
    root = next((r for r in config.allowed_dirs if path.is_relative_to(r)), None)
    if root is None:
        raise UserError("That file is outside the folders this server may read.")
    if any(part.startswith(".") for part in path.relative_to(root).parts):
        raise UserError("Files in hidden folders cannot be added.")
    if not suffix_of(path.name):
        raise UserError(f"Supported files: {', '.join(SUFFIXES)}.")
    if not path.is_file():
        raise UserError(f"No file found at {path}.")
    if path.stat().st_size > config.max_bytes:
        raise UserError("That file is larger than this server's size limit.")
    return path


def copy_hashed(source: Path, target: Path, config: Config) -> str:
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as reader, target.open("wb") as writer:
        while chunk := reader.read(1 << 20):
            size += len(chunk)
            if size > config.max_bytes:
                raise UserError("That file is larger than this server's size limit.")
            digest.update(chunk)
            writer.write(chunk)
    return digest.hexdigest()


def direct_link(url: str) -> str:
    """Turn a Google Drive share link into its download link."""
    parts = urlsplit(url)
    if parts.hostname in {"drive.google.com", "docs.google.com"}:
        match = re.search(r"/file/d/([\w-]+)", parts.path)
        file_id = match.group(1) if match else parse_qs(parts.query).get("id", [None])[0]
        if file_id and "/folders/" not in parts.path:
            return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
        raise UserError("That Google Drive link is not a single file. Share a link to one file.")
    return url


def public_address(host: str, port: int) -> str:
    try:
        found = {item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise UserError(f"Could not find the site {host}.") from exc
    if not found or not all(is_public(address) for address in found):
        raise UserError("Links to private or local network addresses are not allowed.")
    return sorted(found, key=lambda a: ":" in a)[0]


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return ip.is_global and not ip.is_multicast


class PinnedHTTPS(http.client.HTTPSConnection):
    """Connects to the address that was checked, so DNS cannot change between check and use."""

    def __init__(self, host: str, address: str, port: int):
        super().__init__(host, port, timeout=60, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)


def check_url(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise UserError("Only https:// links are allowed.")
    if not parts.hostname or parts.username or parts.password:
        raise UserError("That link is not valid.")
    if parts.port not in (None, 443):
        raise UserError("Only the standard https port is allowed.")
    return parts.hostname, 443


def download(url: str, target: Path, config: Config) -> tuple[str, str]:
    """Save a link to target. Returns (file name, sha256)."""
    current, started = direct_link(url), time.monotonic()
    for _ in range(6):
        host, port = check_url(current)
        connection = PinnedHTTPS(host, public_address(host, port), port)
        try:
            parts = urlsplit(current)
            path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            connection.request("GET", path, headers={"User-Agent": "metago-mcp/0.1", "Accept": "*/*"})
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                current = urljoin(current, response.getheader("Location") or "")
                continue
            if response.status != 200:
                raise UserError(f"The site answered with status {response.status}. Is the file shared publicly?")
            if "text/html" in (response.getheader("Content-Type") or ""):
                raise UserError("That link opens a web page, not a data file. It may need to be shared publicly.")
            if int(response.getheader("Content-Length") or 0) > config.max_bytes:
                raise UserError("That file is larger than this server's size limit.")
            digest, size = hashlib.sha256(), 0
            with target.open("wb") as writer:
                while chunk := response.read(1 << 20):
                    size += len(chunk)
                    if size > config.max_bytes:
                        raise UserError("That file is larger than this server's size limit.")
                    if time.monotonic() - started > DOWNLOAD_SECONDS:
                        raise UserError("The download took too long.")
                    digest.update(chunk)
                    writer.write(chunk)
            return file_name(response.getheader("Content-Disposition"), current), digest.hexdigest()
        except (OSError, http.client.HTTPException) as exc:
            raise UserError(f"The download failed: {type(exc).__name__}.") from exc
        finally:
            connection.close()
    raise UserError("That link redirects too many times.")


def file_name(disposition: str | None, url: str) -> str:
    match = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", disposition or "", re.I)
    name = unquote(match.group(1)) if match else unquote(Path(urlsplit(url).path).name)
    return Path(name.strip()).name[:200] or "download"


def detect_suffix(path: Path, name: str) -> str:
    """Trust the file's first bytes over its name."""
    with path.open("rb") as reader:
        head = reader.read(512)
    if head[:4] == b"PAR1":
        return ".parquet"
    named = suffix_of(name)
    if head[:2] == b"\x1f\x8b":
        return named if named in {".csv.gz", ".tsv.gz"} else ".csv.gz"
    if head[:2] == b"PK":
        raise UserError("Zip files are not supported. Unzip it and add the CSV or Parquet file inside.")
    if head.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise UserError("That is a web page, not a data file.")
    return named if named in {".csv", ".tsv"} else ".csv"


def move(source: Path, target: Path) -> None:
    shutil.move(str(source), str(target))
