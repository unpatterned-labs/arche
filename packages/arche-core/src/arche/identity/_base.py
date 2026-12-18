# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""What arche reads from an identity graph, and the in-memory implementation every
adapter shares."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, Protocol, runtime_checkable

RELATIONS = ("same", "not_same")


def normalise_name(name: Any) -> str:
    """The form names are looked up by: accents dropped, case folded, punctuation as space.

    >>> normalise_name("  Fédéral Ministry of Health. ")
    'federal ministry of health'
    """
    if not isinstance(name, str):
        return ""
    text = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


@dataclass(frozen=True)
class Name:
    """One name an entity is known by: Talburt's identity attribute, with where it came from
    and when it held."""

    entity_id: str
    name: str
    kind: str = "other"          # primary, former, acronym, short_name, birth_name, pseudonym, ...
    source: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None


@dataclass(frozen=True)
class Reference:
    """A record in someone's list (an entity reference) known to be about an entity."""

    reference_id: str
    entity_id: str
    source: str | None = None


@dataclass(frozen=True)
class Assertion:
    """A settled reference-to-reference fact: the two records are, or are not, the same."""

    a: str
    b: str
    relation: str                # "same" or "not_same"
    source: str | None = None
    decided_by: str | None = None


@dataclass(frozen=True)
class Link:
    """A fact between two entities, or an entity and a place: ``a`` ``kind`` ``b``.

    ``kind`` is ``owns`` (``a`` owns or controls ``b``) or ``located_at`` (``b`` is a place id,
    such as a postcode); other kinds are kept and pinned but not yet read.
    """

    a: str
    b: str
    kind: str
    source: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None


@runtime_checkable
class IdentityGraph(Protocol):
    """The reads :func:`arche.resolve.reconcile` makes of an identity graph."""

    def names_of(self, entity_id: str) -> list[Name]: ...

    def entities_named(self, name: str) -> list[str]: ...

    def entity_of(self, reference_id: str) -> str | None: ...

    def assertions(self, reference_ids: Iterable[str]) -> list[Assertion]: ...

    def pin(self) -> str: ...


class MemoryGraph:
    """An identity graph held in memory: names, references and assertions.

    Every adapter (DuckDB, RDF, Ladybug) reads its store once into one of these,
    so all of them answer the same questions the same way, and the pin is a
    content hash of what was read: two stores holding the same facts pin the same.

    >>> g = MemoryGraph(
    ...     names=[Name("ng:health", "Federal Ministry of Health and Social Welfare", "primary"),
    ...            Name("ng:health", "Federal Ministry of Health", "former",
    ...                 valid_until="2023-08-16")],
    ...     references=[Reference("doc-7", "ng:health")],
    ...     assertions=[Assertion("doc-7", "doc-9", "not_same", decided_by="reviewer")])
    >>> g.entities_named("FEDERAL MINISTRY OF HEALTH")
    ['ng:health']
    >>> [n.kind for n in g.names_of(g.entity_of("doc-7"))]
    ['primary', 'former']
    >>> g.assertions(["doc-7", "doc-9"])[0].relation
    'not_same'
    """

    def __init__(self, names: Iterable[Name] = (), references: Iterable[Reference] = (),
                 assertions: Iterable[Assertion] = (), links: Iterable[Link] = ()) -> None:
        self._names = sorted(set(names), key=lambda n: (n.entity_id, n.kind != "primary",
                                                        n.name, repr(n)))
        self._references = sorted(set(references), key=lambda r: (r.reference_id, r.entity_id))
        self._assertions = sorted(set(assertions), key=lambda x: (x.a, x.b, x.relation, repr(x)))
        for x in self._assertions:
            if x.relation not in RELATIONS:
                raise ValueError("an assertion's relation is 'same' or 'not_same', "
                                 f"got {x.relation!r}")
        self._by_entity: dict[str, list[Name]] = defaultdict(list)
        self._by_norm: dict[str, set[str]] = defaultdict(set)
        self._by_key: dict[str, set[str]] = defaultdict(set)
        from arche.identity._checks import name_key

        for n in self._names:
            self._by_entity[n.entity_id].append(n)
            key = normalise_name(n.name)
            if key:
                self._by_norm[key].add(n.entity_id)
            if loose := name_key(n.name):
                self._by_key[loose].add(n.entity_id)
        self._entity_of: dict[str, set[str]] = defaultdict(set)
        for r in self._references:
            self._entity_of[r.reference_id].add(r.entity_id)
        self._links = sorted(set(links), key=lambda x: (x.a, x.kind, x.b, repr(x)))
        self._linked: dict[str, list[Link]] = defaultdict(list)
        for x in self._links:
            self._linked[x.a].append(x)
            if x.b != x.a:
                self._linked[x.b].append(x)
        self._about: dict[str, list[Assertion]] = defaultdict(list)
        for x in self._assertions:
            self._about[x.a].append(x)
            self._about[x.b].append(x)

    def names_of(self, entity_id: str) -> list[Name]:
        return list(self._by_entity.get(entity_id, ()))

    def entities_named(self, name: str) -> list[str]:
        return sorted(self._by_norm.get(normalise_name(name), ()))

    def entities_keyed(self, key: str) -> list[str]:
        """Entities with a name whose :func:`arche.identity.name_key` is ``key``."""
        return sorted(self._by_key.get(key, ()))

    def entity_of(self, reference_id: str) -> str | None:
        """The entity a reference is about; ``None`` if unknown or if the graph names two."""
        found = self._entity_of.get(str(reference_id), set())
        return next(iter(found)) if len(found) == 1 else None

    def assertions(self, reference_ids: Iterable[str]) -> list[Assertion]:
        wanted = {str(r) for r in reference_ids}
        return sorted({x for r in wanted for x in self._about.get(r, ())
                       if x.a in wanted and x.b in wanted},
                      key=lambda x: (x.a, x.b, x.relation))

    def links_of(self, node: str) -> list[Link]:
        """Every link with ``node`` at either end."""
        return list(self._linked.get(node, ()))

    def facts(self) -> dict[str, list[dict[str, Any]]]:
        """Everything the graph holds, as plain rows (what the pin hashes)."""
        out = {"names": [asdict(n) for n in self._names],
               "references": [asdict(r) for r in self._references],
               "assertions": [asdict(x) for x in self._assertions]}
        if self._links:  # a graph without links pins as it always did
            out["links"] = [asdict(x) for x in self._links]
        return out

    def pin(self) -> str:
        from arche.ids import content_hash

        return "identity@" + content_hash(self.facts(), prefix="ig").split(":")[-1]

    def __len__(self) -> int:
        return (len(self._names) + len(self._references) + len(self._assertions)
                + len(self._links))
