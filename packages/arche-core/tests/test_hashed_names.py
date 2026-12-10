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

"""HashedNames: links between names held as hashes, and reconcile(aliases=)."""

import gzip

import pytest
from arche.identity import HashedNames, name_forms
from arche.resolve import reconcile

PAIRS = [("Burna Boy", "Damini Ebunoluwa Ogulu"), ("Wizkid", "Ayodeji Ibrahim Balogun")]


def _index():
    return HashedNames.from_pairs(PAIRS, source="test")


def test_links_in_the_forms_people_write():
    idx = _index()
    assert idx.links("Burna Boy", "Damini Ebunoluwa Ogulu")
    assert idx.links("BURNA BOY", "Damini Ogulu")             # first and last name only
    assert idx.links("Damini Ogulu", "Burna Boy")             # either way round
    assert not idx.links("Burna Boy", "Ayodeji Balogun")


def test_two_word_names_in_either_order():
    assert name_forms("Balogun Ayodeji") == ["balogun ayodeji", "ayodeji balogun"]


def test_round_trip_and_pin():
    idx = _index()
    again = HashedNames._from_bytes(idx.to_bytes())
    assert again.pin() == idx.pin() and len(again) == len(idx)
    assert again.links("Wizkid", "Ayodeji Balogun")


def test_the_file_holds_no_name():
    raw = gzip.decompress(_index().to_bytes()).lower()
    for a, b in PAIRS:
        for word in (a + " " + b).lower().split():
            assert word.encode() not in raw


def test_not_an_index_is_refused():
    with pytest.raises(ValueError, match="not a hashed name index"):
        HashedNames._from_bytes(gzip.compress(b'{"schema": "other"}\n'))


NAME = [{"field": "name", "kind": "name", "weight": 1.0}]
NAME_PHONE = NAME + [{"field": "phone", "kind": "phone", "weight": 1.0}]


def test_reconcile_aliases_proposes_and_holds_for_review():
    a = [{"id": "a1", "name": "Burna Boy"}]
    b = [{"id": "b1", "name": "Damini Ogulu"}, {"id": "b2", "name": "Ayodeji Balogun"}]
    assert reconcile(a, b, NAME, threshold=0.8)["matches"] == []
    out = reconcile(a, b, NAME, threshold=0.8, aliases=_index())
    (edge,) = out["matches"]
    assert (edge["b_id"], edge["decision"]) == ("b1", "review")
    assert edge["alias"] == {"source": "test"}
    assert out["pins"]["aliases"] == _index().pin()


def test_reconcile_aliases_with_another_field_agreeing_matches():
    a = [{"id": "a1", "name": "Burna Boy", "phone": "+2348000000001"}]
    b = [{"id": "b1", "name": "Damini Ogulu", "phone": "+2348000000001"}]
    (edge,) = reconcile(a, b, NAME_PHONE, threshold=0.8, aliases=_index())["matches"]
    assert edge["decision"] == "match"


def test_aliases_needs_an_index():
    with pytest.raises(ValueError, match="name-link index"):
        reconcile([{"id": 1, "name": "x"}], [{"id": 2, "name": "y"}], NAME, aliases={"x": "y"})


def test_bundled_artist_index_loads_and_says_what_it_left_out():
    from arche.identity import bundled_artists

    idx = bundled_artists()
    assert len(idx) > 100_000
    assert idx.manifest["schema"] == "arche.hashed_names.v1"
    assert "male or female" in idx.manifest["rule"]
    assert idx.manifest["left_out"]["no Wikidata item"] > 0
    assert idx.pin().startswith("hnames@sha256:")
    assert bundled_artists() is idx                      # read once
