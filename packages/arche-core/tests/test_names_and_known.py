"""`reconcile(names_field=..., known=...)`: other names per record, and settled pairs.

All names and ids are invented or public bodies' own names.
"""

from __future__ import annotations

import pytest
from arche.resolve import expand_acronyms, reconcile

HEALTH = {"id": "ngpb:health", "name": "Federal Ministry of Health and Social Welfare",
          "names": [{"name": "Federal Ministry of Health", "kind": "former", "until": "2023"},
                    {"name": "FMoH", "kind": "acronym"}]}
REA = {"id": "ngpb:rea", "name": "Rural Electrification Agency",
       "names": [{"name": "REA", "kind": "acronym"},
                 {"name": "National Rural Electrification Agency", "kind": "other"}]}
VESTA = {"id": "x:vesta", "name": "Vesta Wealth Limited"}
RIGHT = [HEALTH, REA, VESTA]


def _run(left, right=RIGHT, **kw):
    return reconcile(left, right, entity="legal_entity", id_field="id", **kw)


def _edge(result, a, b):
    return next((m for m in result["matches"] if m["a_id"] == a and m["b_id"] == b), None)


class TestOtherNames:
    def test_a_former_name_joins(self):
        left = [{"id": "doc-1", "name": "Federal Ministry of Health"}]
        assert _edge(_run(left), "doc-1", "ngpb:health")["decision"] != "match"
        edge = _edge(_run(left, names_field="names"), "doc-1", "ngpb:health")
        assert edge["decision"] == "match"
        assert edge["matched_name"]["b"] == {"name": "Federal Ministry of Health",
                                             "kind": "former", "until": "2023"}
        assert edge["matched_name"]["a"]["kind"] == "name"

    def test_an_acronym_joins_only_as_a_listed_name(self):
        left = [{"id": "doc-2", "name": "REA"}]
        assert _edge(_run(left), "doc-2", "ngpb:rea") is None
        edge = _edge(_run(left, names_field="names"), "doc-2", "ngpb:rea")
        assert edge["decision"] == "match"
        assert edge["matched_name"]["b"]["kind"] == "acronym"
        # An acronym that is not a listed name does not join.
        assert _edge(_run([{"id": "d", "name": "NREA"}], names_field="names"),
                     "d", "ngpb:rea") is None

    def test_two_names_of_one_record_give_one_edge(self):
        left = [{"id": "doc-3", "name": "Rural Electrification Agency",
                 "names": ["REA", "National Rural Electrification Agency"]}]
        result = _run(left, names_field="names")
        assert [(m["a_id"], m["b_id"]) for m in result["matches"]].count(("doc-3", "ngpb:rea")) == 1

    def test_the_field_is_pinned(self):
        result = _run([{"id": "doc-1", "name": "Federal Ministry of Health"}], names_field="names")
        assert result["pins"]["names_field"] == "names"

    def test_off_by_default_nothing_changes(self):
        left = [{"id": "doc-3", "name": "Vesta"},
                {"id": "doc-1", "name": "Federal Ministry of Health"}]
        plain = _run(left)
        right = [{k: v for k, v in r.items() if k != "names"} for r in RIGHT]
        assert plain == _run(left, right)  # the names list is ignored without names_field
        assert "names_field" not in plain["pins"] and "known" not in plain["pins"]

    def test_with_expand_acronyms_on_the_left(self):
        left = expand_acronyms([{"id": "doc-4", "name": "NPHCDA"}], country="NG")
        right = [{"id": "ngpb:phc", "name": "National Primary Health Care Development Agency",
                  "names": [{"name": "NPHCDA", "kind": "acronym"}]}]
        edge = _edge(_run(left, right, names_field="names"), "doc-4", "ngpb:phc")
        assert edge["decision"] == "match"
        assert edge["matched_name"]["b"]["kind"] == "name"

    def test_ids_can_be_recomputed(self):
        from arche.ids import edge_decision_id

        result = _run([{"id": "doc-1", "name": "Federal Ministry of Health"}], names_field="names")
        for edge in result["matches"]:
            assert edge["decision_id"] == edge_decision_id(edge, result["pins"])


class TestKnownPairs:
    def test_not_same_stops_a_match(self):
        left = [{"id": "doc-5", "name": "Vesta"}]
        assert _edge(_run(left), "doc-5", "x:vesta")["decision"] == "match"
        known = {"not_same": [{"a": "doc-5", "b": "x:vesta", "source": "review", "by": "r1"}]}
        edge = _edge(_run(left, known=known), "doc-5", "x:vesta")
        assert edge["decision"] == "no_match"
        assert edge["known"] == {"not_same": {"source": "review", "by": "r1"}}

    def test_same_joins_a_low_scoring_pair_and_shows_its_score(self):
        left = [{"id": "doc-6", "name": "National Rural Electrification Agency of Nigeria"}]
        known = {"same": [{"a": "doc-6", "b": "ngpb:rea", "source": "NOCOPO", "by": "r2"}]}
        edge = _edge(_run(left, known=known), "doc-6", "ngpb:rea")
        assert edge["decision"] == "match"
        assert edge["known"] == {"same": {"source": "NOCOPO", "by": "r2"}}
        assert isinstance(edge["score"], float) and edge["score"] < 0.7

    def test_the_pin_changes_with_the_pairs(self):
        left = [{"id": "doc-5", "name": "Vesta"}]
        one = _run(left, known={"not_same": [{"a": "doc-5", "b": "x:vesta", "by": "r1"}]})
        two = _run(left, known={"not_same": [{"a": "doc-5", "b": "x:vesta", "by": "r2"}]})
        assert one["pins"]["known"] != two["pins"]["known"]
        assert one["matches"][0]["decision_id"] != two["matches"][0]["decision_id"]

    def test_a_pair_both_same_and_not_same_is_an_error(self):
        pair = {"a": "doc-5", "b": "x:vesta"}
        with pytest.raises(ValueError, match="both same and not_same"):
            _run([{"id": "doc-5", "name": "Vesta"}], known={"same": [pair], "not_same": [pair]})

    def test_unknown_ids_are_reported(self):
        result = _run([{"id": "doc-5", "name": "Vesta"}],
                      known={"not_same": [{"a": "doc-404", "b": "x:vesta"}]})
        assert result["known"]["unknown_ids"] == [
            {"kind": "not_same", "a": "doc-404", "b": "x:vesta", "missing": ["a"]}]

    def test_with_names_a_same_pair_still_says_which_name_matched(self):
        left = [{"id": "doc-1", "name": "Federal Ministry of Health"}]
        known = {"same": [{"a": "doc-1", "b": "ngpb:health", "source": "gazette"}]}
        edge = _edge(_run(left, names_field="names", known=known), "doc-1", "ngpb:health")
        assert edge["known"] == {"same": {"source": "gazette"}}
        assert edge["matched_name"]["b"]["kind"] == "former"

    def test_splink_is_refused(self):
        with pytest.raises(ValueError, match="arche engine"):
            _run([{"id": "d", "name": "Vesta"}], names_field="names", backend="splink")
