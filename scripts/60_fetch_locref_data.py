#!/usr/bin/env python
"""Stage 60 — fetch the public location-reference datasets, pinned and checksummed.

Downloads every dataset that has a stable public URL (pinned GitHub commits,
the Zenodo record of GANDR) into ``<data>/raw/locref/`` and verifies each file
against the SHA-256 recorded in ``locref/datasets.py``. A file that is already
present and verified is not downloaded again; a checksum mismatch stops the
run, because a silently changed dataset would change every score.

Datasets that need a manual step are listed with where to put them:
FGLOCTweet (CC BY-NC-ND, download from the University of Jaén repository).

    python scripts/60_fetch_locref_data.py            # fetch and verify
    python scripts/60_fetch_locref_data.py --check    # verify only, no network
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tornado_dataset.locref import datasets as ds, settings          # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None)
    p.add_argument("--check", action="store_true", help="verify files only")
    a = p.parse_args()
    s = settings.load(a.config)
    raw = s.dir("raw")
    import requests

    manifest, failed = {}, False
    for name, src in ds.SOURCES.items():
        path = raw / src["file"]
        if src["url"] is None:
            if not path.exists():
                state = "MANUAL"
            elif not src.get("sha256"):
                state = "present (unverified)"
            elif sha256(path) == src["sha256"]:
                state = "verified"
            else:
                state = "CHECKSUM MISMATCH"
                failed = True
            print(f"{name:12s} {state}: {src['licence']}\n{'':13s}→ {path}")
            manifest[name] = {"file": str(path), "state": state}
            continue
        if path.exists() and sha256(path) == src["sha256"]:
            print(f"{name:12s} ok")
            manifest[name] = {"file": str(path), "state": "verified", "sha256": src["sha256"]}
            continue
        if a.check:
            print(f"{name:12s} {'MISMATCH' if path.exists() else 'missing'}")
            failed = True
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(src["url"], timeout=120, headers={"User-Agent": "locref-fetch/0.1"})
        r.raise_for_status()
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(r.content)
        got = sha256(tmp)
        if got != src["sha256"]:
            tmp.unlink()
            print(f"{name:12s} CHECKSUM MISMATCH: expected {src['sha256']}, got {got} from {src['url']}")
            failed = True
            continue
        tmp.replace(path)
        print(f"{name:12s} downloaded and verified")
        manifest[name] = {"file": str(path), "state": "verified", "sha256": got, "url": src["url"],
                          "licence": src["licence"]}
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "manifest.json").write_text(json.dumps(
        {"written": datetime.now(timezone.utc).isoformat(), "datasets": manifest}, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
