# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Identity graphs: what is already known about who is who, read before matching.

In Talburt's terms (*Entity Information Life Cycle for Big Data*), matching
resolves **entity references** (the records in your lists) against what an
**identity knowledge base** already holds about each entity: its names, the
references known to be about it, and **assertions** someone has made, that two
references are, or are not, the same. arche keeps that knowledge in a graph and
reads three things from it:

* the **names** an entity is known by, with kind (primary, former, acronym,
  short name, birth name, pseudonym), source and validity dates;
* which entity a **reference** (a record id) is about;
* **assertions** between references: ``same`` or ``not_same``.

After matching it checks two things the names say: a match on a name **another
entity used to have** goes to review, and :func:`name_checks` lists records
whose **reference and name point at different entities**.

``reconcile(..., graph=g)`` uses them: each record gains the names of its
entity, so a former name or an acronym can match (the ``names_field`` route),
and assertions settle pairs (the ``known=`` route). Writing back (identity
capture and update) is the ledger's job.

The graph can live in memory (:class:`MemoryGraph`), in DuckDB
(:func:`from_duckdb`), in RDF (:func:`from_triples`, :func:`from_rdf_file`, or an
Oxigraph store through :func:`from_oxigraph`), or
in a Cypher property-graph database such as Ladybug (:func:`from_cypher`).

Some links are personal data: a musician's legal name behind a stage name.
:class:`HashedNames` holds such links as keyed hashes, so it can confirm that two
names in your data belong to one person without revealing either;
:func:`bundled_artists` is the one arche ships, used by
``reconcile(..., aliases=bundled_artists())``.
"""

from arche.identity._adapters import (
    CYPHER_SCHEMA,
    from_cypher,
    from_duckdb,
    from_oxigraph,
    from_rdf_file,
    from_triples,
)
from arche.identity._base import (
    Assertion,
    IdentityGraph,
    Link,
    MemoryGraph,
    Name,
    Reference,
    normalise_name,
)
from arche.identity._checks import former_holders, name_checks, name_key
from arche.identity._facts import facts_about, load_graph
from arche.identity._hashed import HashedNames, bundled_artists, name_forms

__all__ = [
    "CYPHER_SCHEMA",
    "Assertion",
    "HashedNames",
    "IdentityGraph",
    "Link",
    "MemoryGraph",
    "Name",
    "Reference",
    "bundled_artists",
    "facts_about",
    "former_holders",
    "from_cypher",
    "from_duckdb",
    "from_oxigraph",
    "from_rdf_file",
    "from_triples",
    "load_graph",
    "name_checks",
    "name_forms",
    "name_key",
    "normalise_name",
]
