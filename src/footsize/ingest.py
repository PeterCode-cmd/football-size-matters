"""Download raw sources into data/raw and record a reproducibility manifest."""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_RAW, SOURCES, TRANSFERMARKT, TRANSFERMARKT_FILES, TRANSFERMARKT_OPTIONAL, TRANSFERMARKT_URL

log = logging.getLogger(__name__)
MANIFEST = DATA_RAW / "MANIFEST.json"
# Some hosts (e.g. Cloudflare R2) reject Python's default User-Agent with HTTP 403.
USER_AGENT = "Mozilla/5.0 (compatible; footsize/1.0; +https://github.com/PeterCode-cmd/football-size-matters)"


def _open(url: str, timeout: int):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_all(force: bool = False) -> dict:
    """Fetch every source (skipping cached files unless ``force``) and write MANIFEST.json."""
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    for src in SOURCES:
        target = DATA_RAW / src.filename
        if target.exists() and not force:
            log.info("cached   %s", src.filename)
        else:
            log.info("download %s", src.url)
            tmp = target.with_suffix(target.suffix + ".part")
            with _open(src.url, 120) as resp, open(tmp, "wb") as out:
                out.write(resp.read())
            tmp.replace(target)
            manifest.setdefault(src.name, {})["retrieved_at"] = (
                datetime.now(timezone.utc).isoformat(timespec="seconds")
            )
        entry = manifest.setdefault(src.name, {})
        entry.update(
            url=src.url,
            file=src.filename,
            licence=src.licence,
            bytes=target.stat().st_size,
            sha256=_sha256(target),
        )
        entry.setdefault(
            "retrieved_at", datetime.now(timezone.utc).isoformat(timespec="seconds")
        )
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def download_transfermarkt(force: bool = False, url: str = TRANSFERMARKT_URL) -> None:
    """Fetch the Transfermarkt bundle and keep only the tables the talent layer needs.

    The archive is large (~hundreds of MB); it is streamed to disk, the needed
    CSVs are extracted (wherever they sit inside the zip), and the zip is deleted.
    You can also drop the CSVs into data/raw/transfermarkt/ by hand.
    """
    TRANSFERMARKT.mkdir(parents=True, exist_ok=True)
    if not force and all((TRANSFERMARKT / f).exists() for f in TRANSFERMARKT_FILES):
        log.info("cached   transfermarkt (%d tables)", len(TRANSFERMARKT_FILES))
        return
    archive = TRANSFERMARKT / "bundle.zip.part"
    log.info("download %s", url)
    with _open(url, 600) as resp, open(archive, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    with zipfile.ZipFile(archive) as zf:
        by_name = {Path(n).name: n for n in zf.namelist()}
        for f in TRANSFERMARKT_FILES + TRANSFERMARKT_OPTIONAL:
            member = by_name.get(f) or by_name.get(f + ".gz")
            if member is None:
                if f in TRANSFERMARKT_OPTIONAL:
                    log.warning("optional %s not in archive", f)
                    continue
                raise FileNotFoundError(f"{f} not found in Transfermarkt archive")
            with zf.open(member) as src, open(TRANSFERMARKT / f, "wb") as dst:
                data = src.read()
                dst.write(gzip.decompress(data) if member.endswith(".gz") else data)
    archive.unlink()
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest["transfermarkt"] = dict(
        url=url, licence="CC0 (dataset); data (c) Transfermarkt",
        files={f: _sha256(TRANSFERMARKT / f) for f in TRANSFERMARKT_FILES},
        retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
