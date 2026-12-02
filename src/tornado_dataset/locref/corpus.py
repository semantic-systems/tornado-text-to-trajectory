"""The disaster-news corpus as articles (step 1), near-duplicate removal, and the
test-set and role-development samples (guide §4, phase 8).

Corpus parts read here: LexisNexis (stage 23 articles, stage 32 labels) and
the Media Cloud bodies retrieved by stage 33 that pass every hard quality
check. The Wikipedia-cited news of the ``wikipedia-text-sources`` branch joins
once that branch is merged (:func:`load_wikipedia` says so until then); its 10%
validation set is reserved for the georeferencing stage and is excluded from
every sample drawn here (``exclude`` files).

Near-duplicates (wire copies) are found with MinHash over 5-word shingles and
LSH banding, then confirmed on the estimated Jaccard similarity; each group
keeps one representative (earliest date, then smallest id), so a story is
never sampled twice in different outlets' copies.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .datasets import article as make_article, IngestStats

_WORD = re.compile(r"\w+", re.UNICODE)
P31 = (1 << 31) - 1


# ── loading ────────────────────────────────────────────────────────────────
def load_lexisnexis(project_config) -> list[dict[str, Any]]:
    import pandas as pd
    from tornado_dataset.text.lexisnexis import textref_uid

    arts = project_config.OUTPUT_DIR / "lexisnexis_articles.jsonl"
    labels = project_config.PROCESSED_DIR / "lexisnexis_article_labels.csv"
    project_config.require_data(arts, labels)
    lab = pd.read_csv(labels, keep_default_na=False, low_memory=False).set_index("textref_uid")
    stats = IngestStats("lexisnexis")
    out = []
    with arts.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            uid = textref_uid(row)
            meta = lab.loc[uid] if uid in lab.index else None
            if isinstance(meta, pd.DataFrame):
                meta = meta.iloc[0]
            body = row.get("body") or ""
            if not body.strip():
                continue
            out.append(make_article(
                "lexisnexis", uid, body, [], stats, title=row.get("headline"),
                date=row.get("pub_date"), date_field="pub_date", source=row.get("source") or "",
                corpus="lexisnexis",
                primary=None if meta is None else meta["primary"],
                other_hazard=None if meta is None else str(meta["other_hazard"]),
                is_representative=None if meta is None else str(meta["is_representative"])))
    return out


def load_mediacloud(project_config) -> list[dict[str, Any]]:
    import pandas as pd
    store = project_config.RAW_DIR / "fulltext" / "retrievals.jsonl"
    quality = project_config.INTERIM_DIR / "fulltext_quality.csv"
    labels = project_config.PROCESSED_DIR / "mediacloud_filtered.csv.gz"
    project_config.require_data(store, quality, labels)
    q = pd.read_csv(quality, keep_default_na=False, low_memory=False)
    ok = set(q.loc[q.quality_ok.astype(str).str.lower() == "true", "url"])
    lab = (pd.read_csv(labels, keep_default_na=False, low_memory=False)
           .drop_duplicates("url").set_index("url"))
    stats = IngestStats("mediacloud")
    out, seen = [], set()
    with store.open(encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            url = rec.get("url")
            if rec.get("status") != "ok" or url not in ok or url in seen:
                continue
            seen.add(url)
            meta = lab.loc[url] if url in lab.index else None
            doc_id = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
            out.append(make_article(
                "mediacloud", doc_id, rec.get("text") or "", [], stats,
                title=(meta["title"] if meta is not None else rec.get("title")) or "",
                date=meta["publish_date"] if meta is not None else None,
                date_field="publish_date" if meta is not None else None,
                source=meta["media_name"] if meta is not None else "", url=url,
                corpus="mediacloud", primary=None if meta is None else meta["primary"],
                other_hazard=None if meta is None else str(meta["other_hazard"])))
    return out


def load_wikipedia(project_config) -> list[dict[str, Any]]:
    raise NotImplementedError(
        "Wikipedia-cited news lives on the 'wikipedia-text-sources' branch (stages 26–29, 44); "
        "add its loader here once that branch is merged into this one.")


# ── near-duplicates ────────────────────────────────────────────────────────
def shingles(text: str, k: int = 5) -> set[int]:
    w = [t.lower() for t in _WORD.findall(text)]
    if len(w) < k:
        return {zlib.crc32(" ".join(w).encode())} if w else set()
    return {zlib.crc32(" ".join(w[i:i + k]).encode()) for i in range(len(w) - k + 1)}


def minhash(sets: list[set[int]], n_perm: int, seed: int):
    import numpy as np
    rng = np.random.default_rng(seed)
    a = rng.integers(1, P31, size=n_perm, dtype=np.int64)
    b = rng.integers(0, P31, size=n_perm, dtype=np.int64)
    sig = np.full((len(sets), n_perm), P31, dtype=np.int64)
    for i, s in enumerate(sets):
        if not s:
            continue
        x = np.fromiter(s, dtype=np.int64) % P31
        sig[i] = ((np.outer(x, a) + b) % P31).min(axis=0)
    return sig


def near_duplicate_groups(texts: list[str], threshold: float, n_perm: int, seed: int,
                          bands: int = 32) -> list[int]:
    """Group index per text; texts with estimated Jaccard ≥ threshold share a group."""
    import numpy as np
    sig = minhash([shingles(t) for t in texts], n_perm, seed)
    rows = n_perm // bands
    parent = list(range(len(texts)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for band in range(bands):
        buckets: dict[bytes, list[int]] = defaultdict(list)
        for i in range(len(texts)):
            buckets[sig[i, band * rows:(band + 1) * rows].tobytes()].append(i)
        for members in buckets.values():
            if len(members) < 2:
                continue
            head = members[0]
            for j in members[1:]:
                if find(head) != find(j) and float(np.mean(sig[head] == sig[j])) >= threshold:
                    parent[find(j)] = find(head)
    return [find(i) for i in range(len(texts))]


def representatives(articles: list[dict[str, Any]], threshold: float, n_perm: int,
                    seed: int) -> tuple[list[dict[str, Any]], dict[str, str]]:
    groups = near_duplicate_groups([a["text"] for a in articles], threshold, n_perm, seed)
    by: dict[int, list[int]] = defaultdict(list)
    for i, g in enumerate(groups):
        by[g].append(i)
    keep, member_of = [], {}
    for idx in by.values():
        rep = min(idx, key=lambda i: (articles[i].get("date") or "9999", articles[i]["doc_id"]))
        keep.append(articles[rep])
        for i in idx:
            member_of[articles[i]["doc_id"]] = articles[rep]["doc_id"]
    keep.sort(key=lambda a: a["doc_id"])
    return keep, member_of


# ── samples ────────────────────────────────────────────────────────────────
def stratified_sample(pool: list[dict[str, Any]], n: int, strata: list[str], seed: int,
                      max_per_outlet: int | None = None) -> list[dict[str, Any]]:
    """Proportional allocation (largest remainder) across strata; random within each."""
    rng = random.Random(seed)

    def key(a: dict[str, Any]) -> tuple:
        return tuple(str(a.get(s) if s in a else a["meta"].get(s)) for s in strata)

    cells: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for a in sorted(pool, key=lambda a: a["doc_id"]):
        cells[key(a)].append(a)
    total = len(pool)
    quotas = {k: n * len(v) / total for k, v in cells.items()}
    alloc = {k: int(q) for k, q in quotas.items()}
    for k in sorted(quotas, key=lambda k: (quotas[k] - alloc[k], str(k)), reverse=True)[: n - sum(alloc.values())]:
        alloc[k] += 1
    out = []
    for k in sorted(cells, key=str):
        members = cells[k][:]
        rng.shuffle(members)
        per_outlet: dict[str, int] = defaultdict(int)
        taken = 0
        for a in members:
            if taken >= alloc[k]:
                break
            src = a.get("source") or ""
            if max_per_outlet and per_outlet[src] >= max_per_outlet:
                continue
            per_outlet[src] += 1
            out.append(a)
            taken += 1
    return out


def read_exclusions(paths: Iterable[Path]) -> set[str]:
    out: set[str] = set()
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                out.add(line.strip())
    return out
