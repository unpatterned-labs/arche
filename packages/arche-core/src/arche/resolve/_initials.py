# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""The initials route: a name that is wholly an acronym, paired with names whose initials spell it.

No name comparator can see that ``NPHCDA`` is the ``National Primary Health Care
Development Agency``: they share no word and few letters, so word blocking never
proposes the pair. :func:`arche.resolve.expand_acronyms` covers the acronyms a
checked table lists; this covers the rest, by rule.

Initials collide, so this route proposes and never decides. Measured on 31,000
organisation names: a three-letter acronym matched the initials of two or more
names 58% of the time, a two-letter one 89% (so two letters are not read at all),
four letters 10%. :func:`reconcile` scores an initials pair as if the acronym were
the full name, then holds it at ``review`` unless a field other than the name
agrees as well.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any

#: Joining words left out of initials ("Federal Ministry of Health" -> FMH, and FMOH with them).
_STOP = frozenset([
    "of", "and", "the", "for", "de", "la", "le", "les", "du", "des", "der", "die", "das",
    "und", "et", "y", "e", "del", "di", "da", "do", "dos", "a", "an", "in", "on", "at",
    "to", "van", "von",
])

#: Legal-form words removed from the end of a name before reading it.
_FORMS = frozenset([
    "ltd", "limited", "plc", "inc", "incorporated", "llc", "llp", "lp", "corp",
    "corporation", "co", "company", "gmbh", "ag", "sa", "sas", "sarl", "srl", "spa", "bv",
    "nv", "ab", "as", "asa", "oy", "oyj", "kg", "kgaa", "se", "pty", "pvt", "private",
    "public", "sl", "sau", "ug", "mbh", "kk", "lda", "ltda", "sp", "zoo", "ad", "doo",
    "jsc", "pjsc", "ojsc", "cjsc", "ooo", "zao", "oao", "tbk", "bhd", "sdn", "cv", "rl",
    "scs", "scrl", "nig",
])

MIN_LETTERS = 3
MAX_LETTERS = 8


def _tokens(name: str) -> list[str]:
    text = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    words = re.findall(r"[A-Za-z0-9]+", text)
    while words and words[-1].lower() in _FORMS:
        words.pop()
    return words


def acronym_of(name: Any) -> str | None:
    """The acronym, if the whole name is one: 3 to 8 capital letters, legal form aside.

    >>> acronym_of("NPHCDA"), acronym_of("HTB Ltd"), acronym_of("N.P.C."), acronym_of("Who")
    ('NPHCDA', 'HTB', 'NPC', None)
    >>> acronym_of("B F D N Limited")
    'BFDN'
    """
    if not isinstance(name, str) or not name.isascii():
        return None
    from arche.resolve._standardise import _INITIALS, _initials

    words = _tokens(_INITIALS.sub(_initials, name))
    if len(words) != 1:
        return None
    word = words[0]
    if MIN_LETTERS <= len(word) <= MAX_LETTERS and word.isalpha() and word.isupper():
        return word
    return None


def initials_of(name: Any) -> frozenset[str]:
    """The initials a name can be written as: its words' first letters, with and
    without joining words. Empty for a name of fewer than two words, a name with a
    one-letter word, or a name that is itself an acronym.

    >>> sorted(initials_of("Federal Ministry of Health"))
    ['FMH', 'FMOH']
    """
    if not isinstance(name, str) or acronym_of(name):
        return frozenset()
    words = _tokens(name)
    if len(words) < 2 or any(len(w) == 1 for w in words):
        return frozenset()
    main = [w for w in words if w.lower() not in _STOP]
    forms = {"".join(w[0] for w in main).upper(), "".join(w[0] for w in words).upper()}
    return frozenset(f for f in forms if len(f) >= MIN_LETTERS)


def _context(record: dict[str, Any], field: str) -> frozenset[str]:
    """Words in the record's other text fields, to rank candidates past the cap."""
    out: set[str] = set()
    for key, value in record.items():
        if key != field and isinstance(value, str):
            out.update(w.lower() for w in re.findall(r"\w{2,}", value))
    return frozenset(out)


def initials_pairs(
    list_a: list[dict[str, Any]], list_b: list[dict[str, Any]], field: str, *, cap: int,
) -> tuple[dict[tuple[int, int], dict[str, Any]], int]:
    """Every ``(i, j)`` where one name is an acronym and the other's initials spell it.

    Returns ``({(i, j): {"acronym", "side"}}, capped)``: ``side`` is which record
    wrote the acronym. An acronym with more than ``cap`` candidates keeps the
    ``cap`` whose other fields share the most words with its record (then by row);
    ``capped`` counts the candidates dropped that way.
    """
    out: dict[tuple[int, int], dict[str, Any]] = {}
    capped = 0
    for side, acr_list, full_list in (("a", list_a, list_b), ("b", list_b, list_a)):
        by_initials: dict[str, list[int]] = defaultdict(list)
        for row, record in enumerate(full_list):
            for form in initials_of(record.get(field)):
                by_initials[form].append(row)
        for row, record in enumerate(acr_list):
            acronym = acronym_of(record.get(field))
            if acronym is None or acronym not in by_initials:
                continue
            found = sorted(set(by_initials[acronym]))
            if len(found) > cap:
                mine = _context(record, field)
                found = sorted(found, key=lambda r: (-len(mine & _context(full_list[r], field)), r))
                capped += len(found) - cap
                found = found[:cap]
            for other in found:
                pair = (row, other) if side == "a" else (other, row)
                out.setdefault(pair, {"acronym": acronym, "side": side})
    return out, capped
