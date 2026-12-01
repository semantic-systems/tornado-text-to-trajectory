"""Step 1 — text normalisation that keeps character offsets exact.

The pipeline works on Unicode NFC text, but gold spans and the output record
must point into the text as published. NFC can change the length of a string
(a base letter plus a combining accent becomes one code point), so normalising
silently would shift every later offset. :func:`normalise` therefore returns the
normalised text together with an :class:`OffsetMap` in both directions.

The map is built segment by segment: a segment is a starter (canonical
combining class 0) plus the non-starters that follow it, which is the unit NFC
composes within. The concatenation of the normalised segments is checked
against NFC of the whole string; where composition crosses a segment boundary
(Hangul jamo, a few scripts the English corpus does not contain) the map falls
back to one segment for the whole affected run, which stays correct and only
loses resolution inside that run.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class OffsetMap:
    """Monotone maps between original and normalised character positions.

    ``o2n_floor[i]`` is the normalised position of the segment boundary at or
    before original position ``i``; ``o2n_ceil[i]`` the one at or after it. A
    span start is mapped with the floor and a span end with the ceiling, so a
    span never loses a character it covered.
    """

    o2n_floor: tuple[int, ...]
    o2n_ceil: tuple[int, ...]
    n2o_floor: tuple[int, ...]
    n2o_ceil: tuple[int, ...]
    identity: bool

    def to_norm(self, start: int, end: int) -> tuple[int, int]:
        if self.identity:
            return start, end
        return self.o2n_floor[start], self.o2n_ceil[end]

    def to_orig(self, start: int, end: int) -> tuple[int, int]:
        if self.identity:
            return start, end
        return self.n2o_floor[start], self.n2o_ceil[end]


def _segments(text: str) -> list[tuple[int, int]]:
    bounds = [0]
    for i in range(1, len(text)):
        if unicodedata.combining(text[i]) == 0:
            bounds.append(i)
    bounds.append(len(text))
    return [(bounds[k], bounds[k + 1]) for k in range(len(bounds) - 1) if bounds[k] < bounds[k + 1]]


def normalise(text: str, form: str = "NFC") -> tuple[str, OffsetMap]:
    whole = unicodedata.normalize(form, text)
    if whole == text:
        n = len(text)
        ident = tuple(range(n + 1))
        return text, OffsetMap(ident, ident, ident, ident, True)

    segs = _segments(text)
    pieces = [unicodedata.normalize(form, text[a:b]) for a, b in segs]
    if "".join(pieces) != whole:
        # Composition across a segment boundary: merge neighbouring segments
        # until each merged run normalises to its share of the whole.
        nf = lambda a, b: unicodedata.normalize(form, text[a:b])  # noqa: E731
        merged: list[tuple[int, int]] = []
        cur = segs[0]
        for nxt in segs[1:]:
            if nf(*cur) + nf(*nxt) == nf(cur[0], nxt[1]):
                merged.append(cur)
                cur = nxt
            else:
                cur = (cur[0], nxt[1])
        merged.append(cur)
        segs = merged
        pieces = [unicodedata.normalize(form, text[a:b]) for a, b in segs]
        if "".join(pieces) != whole:                       # last resort: one segment
            segs, pieces = [(0, len(text))], [whole]

    o_len, n_len = len(text), len(whole)
    o2n_floor = [0] * (o_len + 1)
    o2n_ceil = [0] * (o_len + 1)
    n2o_floor = [0] * (n_len + 1)
    n2o_ceil = [0] * (n_len + 1)
    npos = 0
    for (a, b), piece in zip(segs, pieces):
        c, d = npos, npos + len(piece)
        for i in range(a, b):
            o2n_floor[i] = c
            o2n_ceil[i] = c if i == a else d
        for k in range(c, d):
            n2o_floor[k] = a
            n2o_ceil[k] = a if k == c else b
        npos = d
    o2n_floor[o_len] = o2n_ceil[o_len] = n_len
    n2o_floor[n_len] = n2o_ceil[n_len] = o_len
    return whole, OffsetMap(tuple(o2n_floor), tuple(o2n_ceil), tuple(n2o_floor),
                            tuple(n2o_ceil), False)
