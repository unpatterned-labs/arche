# Copyright 2026 unpatterned.org
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""arche.identity: one identity graph, read from memory, DuckDB, RDF triples or
Cypher, and used by reconcile."""

import pytest
from arche.identity import (
    CYPHER_SCHEMA,
    Assertion,
    IdentityGraph,
    MemoryGraph,
    Name,
    Reference,
    from_cypher,
    from_duckdb,
    from_triples,
)
from arche.identity._adapters import OWL, WDT
from arche.resolve import reconcile

HEALTH = "ng:fmohsw"
NAMES = [
    Name(HEALTH, "Federal Ministry of Health and Social Welfare", "primary", "gov.ng"),
    Name(HEALTH, "Federal Ministry of Health", "former", "gov.ng", valid_until="2023-08-16"),
    Name(HEALTH, "FMoHSW", "acronym", "gov.ng"),
    Name("ng:fmoh-lagos", "Lagos State Ministry of Health", "primary"),
]
REFS = [Reference("right-1", HEALTH, "register")]
ASSERTS = [Assertion("left-2", "right-2", "not_same", "review", "analyst-3")]


def _graph():
    return MemoryGraph(names=NAMES, references=REFS, assertions=ASSERTS)


def test_reads():
    g = _graph()
    assert isinstance(g, IdentityGraph)
    assert g.entities_named("federal ministry of health") == [HEALTH]
    assert g.entity_of("right-1") == HEALTH
    assert g.entity_of("nobody") is None
    assert [n.kind for n in g.names_of(HEALTH)][0] == "primary"
    assert g.assertions(["left-2", "right-2"])[0].decided_by == "analyst-3"
    assert g.assertions(["left-2"]) == []          # both ends must be asked about


def test_pin_is_the_content_not_the_order():
    assert _graph().pin() == MemoryGraph(names=NAMES[::-1], references=REFS,
                                         assertions=ASSERTS).pin()
    assert _graph().pin() != MemoryGraph(names=NAMES[:2], references=REFS,
                                         assertions=ASSERTS).pin()


def test_two_entities_with_one_name_is_no_answer_for_entity_of():
    g = MemoryGraph(references=[Reference("r", "x"), Reference("r", "y")])
    assert g.entity_of("r") is None


def test_bad_relation_is_an_error():
    with pytest.raises(ValueError, match="relation"):
        MemoryGraph(assertions=[Assertion("a", "b", "maybe")])


def test_duckdb_tables_give_the_same_graph():
    duckdb = pytest.importorskip("duckdb")
    con = duckdb.connect()
    con.execute("create table entity_names(entity_id varchar, name varchar, kind varchar, "
                "source varchar, valid_from varchar, valid_until varchar)")
    con.executemany("insert into entity_names values (?, ?, ?, ?, ?, ?)",
                    [(n.entity_id, n.name, n.kind, n.source, n.valid_from, n.valid_until)
                     for n in NAMES])
    con.execute("create table entity_references as select 'right-1' as reference_id, "
                f"'{HEALTH}' as entity_id, 'register' as source")
    con.execute("create table assertions as select 'left-2' as a, 'right-2' as b, "
                "'not_same' as relation, 'review' as source, 'analyst-3' as decided_by")
    assert from_duckdb(con).pin() == _graph().pin()


def test_duckdb_missing_column_is_named():
    duckdb = pytest.importorskip("duckdb")
    con = duckdb.connect()
    con.execute("create table entity_names as select 'x' as entity_id")
    with pytest.raises(ValueError, match="lacks column"):
        from_duckdb(con, references=None, assertions=None)


def test_rdf_triples():
    q = "http://www.wikidata.org/entity/Q42"
    g = from_triples([(q, WDT + "P742", "Burna Boy"), (q, WDT + "P1477", "Damini Ebunoluwa Ogulu"),
                      ("rec:1", OWL + "differentFrom", "rec:2"),
                      ("rec:1", "https://example.org/refersTo", q)],
                     reference_predicate="https://example.org/refersTo")
    assert g.entities_named("BURNA BOY") == [q]
    assert g.entity_of("rec:1") == q
    assert g.assertions(["rec:1", "rec:2"])[0].relation == "not_same"


class _FakeCypher:
    """Answers the three default queries, as a Ladybug connection would."""

    def __init__(self, rows):
        self.rows = rows
        self.schema = CYPHER_SCHEMA

    def execute(self, query):
        key = ("names" if "KNOWN_AS" in query
               else "references" if "REFERS_TO" in query else "assertions")
        rows = list(self.rows[key])

        class Result:
            def has_next(self):
                return bool(rows)

            def get_next(self):
                return rows.pop(0)
        return Result()


def test_cypher_connection_gives_the_same_graph():
    con = _FakeCypher({
        "names": [(n.entity_id, n.name, n.kind, n.source, n.valid_from, n.valid_until)
                  for n in NAMES],
        "references": [("right-1", HEALTH, "register")],
        "assertions": [("left-2", "right-2", "not_same", "review", "analyst-3")]})
    assert from_cypher(con).pin() == _graph().pin()


LEFT = [{"id": "left-1", "name": "Federal Ministry of Health"},
        {"id": "left-2", "name": "Lagos Health Board"}]
RIGHT = [{"id": "right-1", "name": "Federal Ministry of Health and Social Welfare"},
         {"id": "right-2", "name": "Lagos Health Board"}]


def test_reconcile_with_a_graph_joins_a_former_name_and_applies_an_assertion():
    without = {(e["a_id"], e["b_id"]): e["decision"]
               for e in reconcile(LEFT, RIGHT, entity="legal_entity")["matches"]}
    out = reconcile(LEFT, RIGHT, entity="legal_entity", graph=_graph())
    got = {(e["a_id"], e["b_id"]): e for e in out["matches"]}
    assert without.get(("left-1", "right-1")) != "match"
    assert got[("left-1", "right-1")]["decision"] == "match"
    assert got[("left-1", "right-1")]["matched_name"]["b"]["kind"] == "former"
    assert without.get(("left-2", "right-2")) == "match"
    assert got[("left-2", "right-2")]["decision"] == "no_match"
    assert out["pins"]["identity_graph"] == _graph().pin()
    assert out["identity_graph"]["assertions_used"] == 1
    assert out["identity_graph"]["records"]["reference"] == 1


def test_a_different_graph_changes_the_decision_ids():
    a = reconcile(LEFT, RIGHT, entity="legal_entity", graph=_graph())
    b = reconcile(LEFT, RIGHT, entity="legal_entity",
                  graph=MemoryGraph(names=NAMES, references=REFS))
    ids_a = {e["decision_id"] for e in a["matches"]}
    assert ids_a.isdisjoint({e["decision_id"] for e in b["matches"]})


def test_without_a_graph_nothing_changes():
    out = reconcile(LEFT, RIGHT, entity="legal_entity")
    assert "identity_graph" not in out["pins"] and "identity_graph" not in out


class _Term:
    """A pyoxigraph-like term: its str() is N-Triples, its value is the plain text."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return f"<{self.value}>"


class _FakeOxigraph:
    def __init__(self, triples):
        self.triples = triples
        self.asked = None

    def query(self, sparql):
        self.asked = sparql
        wanted = {p[1:-1] for p in sparql.split("VALUES ?p {")[1].split("}")[0].split()}
        return [{"s": _Term(s), "p": _Term(p), "o": _Term(o)}
                for s, p, o in self.triples if p in wanted]


def test_oxigraph_store_reads_only_what_arche_needs():
    from arche.identity import from_oxigraph

    q = "http://www.wikidata.org/entity/Q42"
    store = _FakeOxigraph([(q, WDT + "P742", "Burna Boy"),
                           (q, WDT + "P569", "1991-07-02"),          # date of birth: never read
                           ("rec:1", OWL + "sameAs", "rec:2")])
    g = from_oxigraph(store)
    assert g.entities_named("Burna Boy") == [q]               # the IRI, not "<...>"
    assert len(g) == 2
    assert "P569" not in store.asked
    assert g.assertions(["rec:1", "rec:2"])[0].relation == "same"


def test_quads_and_term_objects_are_read_by_value():
    class Quad:
        def __init__(self, s, p, o):
            self.subject, self.predicate, self.object = _Term(s), _Term(p), _Term(o)

    g = from_triples([Quad("http://x/e1", WDT + "P1813", "NPHCDA")])
    assert g.entities_named("nphcda") == ["http://x/e1"]
