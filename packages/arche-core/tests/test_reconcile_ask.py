# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``reconcile(..., ask=...)`` and graph facts: the model settles review edges; the graph says more
about each candidate. A scripted callable stands in for every model. Invented companies."""

from __future__ import annotations

import json

import pytest
from arche.identity import Link, MemoryGraph, Name, Reference, facts_about, load_graph
from arche.llm import LLMConfig, as_config
from arche.resolve import reconcile

LEFT = [{"id": "a1", "name": "Hope Trust", "postcode": "SW1A 1AA"},
        {"id": "a2", "name": "Kibera Youth Fund"}]
RIGHT = [{"id": "b1", "name": "Hope Trust Ltd", "postcode": "SW1A 1AA"},
         {"id": "b2", "name": "Hope Trading Ltd", "postcode": "SW1A 1AA"},
         {"id": "b3", "name": "Kibera Youth Foundation"}]
GRAPH = {"names": [{"entity_id": "c1", "name": "Hope Trust Ltd", "kind": "primary"},
                   {"entity_id": "c2", "name": "Hope Trading Ltd", "kind": "primary"},
                   {"entity_id": "c2", "name": "Hope Relief Shop Ltd", "kind": "former",
                    "valid_until": "2019-04-01"}],
         "references": [{"reference_id": "b1", "entity_id": "c1"},
                        {"reference_id": "b2", "entity_id": "c2"}],
         "links": [{"a": "c1", "b": "c2", "kind": "owns", "valid_from": "2020-01-01"},
                   {"a": "c1", "b": "pc:SW1A1AA", "kind": "located_at"},
                   {"a": "c2", "b": "pc:SW1A1AA", "kind": "located_at"}]}


def model(answer):
    """A model that always answers ``answer`` and keeps what it was shown."""
    seen = []

    def call(messages):
        seen.append(messages)
        return json.dumps({"match": answer}) if answer is not None else "I cannot say."

    call.seen = seen
    return call


def by_pair(result):
    return {(e["a_id"], e["b_id"]): e for e in result["matches"]}


def plain():
    return by_pair(reconcile(LEFT, RIGHT, entity="legal_entity"))


def test_without_ask_nothing_changes():
    assert plain()[("a1", "b2")]["decision"] == "review"
    assert "ask" not in reconcile(LEFT, RIGHT, entity="legal_entity")["pins"]


def test_only_records_with_no_match_and_a_review_edge_are_asked():
    m = model("none")
    reconcile(LEFT, RIGHT, entity="legal_entity", ask=m)
    assert m.seen == []  # a1 already matched b1


def test_none_closes_every_edge_of_the_record():
    left = [{"id": "a1", "name": "Hope Group"}]
    out = reconcile(left, RIGHT[:2], entity="legal_entity", ask=model("none"))
    assert out["asked"]["none"] == 1
    assert {e["decision"] for e in out["matches"]} <= {"no_match"}


def test_a_chosen_candidate_becomes_the_match():
    left = [{"id": "a1", "name": "Hope Group"}]
    m = model("c1")
    out = reconcile(left, RIGHT[:2], entity="legal_entity", ask=m)
    got = [e for e in out["matches"] if e["decision"] == "match"]
    assert len(got) == 1 and got[0]["asked"] == {"answer": "this one"}
    shown = m.seen[0][1]["content"].split("c1: ")[1].split("\n")[0]
    assert json.loads(shown)["name"] == next(r["name"] for r in RIGHT if r["id"] == got[0]["b_id"])


@pytest.mark.parametrize("answer", ["not sure", "c9", None, "c0"])
def test_unsure_or_unreadable_leaves_review(answer):
    left = [{"id": "a1", "name": "Hope Group"}]
    out = reconcile(left, RIGHT[:2], entity="legal_entity", ask=model(answer))
    assert {e["decision"] for e in out["matches"]} == {"review"}
    assert out["asked"]["not_sure" if answer == "not sure" else "unanswered"] == 1


def test_graph_facts_are_shown_only_with_a_graph():
    left = [{"id": "a1", "name": "Hope Group"}]
    bare, rich = model("not sure"), model("not sure")
    reconcile(left, RIGHT[:2], entity="legal_entity", ask=bare)
    out = reconcile(left, RIGHT[:2], entity="legal_entity", ask=rich, graph=GRAPH)
    assert "owned by" not in bare.seen[0][1]["content"]
    text = rich.seen[0][1]["content"]
    assert "Hope Relief Shop Ltd (until 2019-04-01)" in text
    assert "Hope Trust Ltd (since 2020-01-01)" in text
    assert '"others at the same address": 1' in text
    assert "identity graph" in rich.seen[0][0]["content"]
    assert out["pins"]["ask"]["graph_facts"] is True


def test_the_id_is_not_shown_and_the_order_is_fixed():
    left = [{"id": "secret-1", "name": "Hope Group"}]
    a, b = model("not sure"), model("not sure")
    reconcile(left, RIGHT[:2], entity="legal_entity", ask=a)
    reconcile(left, RIGHT[:2], entity="legal_entity", ask=b)
    assert "secret-1" not in a.seen[0][1]["content"]
    assert a.seen == b.seen


def test_pins_and_decision_ids():
    from arche.ids import edge_decision_id

    left = [{"id": "a1", "name": "Hope Group"}]
    out = reconcile(left, RIGHT[:2], entity="legal_entity", ask=model("c1"))
    assert out["pins"]["ask"]["provider"] == "callable"
    for e in out["matches"]:
        assert e["decision_id"] == edge_decision_id(e, out["pins"])


def test_a_stored_batch_is_not_replayable(tmp_path):
    from arche.ledger import Ledger

    with Ledger(tmp_path / "l.duckdb") as ledger:
        reconcile([{"id": "a1", "name": "Hope Group"}], RIGHT[:2], entity="legal_entity",
                  ask=model("c1"), store=ledger)
        rows = ledger._db.execute("select call from arche_decisions").fetchall()
        assert rows and all("ask" in json.loads(r[0]).get("_unreplayable", []) for r in rows)


def test_short_model_names():
    assert as_config("anthropic/claude-haiku-5-5") == LLMConfig(provider="anthropic",
                                                                 model="claude-haiku-5-5",
                                                                 timeout=120.0)
    with pytest.raises(ValueError, match="provider/model"):
        as_config("qwen")


def test_graph_from_rows_json_and_back():
    g = load_graph(GRAPH)
    assert facts_about(g, "c2") == {"former names": ["Hope Relief Shop Ltd (until 2019-04-01)"],
                                    "others at the same address": 1,
                                    "owned by": ["Hope Trust Ltd (since 2020-01-01)"]}
    assert facts_about(g, "c1")["owns"] == ["Hope Trading Ltd (since 2020-01-01)"]
    assert facts_about(g, "nobody") == {}
    assert load_graph(g) is g


def test_graph_from_a_json_file(tmp_path):
    p = tmp_path / "g.json"
    p.write_text(json.dumps(GRAPH))
    assert load_graph(p).pin() == load_graph(GRAPH).pin()
    assert reconcile(LEFT, RIGHT, entity="legal_entity", graph=str(p))["identity_graph"]


def test_bad_graph_inputs_are_named(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_graph(tmp_path / "missing.json")
    with pytest.raises(ValueError, match="names, references"):
        load_graph({"nodes": []})
    with pytest.raises(TypeError):
        load_graph(42)


def test_a_graph_without_links_pins_as_before():
    names = [Name("c1", "Hope Trust Ltd", "primary")]
    assert "links" not in MemoryGraph(names=names).facts()
    assert MemoryGraph(names=names).pin() != MemoryGraph(
        names=names, links=[Link("c1", "pc:X", "located_at")]).pin()


def test_many_owned_are_counted():
    links = [Link("p", f"s{i}", "owns") for i in range(13)]
    owns = facts_about(MemoryGraph(links=links, references=[Reference("x", "p")]), "p")["owns"]
    assert len(owns) == 11 and owns[-1] == "and 3 more"


def test_deidentify_takes_a_short_judge_name():
    from arche import deidentify

    with pytest.raises(RuntimeError, match="Ollama"):
        deidentify("Call me on 0803 555 7890.", "NG", backend="basic",
                   judge="ollama/x")  # nothing listens on this machine's test port


class _Record:
    def __init__(self, row):
        self.row = row

    def values(self):
        return list(self.row)


class _Neo4jSession:
    """Answers the default Cypher queries the way a Neo4j session's ``run`` would."""

    LINKS = "MATCH (a:Entity)-[l:LINK]->(b) RETURN a.id, b.id, l.kind, l.source, l.from, l.until"

    def run(self, query):
        if "KNOWN_AS" in query:
            rows = [("c1", "Hope Trust Ltd", "primary", None, None, None),
                    ("c2", "Hope Trading Ltd", "primary", None, None, None)]
        elif "REFERS_TO" in query:
            rows = [("b1", "c1", None), ("b2", "c2", None)]
        elif "LINK" in query:
            rows = [("c1", "c2", "owns", "psc", "2020-01-01", None)]
        else:
            rows = []
        return [_Record(r) for r in rows]


def test_a_neo4j_session_with_ownership_links():
    from arche.identity import from_cypher

    g = from_cypher(_Neo4jSession(), queries={"links": _Neo4jSession.LINKS})
    assert facts_about(g, "c2") == {"owned by": ["Hope Trust Ltd (since 2020-01-01)"]}
    assert load_graph(_Neo4jSession()).entities_named("hope trust ltd") == ["c1"]


def test_a_duckdb_connection_is_read_as_a_graph():
    duckdb = pytest.importorskip("duckdb")
    con = duckdb.connect()
    con.execute("create table entity_names as select 'c1' as entity_id, 'Hope Trust' as name")
    con.execute("create table entity_references as select 'b1' as reference_id, 'c1' as entity_id")
    con.execute("create table assertions (a varchar, b varchar, relation varchar)")
    assert load_graph(con).entity_of("b1") == "c1"
