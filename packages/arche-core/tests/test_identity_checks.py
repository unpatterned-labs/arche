# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""The two checks an identity graph makes after matching: names that changed hands, and records
whose number and name point at different entities. Invented companies."""

from __future__ import annotations

from arche.identity import MemoryGraph, Name, Reference, former_holders, name_checks, name_key
from arche.resolve import reconcile

# Rowan Trading used to be Breakspear Medical; a new company took that name in 2024.
NAMES = [Name("ch:01", "Rowan Trading Limited", "primary"),
         Name("ch:01", "Breakspear Medical Group Limited", "former", valid_until="2023-05-01"),
         Name("ch:02", "Breakspear Medical Group Limited", "primary", valid_from="2024-02-01"),
         Name("ch:03", "Hill Rise Healthcare Ltd", "primary")]
REFS = [Reference("01", "ch:01"), Reference("02", "ch:02"), Reference("03", "ch:03")]
GRAPH = MemoryGraph(names=NAMES, references=REFS)
CLINICS = [
    {"id": "cqc-1", "name": "Breakspear Medical Group", "address": "Hemel Hempstead HP2 4FD"},
    {"id": "cqc-2", "name": "Hill Rise Healthcare", "address": "7 Hill Rise, Richmond TW10 6UQ"},
]
REGISTER = [
    {"id": "02", "name": "BREAKSPEAR MEDICAL GROUP LIMITED", "address": "Leighton Buzzard LU7 1AE"},
    {"id": "03", "name": "HILL RISE HEALTHCARE LTD", "address": "7 Hill Rise, Richmond TW10 6UQ"},
]


def edges(**kw):
    out = reconcile(CLINICS, REGISTER, entity="legal_entity", **kw)
    return out, {(e["a_id"], e["b_id"]): e for e in out["matches"]}


def test_name_key_drops_the_and_legal_form_only():
    assert name_key("The Hill Rise Healthcare Limited") == name_key("HILL RISE HEALTHCARE LTD.")
    assert name_key("Theatre Ltd") == "theatre"
    assert name_key(None) == "" and name_key("Ltd") == ""


def test_former_holders():
    assert former_holders(GRAPH, "Breakspear Medical Group") == ["ch:01"]
    assert former_holders(GRAPH, "Breakspear Medical Group", exclude=["ch:01"]) == []
    assert former_holders(GRAPH, "Hill Rise Healthcare") == []


def test_a_name_that_changed_hands_goes_to_review():
    plain = edges()[1]
    out, got = edges(graph=GRAPH)
    assert plain[("cqc-1", "02")]["decision"] == "match"
    edge = got[("cqc-1", "02")]
    assert edge["decision"] == "review" and edge["graph_check"] == {"name_changed_hands": ["ch:01"]}
    assert got[("cqc-2", "03")]["decision"] == "match" and "graph_check" not in got[("cqc-2", "03")]
    assert out["identity_graph"]["sent_to_review"] == 1
    assert out["pins"]["graph_checks"] == "name_changed_hands@1"
    assert edge["decision_id"] != plain[("cqc-1", "02")]["decision_id"]


def test_the_decision_id_matches_the_edge_as_returned():
    from arche.ids import edge_decision_id

    out, got = edges(graph=GRAPH)
    edge = got[("cqc-1", "02")]
    assert edge["decision_id"] == edge_decision_id(edge, out["pins"])


def test_a_renamed_company_matched_on_its_own_old_name_is_not_held():
    old = [{"id": "01", "name": "Breakspear Medical Group Ltd"}]
    rows = [{"id": "x", "name": "Breakspear Medical Group"}]
    graph = MemoryGraph(names=NAMES[:2], references=REFS[:1])
    got = reconcile(rows, old, entity="legal_entity", graph=graph)["matches"]
    assert [e["decision"] for e in got] == ["match"]


def test_a_person_s_same_wins():
    g = MemoryGraph(names=NAMES, references=REFS)
    out, got = edges(graph=g, known={"same": [{"a": "cqc-1", "b": "02", "by": "reviewer"}]})
    assert got[("cqc-1", "02")]["decision"] == "match"
    assert out["identity_graph"]["sent_to_review"] == 0


def test_number_and_name_that_disagree():
    rows = [{"id": "c1", "company": "01", "name": "Breakspear Medical Group"},   # its own old name
            {"id": "c2", "company": "01", "name": "Hill Rise Healthcare"},       # another's name
            {"id": "c3", "company": "03", "name": "Sunnybank Day Centre"},       # nobody's
            {"id": "c4", "company": "03", "name": "The Hill Rise Healthcare"},   # fine
            {"id": "c5", "company": "99", "name": "Anything"},                   # unknown number
            {"id": "c6", "company": None, "name": "Anything"}]
    got = {r["id"]: r for r in name_checks(GRAPH, rows, ref_field="company")}
    assert set(got) == {"c2", "c3"}
    assert got["c2"] == {"id": "c2", "reference": "01", "entity": "ch:01",
                         "finding": "name_held_by_another", "other_entities": ["ch:03"]}
    assert got["c3"]["finding"] == "name_not_known" and "other_entities" not in got["c3"]


def test_without_a_graph_no_check_runs():
    out, got = edges()
    assert "graph_checks" not in out["pins"] and "graph_check" not in got[("cqc-1", "02")]
