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

"""reconcile(initials=True): an acronym meets the names whose initials spell it,
and never decides alone."""

import pytest
from arche.resolve import reconcile
from arche.resolve._initials import acronym_of, initials_of, initials_pairs

NAME = [{"field": "name", "kind": "name", "weight": 1.0}]
NAME_PHONE = NAME + [{"field": "phone", "kind": "phone", "weight": 1.0}]


@pytest.mark.parametrize(("name", "acronym"), [
    ("NPHCDA", "NPHCDA"), ("HTB Ltd", "HTB"), ("N.P.C.", "NPC"), ("NAFDAC", "NAFDAC"),
    ("AU", None),                 # two letters: too many collide
    ("Who", None),                # a word, not capitals
    ("Kano Water", None),         # two words
    ("ABCDEFGHI", None),          # longer than 8
    ("ÉCOLE", None),              # not ASCII
])
def test_acronym_of(name, acronym):
    assert acronym_of(name) == acronym


def test_initials_of():
    assert "NPHCDA" in initials_of("National Primary Health Care Development Agency")
    assert "BOI" in initials_of("Bank of Industry Limited")
    assert initials_of("I F S Limited") == frozenset()        # one-letter words
    assert initials_of("Kano") == frozenset()                 # one word
    assert initials_of("HTB") == frozenset()                  # an acronym itself


def test_pairs_both_directions_and_the_cap():
    a = [{"name": "HTB"}, {"name": "Hampshire Trust Bank"}]
    b = [{"name": "Hampshire Trust Bank Plc"}, {"name": "HTB"},
         {"name": "Harbour Tile Builders"}, {"name": "Hill Top Bakery"}]
    pairs, capped = initials_pairs(a, b, "name", cap=2)
    assert pairs[(1, 1)] == {"acronym": "HTB", "side": "b"}
    assert sum(1 for (i, _), v in pairs.items() if i == 0) == 2     # three candidates, cap 2
    assert capped == 1


def test_off_by_default_nothing_changes():
    a = [{"id": "a1", "name": "NPHCDA"}]
    b = [{"id": "b1", "name": "National Primary Health Care Development Agency"}]
    out = reconcile(a, b, NAME, threshold=0.8)
    assert out["matches"] == []
    assert "initials" not in out["pins"]


def test_name_only_initials_pair_is_review_not_match():
    a = [{"id": "a1", "name": "NPHCDA"}]
    b = [{"id": "b1", "name": "National Primary Health Care Development Agency"}]
    out = reconcile(a, b, NAME, threshold=0.8, initials=True)
    (edge,) = out["matches"]
    assert edge["decision"] == "review"
    assert edge["initials"] == {"acronym": "NPHCDA", "side": "a"}
    assert edge["candidate"] == {"route": "initials"}
    assert out["pins"]["initials"]["cap"] == 20
    assert out["blocking"]["strategies"]["initials"] == 1


def test_another_field_agreeing_lets_it_match():
    a = [{"id": "a1", "name": "NPHCDA", "phone": "+2349000000001"}]
    b = [{"id": "b1", "name": "National Primary Health Care Development Agency",
          "phone": "+2349000000001"}]
    (edge,) = reconcile(a, b, NAME_PHONE, threshold=0.8, initials=True)["matches"]
    assert edge["decision"] == "match"


def test_another_field_disagreeing_keeps_it_low():
    a = [{"id": "a1", "name": "HTB", "phone": "+441111111111"}]
    b = [{"id": "b1", "name": "Hill Top Bakery", "phone": "+442222222222"}]
    out = reconcile(a, b, NAME_PHONE, threshold=0.8, initials=True)
    assert all(e["decision"] != "match" for e in out["matches"])


def test_pins_change_decision_ids_only_when_on():
    a = [{"id": "a1", "name": "Kano Water Board"}]
    b = [{"id": "b1", "name": "Kano Water Board"}]
    off = reconcile(a, b, NAME, threshold=0.8)["matches"][0]["decision_id"]
    on = reconcile(a, b, NAME, threshold=0.8, initials=True)["matches"][0]["decision_id"]
    assert off != on


def test_needs_a_name_comparator_and_a_positive_cap():
    a = [{"id": "a1", "name": "NPHCDA"}]
    with pytest.raises(ValueError, match="'placename' comparator"):
        reconcile(a, a, [{"field": "phone", "kind": "phone", "weight": 1.0}], initials=True)
    with pytest.raises(ValueError, match="initials_cap"):
        reconcile(a, a, NAME, initials=True, initials_cap=0)


def test_works_with_the_public_reconcile_and_an_entity_pack():
    a = [{"id": "a1", "name": "NPHCDA"}]
    b = [{"id": "b1", "name": "National Primary Health Care Development Agency"}]
    out = reconcile(a, b, entity="legal_entity", initials=True)
    assert [e["decision"] for e in out["matches"]] == ["review"]
