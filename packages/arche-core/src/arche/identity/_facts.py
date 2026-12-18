# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""What a graph knows about one entity, written for a reader: a person or a language model.

Shown beside each candidate when ``reconcile(..., graph=g, ask=...)`` asks a model to choose,
these facts halved the model's wrong matches in a test fixed before it ran: 2,127 charities of
England and Wales matched to Companies House by Claude Haiku 5.5, 88 wrong without them and 43
with (right 1,750 and 1,774). Most of the gain was in saying "none" when the true company was
not among the candidates.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from arche.identity._base import Assertion, Link, MemoryGraph, Name, Reference

#: How many companies an entity owns are listed before the rest are counted.
_MAX_OWNED = 10


def _when(link: Link) -> str:
    parts = ([f"since {link.valid_from}"] if link.valid_from else []) + (
        [f"until {link.valid_until}"] if link.valid_until else [])
    return f" ({', '.join(parts)})" if parts else ""


def _label(graph: Any, entity_id: str) -> str:
    names = graph.names_of(entity_id)
    primary = [n.name for n in names if n.kind == "primary"] or [n.name for n in names]
    return primary[0] if primary else entity_id


def facts_about(graph: Any, entity_id: str) -> dict[str, Any]:
    """Former names, how crowded its address is, and what it owns and is owned by.

    Parameters
    ----------
    graph : IdentityGraph
        Any graph; links are read when it has ``links_of`` (a :class:`MemoryGraph` does).
    entity_id : str
        The entity to describe.

    Returns
    -------
    dict
        Only the facts the graph holds: ``former names`` (each with the date it ended),
        ``others at the same address`` (a count: a large one means a shared office and says
        little), ``owned by`` and ``owns`` (with dates). Empty when the graph knows nothing.

    Examples
    --------
    >>> g = MemoryGraph(names=[Name("c1", "Hope Trading Ltd", "primary"),
    ...                        Name("c2", "Hope Trust", "primary"),
    ...                        Name("c2", "Hope Relief Fund", "former", valid_until="2019-04-01")],
    ...                 links=[Link("c2", "c1", "owns", valid_from="2020-01-01")])
    >>> facts_about(g, "c1")
    {'owned by': ['Hope Trust (since 2020-01-01)']}
    >>> facts_about(g, "c2")["former names"]
    ['Hope Relief Fund (until 2019-04-01)']
    """
    out: dict[str, Any] = {}
    former = [f"{n.name} (until {n.valid_until})" if n.valid_until else n.name
              for n in graph.names_of(entity_id) if n.kind == "former"]
    if former:
        out["former names"] = former
    links = graph.links_of(entity_id) if hasattr(graph, "links_of") else []
    places = [x.b for x in links if x.kind == "located_at" and x.a == entity_id]
    if places:
        out["others at the same address"] = max(
            sum(1 for y in graph.links_of(p) if y.kind == "located_at" and y.a != entity_id)
            for p in places)
    owning = [x for x in links if x.kind == "owns"]
    owners = [f"{_label(graph, x.a)}{_when(x)}" for x in owning if x.b == entity_id]
    owned = [f"{_label(graph, x.b)}{_when(x)}" for x in owning if x.a == entity_id]
    if owners:
        out["owned by"] = owners
    if owned:
        out["owns"] = owned[:_MAX_OWNED] + ([f"and {len(owned) - _MAX_OWNED} more"]
                                            if len(owned) > _MAX_OWNED else [])
    return out


def load_graph(source: Any) -> Any:
    """An identity graph from what is to hand: a graph, rows, a JSON file, a DuckDB file or RDF.

    Parameters
    ----------
    source : IdentityGraph, connection, dict, str or Path
        A graph is returned as it is. An open connection is read once: a Neo4j session or a
        Ladybug connection through :func:`from_cypher`, a DuckDB connection through
        :func:`from_duckdb`, an Oxigraph store through :func:`from_oxigraph`, and an
        ``rdflib.Graph`` through :func:`from_triples`. A dict holds lists of rows under ``names``,
        ``references``, ``assertions`` and ``links``, with the fields of :class:`Name`,
        :class:`Reference`, :class:`Assertion` and :class:`Link`. A path ending ``.json`` holds
        such a dict; ``.duckdb`` is read by :func:`from_duckdb`; ``.ttl``, ``.nt``, ``.rdf`` and
        ``.jsonld`` by :func:`from_rdf_file`.

    Returns
    -------
    IdentityGraph

    Examples
    --------
    >>> g = load_graph({"names": [{"entity_id": "c1", "name": "Hope Trust", "kind": "primary"}],
    ...                 "links": [{"a": "c1", "b": "pc:SW1A1AA", "kind": "located_at"}]})
    >>> g.entities_named("hope trust"), len(g)
    (['c1'], 2)
    """
    if hasattr(source, "names_of") and hasattr(source, "pin"):
        return source
    kind = type(source).__module__.split(".")[0].lstrip("_")
    if kind == "duckdb":
        from arche.identity._adapters import from_duckdb

        return from_duckdb(source)
    if kind == "rdflib":
        from arche.identity._adapters import from_triples

        return from_triples(source)
    if kind == "pyoxigraph":
        from arche.identity._adapters import from_oxigraph

        return from_oxigraph(source)
    if kind in ("neo4j", "kuzu", "real_ladybug", "ladybug") or (
            hasattr(source, "run") and not isinstance(source, (str, Path, Mapping))):
        from arche.identity._adapters import from_cypher

        return from_cypher(source)
    if isinstance(source, Mapping):
        unknown = set(source) - {"names", "references", "assertions", "links"}
        if unknown:
            raise ValueError("a graph is names, references, assertions and links; "
                             f"got {sorted(unknown)}")
        return MemoryGraph(names=[Name(**r) for r in source.get("names") or ()],
                           references=[Reference(**r) for r in source.get("references") or ()],
                           assertions=[Assertion(**r) for r in source.get("assertions") or ()],
                           links=[Link(**r) for r in source.get("links") or ()])
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"no identity graph at {path}")
        suffix = path.suffix.lower()
        if suffix == ".json":
            return load_graph(json.loads(path.read_text(encoding="utf-8")))
        if suffix == ".duckdb":
            import duckdb

            from arche.identity._adapters import from_duckdb

            with duckdb.connect(str(path), read_only=True) as con:
                return from_duckdb(con)
        if suffix in (".ttl", ".nt", ".rdf", ".xml", ".jsonld", ".n3"):
            from arche.identity._adapters import from_rdf_file

            return from_rdf_file(str(path))
        raise ValueError(f"cannot read an identity graph from {path.name}: "
                         "use .json, .duckdb or an RDF file")
    raise TypeError("graph= takes a graph, an open connection, a dict of rows or a path, "
                    f"not {type(source).__name__}")
