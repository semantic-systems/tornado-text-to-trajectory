"""The one contract every NER member follows (step 2b).

Input: an articles JSONL file, one ``{"doc_id": ..., "text": ...}`` per line
(other fields are ignored). Output: a spans JSONL file, one line per article::

    {"doc_id": "...", "member": "stanza", "spans": [
        {"start": 0, "end": 10, "text": "Alexandria", "label": "GPE"}, ...]}

plus a sidecar ``<output>.meta.json`` with the member's name, model, library
versions, device, wall time and words processed — the speed measurement the
guide asks for (D3, Q5).

Offsets are character offsets into ``text`` with an exclusive end, and every
span's ``text`` must equal ``text[start:end]``. A member whose library reports
something else (inclusive ends, lowercased strings, offsets into a tokenised
copy) is corrected in its adapter, and spans that cannot be placed exactly are
dropped and counted in the sidecar, never passed on approximately.

This package imports only the standard library, so it can be copied into each
member's container unchanged (``docker/locref/``).
"""

from __future__ import annotations

import json
import re
import unicodedata
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator

# typing.Dict, not dict[...]: this module also runs inside member images on Python 3.7.
Span = Dict[str, Any]


def read_articles(path: str | Path) -> Iterator[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rec = json.loads(line)
                yield {"doc_id": rec["doc_id"], "text": rec["text"]}


_POSSESSIVE = re.compile(r"['’]s\b", re.IGNORECASE)


def _letters_digits(s: str) -> str:
    """Letters and digits only, lower case, accents and possessive 's removed: the comparison
    key for a member that returns a normalised form of the span it located ("John School" for
    "John's School", "23 rd St" for "23rd St", "Harvey 2017" for "#Harvey2017", "Compiegne"
    for "Compiègne": GazPNE2 keeps only the ASCII part of each character's NFKD form)."""
    folded = unicodedata.normalize("NFKD", _POSSESSIVE.sub("", s).lower())
    return "".join(c for c in folded if c.isalnum() and not unicodedata.combining(c))


def checked(text: str, spans: Iterable[Span], stats: dict[str, int],
            examples: list[dict[str, Any]] | None = None,
            repaired: list[dict[str, Any]] | None = None) -> list[Span]:
    """Keep spans whose text is exact at their offsets. Offsets are authoritative: a span whose
    member text differs only in case, or only in spaces, punctuation and a possessive 's
    (same letters and digits), keeps the text at its offsets and is counted as repaired; any
    other mismatch is dropped. The first examples of each go to the sidecar."""
    out = []
    for s in spans:
        a, b = int(s["start"]), int(s["end"])
        if not (0 <= a < b <= len(text)):
            stats["dropped_out_of_range"] = stats.get("dropped_out_of_range", 0) + 1
            continue
        if text[a:b] != s.get("text", text[a:b]):
            if text[a:b].lower() == str(s.get("text", "")).lower():
                stats["case_repaired"] = stats.get("case_repaired", 0) + 1
            elif (text[a:b] == text[a:b].strip()
                  and _letters_digits(text[a:b]) == _letters_digits(str(s.get("text", "")))
                  and _letters_digits(text[a:b])):
                stats["normalised_repaired"] = stats.get("normalised_repaired", 0) + 1
                if repaired is not None and len(repaired) < 10:
                    repaired.append({"start": a, "end": b, "member_text": s.get("text"),
                                     "text_at_offsets": text[a:b]})
            else:
                stats["dropped_mismatch"] = stats.get("dropped_mismatch", 0) + 1
                if examples is not None and len(examples) < 10:
                    examples.append({"start": a, "end": b, "member_text": s.get("text"),
                                     "text_at_offsets": text[a:b]})
                continue
        out.append({"start": a, "end": b, "text": text[a:b], "label": s.get("label", "LOC"),
                    **({"score": float(s["score"])} if s.get("score") is not None else {})})
    out.sort(key=lambda x: (x["start"], x["end"]))
    return out


_SENT = re.compile(r"[^.!?\n]+(?:[.!?]+[\"'’”)\]]*|\n|$)")


def chunks(text: str, max_chars: int = 400) -> list[tuple[int, str]]:
    """Sentence-like chunks with their start offsets, for members built for short texts.

    Splits at sentence punctuation and line breaks, then hard-wraps any piece
    longer than ``max_chars`` at the last space before the limit. Offsets are
    preserved so spans map back exactly.
    """
    out: list[tuple[int, str]] = []
    for m in _SENT.finditer(text):
        a, piece = m.start(), m.group(0)
        while len(piece) > max_chars:
            cut = piece.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            out.append((a, piece[:cut]))
            a, piece = a + cut, piece[cut:]
        if piece.strip():
            out.append((a, piece))
    return out


def run(member: str, model: str, labels: list[str], input_path: str | Path,
        output_path: str | Path, tag_documents: Callable[[list[dict[str, Any]]], list[list[Span]]],
        versions: dict[str, str], device: str, batch: int = 32, max_errors: int = 0) -> dict[str, Any]:
    """Drive one member over a file and write spans plus the speed sidecar.

    A tagger may record texts it failed on in ``tag_documents.errors`` (GazPNE2 catches its own
    exceptions and would otherwise return "no places"). More than ``max_errors`` of them fail
    the run, and no output is written."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    stats: dict[str, int] = {}
    dropped: list[dict[str, Any]] = []
    repaired: list[dict[str, Any]] = []
    wanted = set(labels)
    n_docs = n_words = n_spans = 0
    t0 = time.perf_counter()
    tmp = output_path.with_suffix(output_path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as out:
        buffer: list[dict[str, Any]] = []

        def flush() -> None:
            nonlocal n_spans
            if not buffer:
                return
            results = tag_documents(buffer)
            if len(results) != len(buffer):
                raise RuntimeError(f"member returned {len(results)} results for {len(buffer)} documents")
            for doc, spans in zip(buffer, results):
                spans = [s for s in spans if s.get("label") in wanted]
                spans = checked(doc["text"], spans, stats, dropped, repaired)
                n_spans += len(spans)
                out.write(json.dumps({"doc_id": doc["doc_id"], "member": member, "spans": spans},
                                     ensure_ascii=False) + "\n")
            buffer.clear()

        for doc in read_articles(input_path):
            n_docs += 1
            n_words += len(doc["text"].split())
            buffer.append(doc)
            if len(buffer) >= batch:
                flush()
        flush()
    errors = list(getattr(tag_documents, "errors", []))
    if len(errors) > max_errors:
        tmp.unlink()
        raise RuntimeError(f"{member}: {len(errors)} texts failed inside the member (allowed "
                           f"{max_errors}); first: {errors[:3]}")
    tmp.replace(output_path)
    elapsed = time.perf_counter() - t0
    meta = {"member": member, "model": model, "labels": sorted(wanted), "versions": versions,
            "device": device, "documents": n_docs, "words": n_words, "spans": n_spans,
            "wall_seconds": round(elapsed, 3),
            "seconds_per_1000_words": round(1000 * elapsed / max(n_words, 1), 4),
            "span_checks": stats, "dropped_examples": dropped, "repaired_examples": repaired, "member_errors": len(errors), "member_error_examples": errors[:5],
            "halved_texts": list(getattr(tag_documents, "halved", [])),
            "input": str(input_path)}
    Path(str(output_path) + ".meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta
