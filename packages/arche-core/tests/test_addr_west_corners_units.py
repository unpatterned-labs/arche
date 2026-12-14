# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0
"""Corners, road endings, letter units and numbers after the street. Invented addresses."""

from __future__ import annotations

import pytest
from arche.addr import parse_address, parse_locality


def _c(text):
    a = parse_address(text)
    assert a is not None, text
    return a.components


@pytest.mark.parametrize("text,street", [
    ("Cnr Ajala & Obodo Streets, Temanu, 7001", "Cnr Ajala & Obodo Streets"),
    ("cnr Kanyiri Road & 2nd Avenue, Temanu, 7001", "cnr Kanyiri Road & 2nd Avenue"),
    ("c/o Ajala Avenue& Obodo Road, Temanu, 7001", "c/o Ajala Avenue& Obodo Road"),
    ("Corner Ajala and Obodo Road, Temanu", "Corner Ajala and Obodo Road"),
])
def test_corner_is_one_road(text, street):
    assert _c(text).street == street


@pytest.mark.parametrize("text,street", [
    ("4100 Highway 12 S, Temanu, MS 38700", "Highway 12 S"),
    ("77 US Highway 40 W, Temanu, NC 28500", "US Highway 40 W"),
    ("1200 Ajala Street Ext, Temanu, WV 26100", "Ajala Street Ext"),
])
def test_road_ending_stays_in_the_road(text, street):
    c = _c(text)
    assert c.street == street
    assert c.neighborhood is None and c.area is None


def test_direction_then_unit():
    c = _c("915 Ajala Way N STE B, Temanu, WA 98000")
    assert (c.street, c.unit, c.city) == ("Ajala Way N", "STE B", "Temanu")


def test_letter_unit_after_comma():
    c = _c("32 Obodo Dr, Suite A, Temanu, KY 41000")
    assert (c.unit, c.city, c.neighborhood) == ("Suite A", "Temanu", None)


def test_au_short_unit_word():
    c = _c("U 3 120 Ajala Rd, Temanu SA 5000")
    assert (c.unit, c.street_number, c.street) == ("U 3", "120", "Ajala Rd")


def test_number_after_street():
    c = _c("Ajala Street 7, Kanyiri, Temanu, 6970")
    got = (c.street_number, c.street, c.city, c.postal_code)
    assert got == ("7", "Ajala Street", "Temanu", "6970")


def test_number_before_street_wins():
    c = _c("12 Ajala Street 7, Temanu")
    assert c.street_number == "12"


def test_saint_town_is_not_a_road():
    c = _c("Ajala Road, St. Temanu, PL26 6AA")
    assert c.city in ("St Temanu", "St. Temanu")


def test_postcode_in_its_own_part():
    c = parse_locality("Kanyiri Farm, Temanu, 6845")
    assert c is not None and (c.city, c.postal_code) == ("Temanu", "6845")
