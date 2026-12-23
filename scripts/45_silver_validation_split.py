#!/usr/bin/env python
"""Stage 45 — split the silver set into a validation slice and a held-out rest.

The silver links of stage 44 are the only labelled news we have before the hand
annotation. We do not want to spend all of them at once (agreed with Kai,
2026-11-29): a slice of about 10% is used for development and validation, and
the rest is held out, unread, for a later, pre-registered evaluation.

The unit is the **episode group**. Articles are first merged into copy groups
(stage 39's ``story_id``), and episodes are then joined whenever one article or
one copy group links to more than one of them. A group is either wholly in the
slice or wholly held out, so no held-out article shares an episode with the
slice (v3 methods §2.9).

Groups are few (about 140) and lumpy (one outbreak can hold 100 copy groups),
so a single random draw can miss whole kinds of article: the first draw held one
SPC-track article in 283. The slice is therefore drawn by **rerandomisation**
(Morgan & Rubin, 2012): many random draws, each filled in random order to the
target size (± 10%), and the one whose copy groups match the whole pool best on
link level, corpus, period, geometry, target and publication lag (sum of total
variation distances) is kept. The seed fixes the result; the report gives the
balance.

Pool (``silver_slice.in_pool``): news texts (Wikipedia-cited news and their
LexisNexis copies) with usable text, linked, whose tornado was identified
without a close call and corroborated, or a family or episode link, and with an
episode. Every other silver row (close calls, rejected links, passages,
texts without a body, the Media Cloud rows) gets the split of its episodes too,
so the held-out rest stays clean when they are used later; a row whose episodes
fall on both sides is ``straddle``.

**The split is frozen.** The list in git
(``outputs/annotation/wikipedia_silver_split.csv``, ids only) is the split; a
rerun *applies* it and never redraws. Texts it already holds keep their side
whatever their episodes now are; texts that are new since (stage 44 rerun) take
the side of their episodes — validation only when all of them are validation
episodes — and are appended. The list's ``in_pool`` column follows the pool
rule as it is now. Groups stay whole: when a changed pool joins an episode
group or copy group across the split, its held-out members join validation
(``silver_slice.keep_groups_whole``; never the other way, since a validation
text may have been read), and the move is logged in the ``.json`` beside the
list. Only ``--refreeze`` draws a new split, and it
overwrites the list: that spends the held-out rest, so do it only before
anything has been read on the slice. The draw's parameters are kept beside the
list (``wikipedia_silver_split.json``).

    python scripts/45_silver_validation_split.py              # apply the frozen split
    python scripts/45_silver_validation_split.py --refreeze   # draw anew (10%, fixed seed)
    python scripts/45_silver_validation_split.py --refreeze --share 0.1 --seed 20261129

Writes ``data/processed/wikipedia_silver_split.csv`` (one row per silver text),
``data/processed/wikipedia_silver_split_mediacloud.csv``, the frozen list (on
``--refreeze``, or with new texts appended) and
``outputs/wikipedia_silver_split_report.md``. Offline.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import _bootstrap  # noqa: F401

from tornado_dataset import config
from tornado_dataset.ids import file_checksum, write_manifest
from tornado_dataset.text import silver_slice as ss

SILVER = config.PROCESSED_DIR / "wikipedia_silver_links.csv"
SILVER_MC = config.PROCESSED_DIR / "wikipedia_silver_mediacloud.csv"
OUT = config.PROCESSED_DIR / "wikipedia_silver_split.csv"
OUT_MC = config.PROCESSED_DIR / "wikipedia_silver_split_mediacloud.csv"
FROZEN = ss.FROZEN_CSV
FROZEN_META = FROZEN.with_suffix(".json")
FROZEN_COLUMNS = ["text_uid", "copy_group", "episode_group", "episode_uids", "in_pool", "split"]
REPORT = config.OUTPUT_DIR / "wikipedia_silver_split_report.md"

PERIODS = [(2010, 2015, "2010–15"), (2016, 2020, "2016–20"), (2021, 2025, "2021–25")]
LAG_BANDS = [(-10**6, 1, "0–1 d"), (2, 7, "2–7 d"), (8, 30, "8–30 d"),
             (31, 365, "31–365 d"), (366, 10**6, "> 1 y")]


def band(value, bands, missing="unknown"):
    if pd.isna(value):
        return missing
    for low, high, label in bands:
        if low <= value <= high:
            return label
    return missing


class Groups:
    """Union–find over episode uids."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, items: list[str]) -> None:
        if items:
            root = self.find(items[0])
            for item in items[1:]:
                self.parent[self.find(item)] = root


def episodes_of(value) -> list[str]:
    return [e for e in str(value).split("|") if e and e != "nan"] if pd.notna(value) else []


def load_pool(silver: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """The pool, and how many pool texts were left out for having no episode
    (they cannot be grouped; as silver rows they are held out)."""
    pool = silver[ss.in_pool(silver)].copy()
    pool["copy_group"] = ss.copy_group(pool)
    has_episode = pool.episode_uids.map(lambda v: bool(episodes_of(v)))
    return pool[has_episode], int((~has_episode).sum())


def episode_start(tag: str) -> pd.Series:
    ep = pd.read_csv(config.PROCESSED_DIR / f"episodes_{tag}.csv",
                     usecols=["episode_uid", "convective_day"])
    return ep.set_index("episode_uid").convective_day.map(lambda d: pd.Timestamp(d).date())


BALANCE = ["link_level", "text_kind", "period", "geometry", "target", "lag"]


def imbalance(slice_: pd.DataFrame, whole: dict[str, pd.Series]) -> float:
    """Sum over the balance variables of the total variation distance to the pool."""
    total = 0.0
    for column, ref in whole.items():
        mine = slice_[column].value_counts(normalize=True)
        total += 0.5 * ref.sub(mine, fill_value=0).abs().sum()
    return total


def draw(pool: pd.DataFrame, share: float, seed: int, n_draws: int) -> tuple[set[str], float]:
    """Return the episode-group roots of the best-balanced draw and its imbalance."""
    cg = pool.drop_duplicates("copy_group")
    whole = {c: cg[c].value_counts(normalize=True) for c in BALANCE}
    by_group = {root: g for root, g in cg.groupby("group")}
    sizes = {root: len(g) for root, g in by_group.items()}
    roots = sorted(by_group)
    target = share * len(cg)
    rng = np.random.default_rng(seed)
    best, best_score = set(), float("inf")
    for _ in range(n_draws):
        chosen, taken = [], 0
        for i in rng.permutation(len(roots)):
            root = roots[i]
            if taken + sizes[root] > 1.1 * target:
                continue
            chosen.append(root)
            taken += sizes[root]
            if taken >= 0.9 * target:
                break
        if taken < 0.9 * target:
            continue
        score = imbalance(pd.concat([by_group[r] for r in chosen]), whole)
        if score < best_score:
            best, best_score = set(chosen), score
    if not best:
        raise SystemExit("no draw reached the target size; try a larger --share")
    return best, best_score


def balance_table(pool: pd.DataFrame, column: str, title: str) -> list[str]:
    cg = pool.drop_duplicates("copy_group")
    tab = pd.crosstab(cg[column], cg.split)
    lines = [f"**{title}** (copy groups)", "",
             "| value | validation | % | held out | % |", "|---|---:|---:|---:|---:|"]
    for value, row in tab.iterrows():
        v, h = row.get("validation", 0), row.get("heldout", 0)
        lines.append(f"| {value} | {v} | {100 * v / max(1, tab.get('validation', pd.Series([0])).sum()):.0f} "
                     f"| {h} | {100 * h / max(1, tab.get('heldout', pd.Series([0])).sum()):.0f} |")
    return lines + [""]


def read_frozen() -> pd.DataFrame:
    frozen = pd.read_csv(FROZEN, dtype=str, keep_default_na=False)
    missing = set(FROZEN_COLUMNS) - set(frozen.columns)
    if missing:
        raise SystemExit(f"{FROZEN.name} lacks {sorted(missing)}; it predates the freeze guard")
    return frozen


def main() -> None:
    default_tag = f"{config.WINDOW_START.isoformat()}_{config.WINDOW_END.isoformat()}"
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", default=default_tag)
    parser.add_argument("--refreeze", action="store_true",
                        help="draw a new split and overwrite the frozen list (spends the held-out rest)")
    parser.add_argument("--share", type=float, default=0.10)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--draws", type=int, default=5000, help="rerandomisation draws")
    args = parser.parse_args()
    refreeze = args.refreeze or not FROZEN.exists()

    silver = pd.read_csv(SILVER, low_memory=False)
    pool, no_episode = load_pool(silver)
    start = episode_start(args.tag)

    groups = Groups()
    for eps in pool.episode_uids.map(episodes_of):
        groups.join(eps)
    for _, g in pool.groupby("copy_group"):
        groups.join([e for v in g.episode_uids for e in episodes_of(v)])
    pool["group"] = pool.episode_uids.map(lambda v: groups.find(episodes_of(v)[0]))
    pool["year"] = pool.episode_uids.map(
        lambda v: min((start[e].year for e in episodes_of(v) if e in start.index), default=None))

    pool["period"] = pool.year.map(lambda y: band(y, PERIODS))
    published = pd.to_datetime(pool.published_at, errors="coerce")
    first = pool.episode_uids.map(
        lambda v: min((start[e] for e in episodes_of(v) if e in start.index), default=None))
    pool["lag"] = (published - pd.to_datetime(first)).dt.days.map(lambda d: band(d, LAG_BANDS, "no date"))

    silver["in_pool"] = silver.text_uid.isin(pool.text_uid)
    silver["episode_group"] = silver.episode_uids.map(
        lambda v: groups.find(episodes_of(v)[0]) if episodes_of(v) else "")
    silver["copy_group"] = ss.copy_group(silver)
    by_episodes = None

    if refreeze:
        chosen, _ = draw(pool, args.share, args.seed, args.draws)
        validation_episodes = {e for v in silver.episode_uids for e in episodes_of(v)
                               if groups.find(e) in chosen}
        silver["split"] = silver.episode_uids.map(lambda v: ss.split_of(episodes_of(v), validation_episodes))
        frozen = silver[FROZEN_COLUMNS].fillna("").astype(str)
        new_rows = frozen
        meta = {"drawn_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "seed": args.seed, "share": args.share, "draws": args.draws, "tag": args.tag}
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        frozen.to_csv(FROZEN, index=False)
        FROZEN_META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    else:
        frozen = read_frozen()
        meta = json.loads(FROZEN_META.read_text(encoding="utf-8")) if FROZEN_META.exists() else {}
        side = dict(zip(frozen.text_uid, frozen.split))
        validation_episodes = {e for v in frozen.episode_uids[frozen.split == "validation"]
                               for e in episodes_of(v)}
        by_episodes = silver.episode_uids.map(lambda v: ss.split_of(episodes_of(v), validation_episodes))
        silver["split"] = silver.text_uid.map(side).fillna(by_episodes)
        # Groups stay whole: held-out members of a group with validation members join it.
        placed = silver.split.copy()
        silver["split"] = ss.keep_groups_whole(silver.split, silver.episode_group, silver.copy_group)
        joined = silver.text_uid[silver.split.ne(placed)]
        new_rows = silver.loc[~silver.text_uid.isin(side), FROZEN_COLUMNS].fillna("").astype(str)
        # Listed texts keep their side but for joining validation; pool membership
        # follows the current rule.
        frozen.loc[frozen.text_uid.isin(set(joined)), "split"] = "validation"
        now = frozen.text_uid.map(dict(zip(silver.text_uid, silver.in_pool.astype(str))))
        pool_changed = now.notna() & now.ne(frozen.in_pool)
        frozen.loc[now.notna(), "in_pool"] = now[now.notna()]
        if len(new_rows) or pool_changed.any() or len(joined):
            pd.concat([frozen, new_rows]).to_csv(FROZEN, index=False)
        if len(joined):
            meta.setdefault("joined_validation", []).append({
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "reason": "held-out members of a group that also has validation members",
                "text_uids": sorted(joined)})
            FROZEN_META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        validation_episodes = {e for v in silver.episode_uids[silver.split == "validation"]
                               for e in episodes_of(v)}

    out = silver[["text_uid", "text_kind", "link_level", "target", "copy_group",
                  "episode_uids", "episode_group", "in_pool", "split"]]
    out.to_csv(OUT, index=False)

    mc = pd.read_csv(SILVER_MC, low_memory=False) if SILVER_MC.exists() else None
    if mc is not None:
        mc["split"] = mc.episode_uids.map(lambda v: ss.split_of(episodes_of(v), validation_episodes))
        mc[["mc_id", "mc_dup_group", "tornado_key", "episode_uids", "split"]].to_csv(OUT_MC, index=False)

    # ── report ──
    pool = pool.merge(out[["text_uid", "split"]], on="text_uid")
    cg = pool.drop_duplicates("copy_group")
    whole = {c: cg[c].value_counts(normalize=True) for c in BALANCE}
    score = imbalance(cg[cg.split == "validation"], whole)
    n_val, n_all = (cg.split == "validation").sum(), len(cg)
    ep_val = {e for v in pool[pool.split == "validation"].episode_uids for e in episodes_of(v)}
    n_groups_val = pool[pool.split == "validation"].group.nunique()
    how = ("Drawn in this run" if refreeze else
           f"Applied from the frozen list `{config.shown(FROZEN)}`, drawn "
           f"{meta.get('drawn_at', '(date not recorded)')}")
    share = f"{meta['share']:.0%}" if "share" in meta else "?"
    lines = [
        "# Silver set: validation slice and held-out rest (stage 45)", "",
        f"{how}: seed {meta.get('seed', '?')}, target share {share}, best of "
        f"{meta.get('draws', '?')} draws.", "",
        f"Imbalance {score:.3f} (sum of total "
        f"variation distances over {len(BALANCE)} variables). Pool: news with usable text, "
        f"linked, target single/picked (corroborated), family or episode: "
        f"{pool.text_uid.nunique()} texts in {n_all} copy "
        f"groups, {pool.group.nunique()} episode groups"
        + (f"; {no_episode} pool texts without an episode left out (held out)" if no_episode else "")
        + ".", "",
        f"- **Validation:** {n_val} copy groups ({100 * n_val / n_all:.1f}%), "
        f"{(pool.split == 'validation').sum()} texts, "
        f"{n_groups_val} episode groups, {len(ep_val)} episodes.",
        f"- **Held out:** {n_all - n_val} copy groups. Do not read, count or tune on these. "
        "Checking the silver labels by hand (stage 44's sheet, the viewer) is not reading "
        "in this sense.",
        "",
        "All silver rows (also close calls, rejected links, passages, texts without body) carry the split of "
        "their episodes: " + ", ".join(f"{k} {v}" for k, v in silver.split.value_counts().items()) + ".",
        "",
    ]
    if not refreeze:
        moved = silver.text_uid.isin(set(frozen.text_uid)) & (silver.split != by_episodes)
        logged = sum(len(m["text_uids"]) for m in meta.get("joined_validation", []))
        lines += [f"This run, against the list as it stood: {len(new_rows)} new silver texts placed by their episodes and "
                  f"appended to the list; {int(moved.sum())} frozen texts whose episodes now point "
                  f"elsewhere keep their frozen side; {int(pool_changed.sum())} listed texts moved "
                  f"into or out of the pool; {len(joined)} held-out texts joined validation to keep "
                  f"their group whole ({logged} so far, logged in `{config.shown(FROZEN_META)}`).", ""]
    if mc is not None:
        g = mc.drop_duplicates("mc_dup_group")
        lines += ["Media Cloud silver headlines (by `mc_dup_group`): "
                  + ", ".join(f"{k} {v}" for k, v in g.split.value_counts().items()) + ".", ""]
    for column, title in [("link_level", "Link level"), ("text_kind", "Corpus"), ("period", "Period"),
                          ("geometry", "Geometry"), ("target", "Target"), ("lag", "Publication lag")]:
        lines += balance_table(pool, column, title)
    sizes = cg.groupby(["group", "split"]).size().reset_index(name="n")
    big = sizes[sizes.split == "validation"].sort_values("n", ascending=False).head(5)
    lines += ["Largest episode groups in the slice (copy groups): "
              + ", ".join(str(n) for n in big.n) + ".", ""]
    REPORT.write_text("\n".join(lines), encoding="utf-8")

    write_manifest(config.PROCESSED_DIR / "manifest_wikipedia_silver_split.json",
                   "45_silver_validation_split",
                   counts={"pool_texts": int(pool.text_uid.nunique()), "pool_copy_groups": int(n_all),
                           "validation_copy_groups": int(n_val),
                           "validation_episode_groups": int(n_groups_val),
                           "new_since_freeze": 0 if refreeze else len(new_rows),
                           "joined_validation": 0 if refreeze else len(joined)},
                   outputs=[OUT] + ([OUT_MC] if mc is not None else []),
                   extra={"mode": "refreeze" if refreeze else "frozen", **meta,
                          "frozen_sha256": file_checksum(FROZEN),
                          "imbalance": round(score, 4)})
    print("\n".join(lines[:9]))


if __name__ == "__main__":
    main()
