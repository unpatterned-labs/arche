# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""How :func:`arche.resolve.reconcile` uses an identity graph: names before matching,
assertions after."""

from __future__ import annotations

from collections import Counter
from typing import Any

GRAPH_NAMES = "_identity_names"


def _entity_for(graph: Any, record: dict[str, Any], id_field: str,
                name_field: str) -> tuple[str | None, str]:
    rid = record.get(id_field)
    if rid is not None and (ent := graph.entity_of(str(rid))) is not None:
        return ent, "reference"
    found = graph.entities_named(record.get(name_field) or "")
    if len(found) == 1:
        return found[0], "name"
    return None, "ambiguous name" if len(found) > 1 else "not in graph"


def apply_graph(graph: Any, list_a: list[dict], list_b: list[dict], *, names_field: str | None,
                known: dict | None, id_field: str, name_field: str
                ) -> tuple[list[dict], list[dict], str, dict | None, dict[str, Any]]:
    """Records with their entity's names added, ``known`` with the graph's assertions added,
    and a summary of what the graph contributed."""
    field = names_field or GRAPH_NAMES
    how: Counter[str] = Counter()

    def enrich(rows: list[dict]) -> list[dict]:
        out = []
        for r in rows:
            ent, via = _entity_for(graph, r, id_field, name_field)
            how[via] += 1
            if ent is None:
                out.append(r)
                continue
            extra = [{"name": n.name, "kind": n.kind, **({"source": n.source} if n.source else {})}
                     for n in graph.names_of(ent)]
            out.append({**r, field: list(r.get(field) or []) + extra})
        return out

    a_rows, b_rows = enrich(list_a), enrich(list_b)
    ids_a = {str(r.get(id_field)) for r in list_a}
    ids_b = {str(r.get(id_field)) for r in list_b}
    original = {str(r.get(id_field)): r.get(id_field) for r in [*list_a, *list_b]}
    merged = {"same": list((known or {}).get("same") or []),
              "not_same": list((known or {}).get("not_same") or [])}
    added = 0
    for x in graph.assertions(ids_a | ids_b):
        if x.a in ids_a and x.b in ids_b:
            a, b = x.a, x.b
        elif x.b in ids_a and x.a in ids_b:
            a, b = x.b, x.a
        else:
            continue
        row = {"a": original[a], "b": original[b], "source": x.source or "identity graph"}
        if x.decided_by:
            row["decided_by"] = x.decided_by
        merged[x.relation].append(row)
        added += 1
    summary = {"pin": graph.pin(), "records": dict(sorted(how.items())), "assertions_used": added,
               "id_field": id_field, "name_field": name_field}
    settled = merged if merged["same"] or merged["not_same"] else None
    return a_rows, b_rows, field, settled, summary
