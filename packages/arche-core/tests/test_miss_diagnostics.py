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

"""Why a true pair was missed (`explain_misses`), and what each candidate route costs
(`blocking_routes`)."""

import pytest
from arche.resolve import reconcile
from arche.resolve.metrics import blocking_routes, explain_misses

LEFT = [
    {"id": "a1", "name": "Kano Water Board"},
    {"id": "a2", "name": "NPHCDA"},
    {"id": "a3", "name": "Zaria Grain Traders"},
]
RIGHT = [
    {"id": "b1", "name": "Kano Water Board"},
    {"id": "b2", "name": "National Primary Health Care Development Agency"},
    {"id": "b3", "name": "Zaria Textile Mill"},
]
GOLD = [("a1", "b1"), ("a2", "b2"), ("a3", "b3")]
COMPS = [{"field": "name", "kind": "name", "weight": 1.0}]


def _run(**kw):
    return reconcile(LEFT, RIGHT, COMPS, threshold=0.8, **kw)


def test_reconcile_lists_the_true_pairs_blocking_never_proposed():
    out = _run(truth_pairs=GOLD)
    assert ("a2", "b2") in out["blocking"]["missed"]
    assert ("a1", "b1") not in out["blocking"]["missed"]
    assert out["blocking"]["recall"] == round(1 - len(out["blocking"]["missed"]) / 3, 4)


def test_without_truth_pairs_nothing_new_and_ids_unchanged():
    plain, with_truth = _run(), _run(truth_pairs=GOLD)
    assert "missed" not in plain["blocking"]
    ids = [e["decision_id"] for e in plain["matches"]]
    assert ids == [e["decision_id"] for e in with_truth["matches"]]


def test_explain_misses_puts_every_gold_pair_in_one_bucket():
    out = explain_misses(_run(truth_pairs=GOLD), GOLD)
    assert out["gold"] == 3
    assert sum(out["counts"].values()) == 3
    assert out["counts"]["match"] == 1
    assert ("a2", "b2") in out["pairs"]["never_proposed"]
    assert "match" not in out["pairs"]


def test_explain_misses_without_the_missed_list_cannot_split_the_two():
    out = explain_misses(_run(), GOLD)
    assert "not_surfaced" in out["counts"]
    assert "never_proposed" not in out["counts"]


def test_below_floor_is_a_compared_pair_with_no_edge():
    result = {"matches": [], "blocking": {"missed": []}}
    out = explain_misses(result, [("a", "b")])
    assert out["counts"] == {"match": 0, "review": 0, "below_floor": 1, "never_proposed": 0}


def test_blocking_routes_alone_and_added_in_order():
    out = blocking_routes(LEFT, RIGHT, GOLD, {"words": "words", "acronyms": [("a2", "b2")]})
    assert out["routes"]["words"]["found"] == 2          # Kano, and Zaria shares a word
    assert out["routes"]["acronyms"]["only_here"] == 1
    assert [c["routes"] for c in out["cumulative"]] == [["words"], ["words", "acronyms"]]
    assert out["cumulative"][-1]["recall"] == 1.0
    assert out["missed_by_all"] == []


def test_blocking_routes_reports_the_cost():
    out = blocking_routes(LEFT, RIGHT, GOLD, {"tfidf": ("tfidf", 3)})
    # TF-IDF proposes only names sharing a 3-gram, even with k as large as the list:
    # NPHCDA shares none with its full name.
    route = out["routes"]["tfidf"]
    assert route["pairs"] < 9
    assert route["pairs_per_record"] == round(route["pairs"] / 3, 2)
    assert out["missed_by_all"] == [("a2", "b2")]


def test_blocking_routes_encoder_route():
    class Letters:
        """A toy encoder: one dimension per letter."""

        def encode(self, texts):
            return [[t.lower().count(c) for c in "abcdefghijklmnopqrstuvwxyz"] for t in texts]

    out = blocking_routes(LEFT, RIGHT, GOLD, {"enc": ("encoder", Letters(), 1)})
    assert out["routes"]["enc"]["pairs"] == 3
    assert out["routes"]["enc"]["found"] >= 1


def test_unknown_route_is_an_error():
    with pytest.raises(ValueError, match="unknown route"):
        blocking_routes(LEFT, RIGHT, GOLD, {"x": "nearest"})
