# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Acronyms of organisations, from checked tables, expanded before matching.

An acronym and the name it stands for share no word and almost no letters, so
no name comparator can see that ``NPHCDA`` is the ``National Primary Health
Care Development Agency``. A rule inside the matcher cannot say so either: the
same letters name different bodies in different places. So the knowledge is in
tables, applied as a step the caller can see, before ``reconcile``, and never
inside a comparator, where it would change scores.

Tables live in ``_data/acronyms/``: ``global.json`` for international bodies
(``WHO``, ``UNICEF``), and one file per country (``ng.json``) for national ones.
Each lists only bodies whose name was read on their own site or another official
source, with the page and the date. The global table always applies. A country's table is
chosen by the record's country, found in this order: the ``country`` argument;
the record's own country field; the record's other fields (a city such as
Abuja, a +234 number, a naira amount); the other records in the call, when all
whose country is found agree. When no country is found, every table applies and
an acronym is expanded only when it means one body across all of them. Each
record read says where its country came from.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent / "_data" / "acronyms"
_SHAPE = re.compile(r"^[A-Za-z][A-Za-z&]{1,11}$")


@cache
def _tables() -> dict[str, tuple[dict, ...]]:
    """``{scope: entries}``; the scope is ``global`` or a lower-case country code."""
    out = {}
    for path in sorted(_DIR.glob("*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        out[path.stem] = tuple({**e, "scope": path.stem} for e in body["entries"])
    return out


def acronyms_pin() -> str:
    """Content address of the acronym tables.

    Returns
    -------
    str
        ``"acronyms@<hash>"``. It changes whenever any entry in any table changes.

    Examples
    --------
    >>> from arche.resolve import acronyms_pin
    >>> acronyms_pin().startswith("acronyms@")
    True
    """
    from arche.ids import content_hash

    body = {scope: [{k: v for k, v in e.items() if k != "scope"} for e in entries]
            for scope, entries in _tables().items()}
    return "acronyms@" + content_hash(body, prefix="ac").split(":")[-1]


def _scopes(country: str | None) -> tuple[str, ...]:
    tables = _tables()
    if country is None:
        return tuple(tables)
    cc = country.lower()
    return tuple(s for s in ("global", cc) if s in tables)


def _lookup(text: str, scopes: tuple[str, ...]) -> list[dict]:
    """Entries for ``text`` if the whole of it is an acronym in one of the scopes.

    Written as the body writes it (``FMoH``, ``AfDB``) or in capitals (``AFDB``).
    A lower-case word is never an acronym: ``who`` is a word.
    """
    key = text.strip().replace(".", "").replace(" ", "")
    if not _SHAPE.match(key) or sum(c.isupper() for c in key) < 2:
        return []
    tables = _tables()
    entries = [e for s in scopes for e in tables[s]]
    exact = [e for e in entries if e["acronym"] == key]
    if exact or not key.isupper():
        return exact
    return [e for e in entries if e["acronym"].upper() == key]


_WORDS = re.compile(r"[A-Z][a-z]+(?:[ -][A-Z][a-z]+)?")

#: Country names, and US states (whose names the jurisdiction signals don't
#: read): "Rural Electrification, Columbus, Ohio" is not Nigerian. Georgia and
#: Washington are left out, being a country and a surname as well.
_PLACES = re.compile(
    r"\b(Nigeria|Kenya|Ghana|South Africa|United States|USA|U\.S\.A?\.?)\b|"
    r"\b(Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|"
    r"Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|"
    r"Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|"
    r"New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|"
    r"Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|"
    r"Texas|Utah|Vermont|Virginia|West Virginia|Wisconsin|Wyoming)\b"
)
_COUNTRY_NAMES = {"Nigeria": "NG", "Kenya": "KE", "Ghana": "GH", "South Africa": "ZA"}


def _country_in(record: dict[str, Any], skip: str) -> tuple[str | None, str]:
    """The one country the record's other fields point to, and the signal; else ``(None, "")``.

    Reads the jurisdiction signals (phone codes, currency, registration ids)
    and African city names. Two countries, or none, is no answer.
    """
    from arche.addr.parse import _city_to_country
    from arche.jurisdictions.infer import infer_jurisdiction

    text = " ; ".join(str(v) for k, v in record.items()
                      if k != skip and isinstance(v, (str, int, float)) and not isinstance(v, bool))
    if not text.strip():
        return None, ""
    found: dict[str, str] = {}
    for e in infer_jurisdiction(text).evidence:
        found.setdefault(e.country, e.signal)
    for m in _PLACES.finditer(text):
        if m.group(1):
            found.setdefault(_COUNTRY_NAMES.get(m.group(1), "US"), m.group(1))
        else:
            found.setdefault("US", f"state {m.group(2)}")
    for m in _WORDS.finditer(text):
        for name in (m.group(0), m.group(0).split()[0]):
            cc = _city_to_country(name)
            if cc:
                found.setdefault(cc, f"city {name}")
                break
    return next(iter(found.items())) if len(found) == 1 else (None, "")


def _countries(records: list[dict[str, Any]], country: str | None, field: str,
               country_field: str) -> list[tuple[str | None, str]]:
    """``(country, where it came from)`` for each record."""
    if country:
        return [(country.upper(), "argument")] * len(records)
    out: list[tuple[str | None, str]] = []
    for rec in records:
        own = rec.get(country_field)
        if isinstance(own, str) and own.strip():
            out.append((own.strip().upper(), "record"))
            continue
        cc, signal = _country_in(rec, field)
        out.append((cc, f"record text: {signal}") if cc else (None, ""))
    known = {cc for cc, _ in out if cc}
    if len(known) == 1:
        (only,) = known
        out = [(cc, why) if cc else (only, "other records") for cc, why in out]
    return out


def expand_acronyms(records: Iterable[dict[str, Any]], *, country: str | None = None,
                    field: str = "name", keep: str = "name_as_written",
                    country_field: str = "country") -> list[dict[str, Any]]:
    """Replace a name that is wholly a known acronym with the full name, before matching.

    Parameters
    ----------
    records : iterable of dict
        The records to read. They are copied, never changed.
    country : str, optional
        ISO 3166-1 alpha-2 code, such as ``"NG"``, for every record. Without it
        each record's country is found (see Notes).
    field : str, default "name"
        The field holding the name.
    keep : str, default "name_as_written"
        Where an expanded record keeps the name it arrived with.
    country_field : str, default "country"
        The record field read for its country when ``country`` isn't given.

    Returns
    -------
    list of dict
        One record per input record, in order. A record whose whole name is an
        acronym meaning exactly one body in the tables searched has ``field``
        set to the full name, ``keep`` set to the original, and ``acronym`` set
        to the entry it used and the tables' pin. An acronym with more than one
        meaning is left as written, with ``acronym`` listing the options. Every
        other record is a plain copy.

    See Also
    --------
    acronyms_pin : the tables' content address, also in each record read.

    Notes
    -----
    Only a name that is *wholly* an acronym is read: ``REA`` is, ``REA Kano
    office`` is not. A lower-case word is never read as an acronym.

    A record's country is, in order: ``country``; the record's
    ``country_field``; the one country its other fields point to (a city such
    as Kano, a +234 number, a naira amount; two countries is no answer); the
    country of the other records in the call, when all whose country was found
    agree. With none, every table applies, and an acronym is expanded only when
    it means one body across all of them. ``acronym["country_from"]`` says
    which. A caller that knows the country, from a document or an identity
    graph, should pass it.

    Examples
    --------
    >>> from arche.resolve import expand_acronyms
    >>> out = expand_acronyms([{"id": 1, "name": "WHO"}, {"id": 2, "name": "NPHCDA"},
    ...                        {"id": 3, "name": "who"}])
    >>> out[0]["name"], out[1]["name"], out[1]["name_as_written"]
    ('World Health Organization', 'National Primary Health Care Development Agency', 'NPHCDA')
    >>> out[2]
    {'id': 3, 'name': 'who'}
    >>> rec = expand_acronyms([{"id": 4, "name": "REA", "address": "Plot 1, Garki, Abuja"}])[0]
    >>> rec["name"], rec["acronym"]["country_from"]
    ('Rural Electrification Agency', 'record text: city Abuja')
    """
    pin = acronyms_pin()
    records = [dict(r) for r in records]
    out = []
    for rec, (cc, why) in zip(records, _countries(records, country, field, country_field),
                             strict=True):
        value = rec.get(field)
        hits = _lookup(value, _scopes(cc)) if isinstance(value, str) else []
        names = sorted({e["name"] for e in hits})
        if len(names) == 1:
            entry = hits[0]
            rec[keep] = value
            rec[field] = entry["name"]
            rec["acronym"] = {
                "expanded": True, "acronym": entry["acronym"], "scope": entry["scope"],
                "country": cc, "country_from": why or "not found: every table",
                "source_url": entry.get("source_url"), "checked": entry.get("checked"),
                "table": pin}
        elif names:
            rec["acronym"] = {"expanded": False, "why": "more than one meaning", "options": names,
                              "scopes": sorted({e["scope"] for e in hits}), "country": cc,
                              "country_from": why or "not found: every table", "table": pin}
        out.append(rec)
    return out
