# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Where someone lives, told rather than written as an address.

Much of Africa has no house numbers, so people give directions: "the green
house behind the mosque, second floor". A parser of streets finds none of it.
Three signs are enough to take the whole stretch as ``PII-4-ADDRESS``:

* a field label: ``Address:``, ``Deliver to:``, ``Anwani:``;
* words for living somewhere ("I live", "naishi", "ngihlala") followed by a
  landmark or a door, so "lives in Kisumu" stays a city;
* a GhanaPost digital address (``GA-183-8164``) under the Ghanaian pack.

Coordinates to four decimals or finer (about ten metres) are
``PII-4-GPS_COORDINATES``. A line that names a company is left alone.
"""

from __future__ import annotations

import re

from arche.workflow._primitive import Detection

_LABEL = re.compile(
    r"(?im)(?:^|(?<=[.;|?!]))[ \t]*(?:(?:home|postal|residential|physical|delivery|current|old"
    r"|new|previous|mailing|permanent)\s+)?"
    r"(?:address|addr|deliver\s+to|drop\s+at|anwani|adres|ikheli|adireshi|adiresi)[ \t]*(?::"
    r"|\bna\b|\bni\b"
    r"|\bis\b)[ \t]*([^\n]{6,160})"
)
_LIVES = re.compile(
    r"(?i)\b(?:i\s+(?:live|stay)|(?:he|she)\s+(?:lives|stays)|lives|residing|resides|dey\s+stay|naishi|anaishi|nakaa|anakaa"
    r"|m?peleke?[ae]?(?:\s+(?:nyumbani|mpaka))?|apelekewe|come\s+to|enter|njoo|ngihlala|uhlala"
    r"|ek\s+woon|woon)\b[ ,]*(?:at|in"
    r"|for|by|e-?)?[ \t]*((?:[^\n.;!?]|(?<=\b[Nn]o)\.){6,140})"
)
_LANDMARK = re.compile(
    r"(?i)\b(?:behind|beside|opposite|opp|near|next\s+to|junction|gate|floor|house\s+(?:no|number|\d)|plot|landmark"
    r"|karibu\s+na|baada\s+ya|mlango|after\s+the|house\s+wey|mkabala|nyuma\s+ya|nyumba\s+(?:ya|namba)|lango|ghorofa|langs|teenoor|eduze|section\s+\w|house\s+\w?\d)\b"
)
_NOT_PART = re.compile(
    r"(?i)[,;]?\s*\b(?:call|tel|phone|simu|cell|mobile|and\s+(?:my|his|her)|but|because|buzzer|please)\b"
)
_COORDS = re.compile(r"(?<![\d.])-?\d{1,2}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}(?![\d.])")
_GHANAPOST = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]-\d{3,4}-\d{4}(?![\w-])")
_SITE = re.compile(
    r"(?i)\b(?:depot|warehouse|site|borehole|clinic|school|hospital|branch|office|station|mast|substation|facility)\b"
)


def _det(kind: str, category: str, text: str, s: int, e: int) -> Detection:
    return Detection(
        id=f"det:{kind}:{s}:{e}",
        category=category,
        text=text[s:e],
        start=s,
        end=e,
        confidence=0.75,
        detector=f"rule:{kind}",
        identity_class="inferred",
        metadata={"anchor": True, "kind": kind},
    )


def detect_described(text: str, jurisdiction: str | None = None) -> list[Detection]:
    """Homes given by label, by direction, by code or by coordinates."""
    from arche.detect.owner import _COMPANY, _line

    out: list[Detection] = []

    def add(kind: str, category: str, s: int, e: int) -> None:
        cut = _NOT_PART.search(text, s, e)
        e = cut.start() if cut and cut.start() > s + 5 else e
        e = s + len(text[s:e].rstrip(" ,.;"))
        if not any(d.start < e and s < d.end for d in out):
            out.append(_det(kind, category, text, s, e))

    for m in _LABEL.finditer(text):
        if (
            not _COMPANY.search(_line(text, *m.span(1)))
            and "@" not in m.group(1)
            and re.search(r"\d|,", m.group(1))
        ):
            add("address_label", "PII-4-ADDRESS", *m.span(1))
    for m in _LIVES.finditer(text):
        if _LANDMARK.search(m.group(1)):
            add("address_described", "PII-4-ADDRESS", *m.span(1))
    for m in _COORDS.finditer(text):
        line = _line(text, *m.span())
        if not _SITE.search(line) or re.search(
            r"(?i)\b(?:my|his|her|home|house|nyumba\w*)\b", line
        ):
            add("coordinates", "PII-4-GPS_COORDINATES", *m.span())
    if (jurisdiction or "").upper() == "GH":
        for m in _GHANAPOST.finditer(text):
            if not _COMPANY.search(_line(text, *m.span())) and not m.group(0).startswith("GHA"):
                add("ghanapost", "PII-4-ADDRESS", *m.span())
    return out


__all__ = ["detect_described"]
