"""Adapters from each NER library to the member contract (:mod:`.protocol`).

Each adapter is a factory returning ``tag_documents(docs) -> list[list[span]]``
plus the library versions and device it ran with. Libraries are imported inside
the factory, so an environment only needs the library of the member it runs.

Long-text handling follows each tool's design. Stanza and Flair are document
models for formal text and receive the whole article (Flair through its own
sentence splitter, keeping offsets). GazPNE2 was built for tweets and receives
sentence-like chunks of at most 400 characters (:func:`protocol.chunks`); this
is recorded in the sidecar so the comparison with the survey can state it.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import os
import sys
import unicodedata
from typing import Any, Callable, Dict, List

from .protocol import Span, chunks

Tagger = Callable[[List[Dict[str, Any]]], List[List[Span]]]   # typing aliases: Python 3.7 images


def _device() -> str:
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _version(module: str) -> str:
    try:
        return getattr(importlib.import_module(module), "__version__", "unknown")
    except Exception:
        return "absent"


def stanza_member(model: str = "en") -> tuple[Tagger, dict[str, str], str]:
    import stanza
    device = _device()
    nlp = stanza.Pipeline(model, processors="tokenize,ner", use_gpu=device == "cuda",
                          download_method=None, verbose=False)

    def tag(docs: list[dict[str, Any]]) -> list[list[Span]]:
        out = []
        for d in docs:
            doc = nlp(d["text"])
            out.append([{"start": e.start_char, "end": e.end_char, "text": e.text, "label": e.type}
                        for e in doc.ents])
        return out

    return tag, {"stanza": _version("stanza"), "torch": _version("torch")}, device


def flair_member(model: str) -> tuple[Tagger, dict[str, str], str]:
    import flair
    from flair.models import SequenceTagger
    from flair.splitter import SegtokSentenceSplitter
    device = _device()
    flair.device = device
    tagger = SequenceTagger.load(model)
    splitter = SegtokSentenceSplitter()

    def tag(docs: list[dict[str, Any]]) -> list[list[Span]]:
        out = []
        for d in docs:
            sentences = splitter.split(d["text"])
            if sentences:
                tagger.predict(sentences, mini_batch_size=32)
            spans = []
            for s in sentences:
                for e in s.get_spans("ner"):
                    a = s.start_position + e.start_position
                    spans.append({"start": a, "end": a + len(e.text), "text": e.text,
                                  "label": e.get_label("ner").value,
                                  "score": e.get_label("ner").score})
            out.append(spans)
        return out

    return tag, {"flair": _version("flair"), "torch": _version("torch")}, device


# extract_location's thresholds (GazPNE2 main.py) that a run may set through --model.
GAZPNE2_OPTIONS = ("thres", "special_con_t", "abb_ent_thres", "context_thres", "special_ent_t",
                   "merge_thres", "fc_ratio", "abb_context_thres", "num_context_thres",
                   "single_person_c_t")


def gazpne2_options(spec: str) -> Dict[str, float]:
    """``"name=value,name=value"`` -> keyword arguments for extract_location ("" -> {})."""
    out: Dict[str, float] = {}
    for item in filter(None, (x.strip() for x in spec.split(","))):
        name, _, value = item.partition("=")
        if name not in GAZPNE2_OPTIONS or not value:
            raise ValueError(f"GazPNE2 option {item!r}: expected one of {GAZPNE2_OPTIONS} as name=value")
        out[name] = float(value)
    return out


def gazpne2_index_map(text: str) -> List[int]:
    """For each character of the text GazPNE2 computes its offsets on, its index in ``text``.

    ``extract_sim`` (GazPNE2 core.py) first replaces U+2019 by an apostrophe, then keeps only
    the ASCII part of each character's NFKD form (``strip_non_ascii``), before it tokenises
    and aligns. Its offsets count characters of that ASCII text: every dropped character
    (curly quotes, dashes, ellipses) moves later offsets left, every expanded one (ligatures)
    moves them right. NFKD only decomposes, and the combining marks it could reorder are not
    ASCII, so the string can be transformed one character at a time.
    """
    back: List[int] = []
    for i, ch in enumerate(text):
        if ord(ch) == 8217:
            ch = "'"
        ascii_part = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode("ascii")
        back.extend([i] * len(ascii_part))
    return back


def gazpne2_member(model: str = "") -> tuple[Tagger, dict[str, str], str]:
    """GazPNE2 (Hu et al.), run from its repository checkout (``GAZPNE2_HOME``).

    Its ``extract_location`` returns inclusive end offsets and sometimes the
    lowercased string; both are corrected and checked by the protocol. ``model``
    carries threshold overrides for extract_location (:func:`gazpne2_options`).
    """
    options = gazpne2_options(model)
    home = os.environ.get("GAZPNE2_HOME", "/opt/GazPNE2")
    sys.path.insert(0, home)
    cwd = os.getcwd()
    os.chdir(home)                           # the code loads its model files relative to itself
    from main import GazPNE2                 # type: ignore[import-not-found]
    model_obj = GazPNE2()
    os.chdir(cwd)

    def tag(docs: list[dict[str, Any]]) -> list[list[Span]]:
        out = []
        for d in docs:
            # GazPNE2 strips each input text (place_tagger.py: tweet = tweet.strip()) and counts
            # its offsets from the stripped text, so pieces are sent stripped and their start
            # moved past the leading whitespace.
            pieces = [(a + len(p) - len(p.lstrip()), p.strip()) for a, p in chunks(d["text"])]
            pieces = [(a, p) for a, p in pieces if p]
            spans: list[Span] = []
            if pieces:
                os.chdir(home)
                # GazPNE2 catches every exception per text, prints it with "exception occurs"
                # and returns no places for that text (place_tagger.py); capture its output so
                # such failures are counted instead of passing as "no location found".
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    found = model_obj.extract_location([p for _, p in pieces], **options)
                os.chdir(cwd)
                lines = buf.getvalue().splitlines()
                for k, line in enumerate(lines):
                    if line.strip() == "exception occurs":
                        tag.errors.append({"doc_id": d["doc_id"],
                                           "error": lines[k - 1].strip() if k else ""})
                sys.stderr.write("".join(l + "\n" for l in lines if l.strip()))
                for i, (offset, piece) in enumerate(pieces):
                    back = gazpne2_index_map(piece)
                    for loc in found.get(i, []):
                        a, b = loc["offset"]               # inclusive, in GazPNE2's ASCII text
                        if not (0 <= a <= b < len(back)):
                            continue                       # left to the protocol's checks
                        spans.append({"start": offset + back[a], "end": offset + back[b] + 1,
                                      "text": loc["LOC"], "label": "LOC"})
            out.append(spans)
        return out

    tag.errors = []                                # type: ignore[attr-defined]
    return tag, {"gazpne2": os.environ.get("GAZPNE2_COMMIT", "unknown"),
                 "torch": _version("torch")}, _device()


FACTORIES: dict[str, Callable[..., tuple[Tagger, dict[str, str], str]]] = {
    "stanza": stanza_member,
    "flair": flair_member,
    "gazpne2": gazpne2_member,
}
