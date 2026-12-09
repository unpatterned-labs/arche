# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""`differing_words`: two organisation names that each say something the other doesn't.

Shapes from a Nigerian report's organisations against federal buyers (8 Dec 2026),
plus invented register names.
"""

from __future__ import annotations

import pytest
from arche.resolve import reconcile
from arche.resolve._name_markers import compare_differing_words, differing_words_pin


def _decide(a: str, b: str) -> str | None:
    out = reconcile([{"id": "a", "name": a}], [{"id": "b", "name": b}],
                    entity="legal_entity", id_field="id")
    return out["matches"][0]["decision"] if out["matches"] else None


@pytest.mark.parametrize(("a", "b"), [
    ("Federal Ministry of Health", "FEDERAL MINISTRY OF AGRICULTURE"),
    ("Federal Ministry of Power", "Federal Ministry of Health"),
    ("Harbourline Care Services Ltd", "HARBOURLINE BUILDING SUPPLIES LIMITED"),
])
def test_a_word_of_its_own_on_each_side_refutes(a, b):
    assert compare_differing_words(a, b) == 0.0


@pytest.mark.parametrize(("a", "b"), [
    ("Federal Ministry of Health", "FEDERAL MINISTRY OF HEALTH"),        # same words
    ("Kestrel Dental", "KESTREL DENTAL CARE LIMITED"),                   # one side only leaves words out
    ("Acme Trading Nig. Ltd", "ACME TRADING NIGERIA LIMITED"),           # abbreviation, country word
    ("Kalahaddi Ventures Ltd", "KALAHADI VENTURES LIMITED"),             # one word spelt two ways
    ("Northgate Intl Ltd", "NORTHGATE INTERNATIONAL LIMITED"),           # abbreviation
    ("Pine & Oak Health Ltd", "PINE AND OAK HEALTHCARE LIMITED"),        # joining word, containment
    ("Birds Eye UK Ltd", "BIRDS EYE IRELAND LIMITED"),                   # countries: `country` judges these
    ("Spring Park 1 Ltd", "SPRING PARK 2 LIMITED"),                      # codes: `designator` judges these
    ("The Health Shop", "Health Shop Limited"),                          # joining word and legal form
])
def test_silent_when_nothing_of_its_own_on_both_sides(a, b):
    assert compare_differing_words(a, b) is None


def test_never_returns_agreement():
    assert compare_differing_words("Dangote Cement Plc", "DANGOTE CEMENT PLC") is None


class TestInThePack:
    def test_ministries_one_word_apart_are_held(self):
        assert _decide("Federal Ministry of Health", "FEDERAL MINISTRY OF AGRICULTURE") == "review"
        assert _decide("Federal Ministry of Power", "Federal Ministry of Health") == "review"

    def test_true_pairs_still_match(self):
        assert _decide("Federal Ministry of Health", "FEDERAL MINISTRY OF HEALTH") == "match"
        assert _decide("Acme Trading Nig. Ltd", "ACME TRADING NIGERIA LIMITED") == "match"

    def test_receipt_names_the_vocabulary(self):
        out = reconcile([{"id": "a", "name": "Federal Ministry of Health"}],
                        [{"id": "b", "name": "FEDERAL MINISTRY OF HEALTH"}],
                        entity="legal_entity", id_field="id")
        assert out["pins"]["data_assets"]["differing_words"] == differing_words_pin()
