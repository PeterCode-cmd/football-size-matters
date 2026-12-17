"""Download raw sources into data/raw and record a reproducibility manifest."""

from __future__ import annotations

import hashlib
import json
import logging
import urllib.request
from datetime import datetime, timezone

from .config import DATA_RAW, SOURCES

log = logging.getLogger(__name__)
MANIFEST = DATA_RAW / "MANIFEST.json"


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
            with urllib.request.urlopen(src.url, timeout=120) as resp, open(tmp, "wb") as out:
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
