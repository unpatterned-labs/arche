# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Read an identity graph from DuckDB, from RDF triples, or from a Ladybug (Cypher) database.

Each adapter reads its store once into a :class:`~arche.identity.MemoryGraph`, so
every store answers the same reads the same way and pins by what it held. None
of them imports a database package: each takes an object the caller already has
(a DuckDB connection, an iterable of triples such as an ``rdflib.Graph``, a
Ladybug connection), so arche-core gains no dependency.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from arche.identity._base import Assertion, Link, MemoryGraph, Name, Reference

# ── DuckDB ─────────────────────────────────────────────────────────────────


def from_duckdb(connection: Any, *, names: str = "entity_names",
                references: str | None = "entity_references",
                assertions: str | None = "assertions") -> MemoryGraph:
    """An identity graph from three DuckDB tables (or views, or files DuckDB can read).

    ``names``: ``entity_id, name`` and optionally ``kind, source, valid_from, valid_until``.
    ``references``: ``reference_id, entity_id`` and optionally ``source``.
    ``assertions``: ``a, b, relation`` and optionally ``source, decided_by``.
    A table name may be any DuckDB relation, e.g. ``"read_parquet('names.parquet')"``;
    pass ``None`` to skip a table.

    >>> import duckdb
    >>> con = duckdb.connect()
    >>> _ = con.execute("create table entity_names as select 'q1' as entity_id, "
    ...                 "'Burna Boy' as name, 'pseudonym' as kind")
    >>> from_duckdb(con, references=None, assertions=None).entities_named("burna boy")
    ['q1']
    """
    def rows(relation: str, wanted: tuple[str, ...], optional: tuple[str, ...]) -> list[dict]:
        cols = [c[0] for c in connection.execute(f"select * from {relation} limit 0").description]
        missing = [c for c in wanted if c not in cols]
        if missing:
            raise ValueError(f"{relation} lacks column(s) {missing}; it has {cols}")
        pick = list(wanted) + [c for c in optional if c in cols]
        result = connection.execute(f"select {', '.join(pick)} from {relation}").fetchall()
        return [{k: (None if v is None else str(v)) for k, v in zip(pick, r, strict=True)}
                for r in result]

    n = [Name(**{**r, "kind": r.get("kind") or "other"})
         for r in rows(names, ("entity_id", "name"),
                       ("kind", "source", "valid_from", "valid_until"))]
    refs = ([Reference(**r) for r in rows(references, ("reference_id", "entity_id"), ("source",))]
            if references else [])
    asserts = ([Assertion(**r) for r in rows(assertions, ("a", "b", "relation"),
                                             ("source", "decided_by"))]
               if assertions else [])
    return MemoryGraph(names=n, references=refs, assertions=asserts)


# ── RDF ────────────────────────────────────────────────────────────────────

SKOS = "http://www.w3.org/2004/02/skos/core#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
WDT = "http://www.wikidata.org/prop/direct/"
SCHEMA = "http://schema.org/"

#: Predicate -> name kind. Wikidata's: short name (P1813), birth name (P1477),
#: pseudonym (P742), official name (P1448).
NAME_PREDICATES: dict[str, str] = {
    SKOS + "prefLabel": "primary", RDFS + "label": "primary", SKOS + "altLabel": "other",
    SCHEMA + "name": "primary", SCHEMA + "alternateName": "other",
    WDT + "P1448": "official_name", WDT + "P1813": "short_name", WDT + "P1477": "birth_name",
    WDT + "P742": "pseudonym",
}
#: Predicates between two references: owl:sameAs and owl:differentFrom.
ASSERTION_PREDICATES: dict[str, str] = {OWL + "sameAs": "same", OWL + "differentFrom": "not_same"}


def from_triples(triples: Iterable[tuple[Any, Any, Any]], *,
                 name_predicates: Mapping[str, str] | None = None,
                 reference_predicate: str | None = None,
                 assertion_predicates: Mapping[str, str] | None = None,
                 source: str | None = None) -> MemoryGraph:
    """An identity graph from RDF triples: any iterable of ``(subject, predicate, object)``.

    An ``rdflib.Graph`` is one (``from_triples(rdflib.Graph().parse("slice.ttl"))``); so
    is a list of tuples. Subjects are entity ids, as strings. A triple whose
    predicate is in ``name_predicates`` gives the subject a name of that kind;
    ``reference_predicate`` (e.g. ``"https://example.org/refersTo"``) links a
    reference (subject) to an entity (object); ``assertion_predicates`` say two
    references are, or are not, the same.

    >>> g = from_triples([
    ...     ("http://www.wikidata.org/entity/Q2", WDT + "P742", "Burna Boy"),
    ...     ("http://www.wikidata.org/entity/Q2", WDT + "P1477", "Damini Ebunoluwa Ogulu")])
    >>> sorted(n.kind for n in g.names_of("http://www.wikidata.org/entity/Q2"))
    ['birth_name', 'pseudonym']
    """
    names_map = dict(NAME_PREDICATES if name_predicates is None else name_predicates)
    assert_map = dict(ASSERTION_PREDICATES if assertion_predicates is None
                      else assertion_predicates)
    names, refs, asserts = [], [], []
    for item in triples:
        s, p, o = (_term(x) for x in _spo(item))
        if p in names_map:
            names.append(Name(s, o, names_map[p], source))
        elif reference_predicate is not None and p == reference_predicate:
            refs.append(Reference(s, o, source))
        elif p in assert_map:
            asserts.append(Assertion(s, o, assert_map[p], source))
    return MemoryGraph(names=names, references=refs, assertions=asserts)


def _term(x: Any) -> str:
    """An RDF term as a plain string: an IRI without brackets, a literal's text.

    rdflib terms are ``str`` subclasses already; pyoxigraph's and others' carry
    ``.value`` (their ``str()`` is N-Triples, ``<http://...>``).
    """
    if isinstance(x, str):
        return str(x)
    value = getattr(x, "value", None)
    return str(value) if value is not None else str(x)


def _spo(item: Any) -> tuple[Any, Any, Any]:
    if hasattr(item, "subject") and hasattr(item, "predicate") and hasattr(item, "object"):
        return item.subject, item.predicate, item.object
    return item[0], item[1], item[2]          # a triple, or a quad's first three


def from_oxigraph(store: Any, *, graph: str | None = None,
                  name_predicates: Mapping[str, str] | None = None,
                  reference_predicate: str | None = None,
                  assertion_predicates: Mapping[str, str] | None = None,
                  source: str | None = None) -> MemoryGraph:
    """An identity graph from an Oxigraph store (``pyoxigraph.Store``), or any store with
    a SPARQL ``query()`` whose solutions are indexed by variable and carry ``.value``.

    Only the predicates arche reads are asked for, in one SPARQL query, so a store
    holding a whole Wikidata slice is not copied out. ``graph`` limits it to one
    named graph.
    """
    names_map = dict(NAME_PREDICATES if name_predicates is None else name_predicates)
    assert_map = dict(ASSERTION_PREDICATES if assertion_predicates is None
                      else assertion_predicates)
    wanted = [*names_map, *assert_map, *([reference_predicate] if reference_predicate else [])]
    values = " ".join(f"<{p}>" for p in wanted)
    pattern = "?s ?p ?o ." if graph is None else f"GRAPH <{graph}> {{ ?s ?p ?o . }}"
    solutions = store.query(f"SELECT ?s ?p ?o WHERE {{ VALUES ?p {{ {values} }} {pattern} }}")
    triples = [(_term(row["s"]), _term(row["p"]), _term(row["o"])) for row in solutions]
    return from_triples(triples, name_predicates=names_map,
                        reference_predicate=reference_predicate,
                        assertion_predicates=assert_map, source=source)


def from_rdf_file(path: str, *, format: str | None = None, **kwargs: Any) -> MemoryGraph:
    """:func:`from_triples` over a file parsed by ``rdflib`` (``pip install rdflib``)."""
    try:
        import rdflib
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ImportError("from_rdf_file needs rdflib: pip install rdflib") from exc
    return from_triples(rdflib.Graph().parse(path, format=format), **kwargs)


# ── Ladybug (Cypher property graph) ──────────────────────────────────────────

#: The property-graph shape read by :func:`from_cypher`.
CYPHER_SCHEMA = """
CREATE NODE TABLE Entity(id STRING, PRIMARY KEY(id));
CREATE NODE TABLE Name(name STRING, PRIMARY KEY(name));
CREATE NODE TABLE Reference(id STRING, PRIMARY KEY(id));
CREATE REL TABLE KNOWN_AS(FROM Entity TO Name, kind STRING, source STRING,
                          valid_from STRING, valid_until STRING);
CREATE REL TABLE REFERS_TO(FROM Reference TO Entity, source STRING);
CREATE REL TABLE ASSERTED(FROM Reference TO Reference, relation STRING, source STRING,
                          decided_by STRING);
"""

_QUERIES = {
    "names": "MATCH (e:Entity)-[k:KNOWN_AS]->(n:Name) RETURN e.id, n.name, k.kind, k.source, "
             "k.valid_from, k.valid_until",
    "references": "MATCH (r:Reference)-[x:REFERS_TO]->(e:Entity) RETURN r.id, e.id, x.source",
    "assertions": "MATCH (a:Reference)-[x:ASSERTED]->(b:Reference) RETURN a.id, b.id, x.relation, "
                  "x.source, x.decided_by",
}


def _cypher_rows(connection: Any, query: str) -> list[tuple]:
    if not hasattr(connection, "execute") and hasattr(connection, "run"):  # a Neo4j session
        return [tuple(record.values()) for record in connection.run(query)]
    result = connection.execute(query)
    if hasattr(result, "get_all"):
        return [tuple(r) for r in result.get_all()]
    out = []
    while result.has_next():
        out.append(tuple(result.get_next()))
    return out


def from_cypher(connection: Any, *, queries: Mapping[str, str] | None = None) -> MemoryGraph:
    """An identity graph from a Cypher database: Ladybug (formerly Kùzu) or Neo4j.

    ``connection`` is the caller's open connection: a Ladybug connection (anything with
    ``execute(query)`` returning a result with ``get_all()`` or ``has_next()``/``get_next()``)
    or a Neo4j session (``run(query)``). The default queries read :data:`CYPHER_SCHEMA`;
    pass ``queries`` (keys ``names``, ``references``, ``assertions``) for another
    shape, each returning the columns in the order the defaults do. A ``links`` query, if
    given, returns ``a, b, kind, source, valid_from, valid_until``: ownership as
    ``owns``, an address as ``located_at``.
    """
    q = {**_QUERIES, **(queries or {})}

    def s(v: Any) -> str | None:
        return None if v is None else str(v)

    names = [Name(s(e), s(n), s(k) or "other", s(src), s(vf), s(vu))
             for e, n, k, src, vf, vu in _cypher_rows(connection, q["names"])]
    refs = [Reference(s(r), s(e), s(src))
            for r, e, src in _cypher_rows(connection, q["references"])]
    asserts = [Assertion(s(a), s(b), s(rel), s(src), s(by))
               for a, b, rel, src, by in _cypher_rows(connection, q["assertions"])]
    links = ([Link(s(a), s(b), s(k), s(src), s(vf), s(vu))
              for a, b, k, src, vf, vu in _cypher_rows(connection, q["links"])]
             if q.get("links") else [])
    return MemoryGraph(names=names, references=refs, assertions=asserts, links=links)
