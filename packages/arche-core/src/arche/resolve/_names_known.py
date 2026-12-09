# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Other names per record, and pairs a person has already settled, for ``reconcile``.

Both wrap the engine without changing how it scores:

* ``names_field``: each of a record's other names (a former name, an acronym,
  another official spelling) is scored as a candidate of its own, with the
  record's other fields. One edge per record pair is kept, the best, and it
  says which names matched. The kind of a name is reported, never scored.
* ``known``: pairs settled by a person or an official source. ``not_same``
  can hold a pair back as far as ``no_match``; ``same`` makes it a ``match``
  and keeps the score the comparators gave it.

Both are pinned, and every decision id is computed after they are applied, so
a receipt shows they were used and can still be recomputed from the edge.
"""

from __future__ import annotations

from typing import Any

#: The kind given to a record's own ``name``.
PRIMARY = "name"
_SEP = "\x1f"
_RANK = {"match": 2, "review": 1, "no_match": 0}


def _names_of(record: dict[str, Any], names_field: str, name_field: str) -> list[dict[str, Any]]:
    """The record's names: its own first, then each listed one, without repeats."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    own = record.get(name_field)
    if isinstance(own, str) and own.strip():
        out.append({"name": own, "kind": PRIMARY})
        seen.add(own.strip().casefold())
    for item in record.get(names_field) or ():
        entry = {"name": item} if isinstance(item, str) else dict(item)
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        if name.strip().casefold() in seen:
            continue
        seen.add(name.strip().casefold())
        entry.setdefault("kind", "other")
        out.append(entry)
    return out


def expand(records: list[dict[str, Any]], *, names_field: str, name_field: str,
           id_field: str) -> tuple[list[dict[str, Any]], dict[str, tuple[Any, dict]]]:
    """One record per name, and ``{variant id: (record id, name entry)}``.

    A record with no other names stays one record, under its own id.
    """
    out: list[dict[str, Any]] = []
    origin: dict[str, tuple[Any, dict]] = {}
    for i, record in enumerate(records):
        rid = record.get(id_field, i)
        names = _names_of(record, names_field, name_field)
        base = {k: v for k, v in record.items() if k != names_field}
        if len(names) <= 1:
            out.append({**base, id_field: rid})
            origin[_key(rid)] = (rid, names[0] if names else {"name": None, "kind": PRIMARY})
            continue
        for k, entry in enumerate(names):
            vid = f"{rid}{_SEP}{k}"
            out.append({**base, id_field: vid, name_field: entry["name"]})
            origin[vid] = (rid, entry)
    return out, origin


def _key(rid: Any) -> str:
    return rid if isinstance(rid, str) else f"{_SEP}{rid!r}"


def _back(vid: Any, origin: dict[str, tuple[Any, dict]]) -> tuple[Any, dict]:
    if isinstance(vid, str) and vid in origin:
        return origin[vid]
    return origin.get(_key(vid), (vid, {"name": None, "kind": PRIMARY}))


def collapse(matches: list[dict[str, Any]], origin_a: dict, origin_b: dict) -> list[dict[str, Any]]:
    """The best edge per record pair, with record ids and the names that matched."""
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for edge in matches:
        a, name_a = _back(edge["a_id"], origin_a)
        b, name_b = _back(edge["b_id"], origin_b)
        new = {**edge, "a_id": a, "b_id": b,
               "matched_name": {"a": _shown(name_a), "b": _shown(name_b)}}
        new.pop("decision_id", None)
        key = (repr(a), repr(b))
        old = best.get(key)
        rank = (_RANK[new["decision"]], new["score"])
        if old is None or rank > (_RANK[old["decision"]], old["score"]):
            best[key] = new
    return list(best.values())


def _shown(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if v is not None}


# ── known pairs ────────────────────────────────────────────────────────────

def normalise_known(known: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """``known`` checked and in one order: ``{"same": [...], "not_same": [...]}``."""
    if not known:
        return {"same": [], "not_same": []}
    unexpected = set(known) - {"same", "not_same"}
    if unexpected:
        raise ValueError(f"known= takes 'same' and 'not_same'; got {sorted(unexpected)}")
    out: dict[str, list[dict[str, Any]]] = {}
    for kind in ("same", "not_same"):
        rows = []
        for pair in known.get(kind) or ():
            if "a" not in pair or "b" not in pair:
                raise ValueError(f"each known {kind!r} pair needs 'a' and 'b': {pair!r}")
            rows.append({k: pair[k] for k in sorted(pair)})
        out[kind] = sorted(rows, key=lambda r: (repr(r["a"]), repr(r["b"])))
    same = {(repr(r["a"]), repr(r["b"])) for r in out["same"]}
    clash = [r for r in out["not_same"] if (repr(r["a"]), repr(r["b"])) in same]
    if clash:
        raise ValueError(f"a pair is both same and not_same in known=: {clash[0]['a']!r}, "
                         f"{clash[0]['b']!r}")
    return out


def known_pin(known: dict[str, list[dict[str, Any]]]) -> str:
    from arche.ids import content_hash

    return "known@" + content_hash(known, prefix="kn").split(":")[-1]


def apply_known(matches: list[dict[str, Any]], known: dict[str, list[dict[str, Any]]],
                score_pair) -> list[dict[str, Any]]:
    """Apply settled pairs to the edges, adding an edge for a ``same`` pair the engine dropped.

    ``score_pair(a_id, b_id)`` returns the engine's edge for one pair scored
    with no floor, or ``None`` when the two records share no comparable field.
    """
    by_pair = {(repr(m["a_id"]), repr(m["b_id"])): m for m in matches}
    for row in known["not_same"]:
        edge = by_pair.get((repr(row["a"]), repr(row["b"])))
        if edge is not None:
            edge["decision"] = "no_match"
            edge["known"] = {"not_same": _reason(row)}
    for row in known["same"]:
        key = (repr(row["a"]), repr(row["b"]))
        edge = by_pair.get(key)
        if edge is None:
            edge = score_pair(row["a"], row["b"])
            if edge is None:
                edge = {"a_id": row["a"], "b_id": row["b"], "score": None,
                        "evidence": {}, "distinctive_max": None}
            matches.append(edge)
            by_pair[key] = edge
        edge["decision"] = "match"
        edge.pop("ambiguous", None)
        edge.pop("uncorroborated", None)
        edge["known"] = {"same": _reason(row)}
    return matches


def _reason(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in ("a", "b")}


def unknown_ids(known: dict[str, list[dict[str, Any]]], ids_a: set, ids_b: set) -> list[dict]:
    """The settled pairs naming an id that is in neither list it should be in."""
    out = []
    for kind in ("same", "not_same"):
        for row in known[kind]:
            missing = [side for side, rid, ids in (("a", row["a"], ids_a), ("b", row["b"], ids_b))
                       if repr(rid) not in ids]
            if missing:
                out.append({"kind": kind, "a": row["a"], "b": row["b"], "missing": missing})
    return out
