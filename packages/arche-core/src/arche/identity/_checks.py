# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""What an identity graph says about a match after it is made.

Two checks, both read from names the graph already holds:

* **The name changed hands.** Two records agree on a name, but the graph says
  another entity used to have it: a company was renamed, and a new one took the
  old name. A name alone does not settle such a pair, so ``reconcile(...,
  graph=g)`` sends it to review.
* **The number and the name disagree.** A record carries a reference the graph
  knows (a company number) and a name that entity has never had. When another
  entity has, or had, that name, the record points two ways at once.

Measured on 17 Dec 2026 against the charity register of England and Wales and
Companies House: of 28,037 charities matched to a company on an identical name,
the first check flagged 147 (0.5%), which were wrong 23 times as often as the
rest. 60 of the 65 wrong matches were charities whose own company number
belongs to a company that never had their name.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from arche.identity._base import normalise_name

#: Words a name's legal form adds or drops without changing whom it names.
_FORMS = frozenset({"ltd", "limited", "plc", "llp", "lp", "cic", "cio", "inc", "llc"})


def name_key(name: Any) -> str:
    """A name as the checks compare it: normalised, less a leading "the" and a legal form.

    >>> name_key("The Hill Rise Healthcare Limited")
    'hill rise healthcare'
    >>> name_key("HILL RISE HEALTHCARE LTD.")
    'hill rise healthcare'
    """
    words = normalise_name(name).split()
    if words[:1] == ["the"]:
        words = words[1:]
    while words and words[-1] in _FORMS:
        words.pop()
    return " ".join(words)


def _keyed(graph: Any, name: Any) -> list[str]:
    key = name_key(name)
    if not key:
        return []
    if hasattr(graph, "entities_keyed"):
        return graph.entities_keyed(key)
    return graph.entities_named(name)


def former_holders(graph: Any, name: Any, exclude: Iterable[str | None] = ()) -> list[str]:
    """Entities, other than ``exclude``, that used to be known by ``name``."""
    key, skip = name_key(name), set(exclude)
    return sorted(e for e in _keyed(graph, name) if e not in skip and any(
        n.kind == "former" and name_key(n.name) == key for n in graph.names_of(e)))


def name_checks(graph: Any, records: Sequence[dict[str, Any]], *, ref_field: str,
                name_field: str = "name", id_field: str = "id") -> list[dict[str, Any]]:
    """Records whose reference and name point at different entities, according to ``graph``.

    Parameters
    ----------
    graph : IdentityGraph
        Knows which entity each reference is about, and every name each entity has had.
    records : sequence of dict
        Each with a reference (``ref_field``, for example a company number) and a name.
    ref_field : str
        The field holding the reference the graph knows.
    name_field : str
        The field holding the record's name.
    id_field : str
        The field naming the record in the findings.

    Returns
    -------
    list of dict
        One per record that disagrees: ``id``, the ``entity`` its reference names, and
        ``finding``. ``"name_held_by_another"`` when ``other_entities`` have, or had, the
        record's name: the record points two ways. ``"name_not_known"`` when no entity in
        the graph has it, which is weaker: a charity may trade under a name its company never
        registered. A record whose reference the graph does not know is left out. No names
        are returned, only entity ids, since a graph of people holds personal data.

    Examples
    --------
    >>> from arche.identity import MemoryGraph, Name, Reference
    >>> g = MemoryGraph(names=[Name("ch:1", "Rowan Trading Ltd", "primary"),
    ...                        Name("ch:1", "Breakspear Medical Ltd", "former"),
    ...                        Name("ch:2", "Breakspear Medical Ltd", "primary")],
    ...                 references=[Reference("00000001", "ch:1")])
    >>> name_checks(g, [{"id": "r1", "company": "00000001", "name": "Breakspear Medical"}],
    ...             ref_field="company")
    []
    >>> name_checks(g, [{"id": "r2", "company": "00000001", "name": "Hillside Care"}],
    ...             ref_field="company")[0]["finding"]
    'name_not_known'
    """
    out = []
    for r in records:
        ref = r.get(ref_field)
        entity = graph.entity_of(str(ref)) if ref not in (None, "") else None
        if entity is None:
            continue
        key = name_key(r.get(name_field))
        if not key or any(name_key(n.name) == key for n in graph.names_of(entity)):
            continue
        others = [e for e in _keyed(graph, r.get(name_field)) if e != entity]
        out.append({"id": r.get(id_field), "reference": ref, "entity": entity,
                    "finding": "name_held_by_another" if others else "name_not_known",
                    **({"other_entities": others} if others else {})})
    return out


def check_matches(graph: Any, matches: list[dict[str, Any]], list_a: Sequence[dict],
                  list_b: Sequence[dict], *, id_field: str, name_field: str) -> int:
    """Send to review every match whose name another entity used to have. Returns how many."""
    from arche.identity._use import _entity_for

    by_a = {repr(r.get(id_field, i)): r for i, r in enumerate(list_a)}
    by_b = {repr(r.get(id_field, j)): r for j, r in enumerate(list_b)}
    sent = 0
    for edge in matches:
        if edge.get("decision") != "match" or "same" in (edge.get("known") or {}):
            continue
        ra, rb = by_a.get(repr(edge.get("a_id"))), by_b.get(repr(edge.get("b_id")))
        if ra is None or rb is None:
            continue
        # Only an entity the record's own id names is excluded: placing a record by a name
        # another entity used to have would excuse exactly the case this check is for.
        own = {e for r in (ra, rb) for e, via in [_entity_for(graph, r, id_field, name_field)]
               if via == "reference"}
        names = dict.fromkeys(x for x in (ra.get(name_field), rb.get(name_field)) if x)
        held = sorted({e for n in names for e in former_holders(graph, n, own)})
        if held:
            edge["decision"] = "review"
            edge["graph_check"] = {"name_changed_hands": held}
            sent += 1
    return sent

