# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0
"""A P.O. box has a field of its own, and an address keeps every landmark.

A box used to land in ``plot``, so it read as a house number, and beside a
street it was dropped. Only the first landmark was kept. Every address here is
invented.
"""

from __future__ import annotations

import time

import pytest
from arche.addr import AddressComponents, parse_address, parse_addresses, parse_locality
from arche.resolve._matcher import compare_addresses


@pytest.mark.parametrize(("text", "box", "city", "code"), [
    ("PO Box 991, Boise, ID 83702", "PO Box 991", "Boise", "83702"),
    ("P.O. BOX 55, KUMASI", "P.O. BOX 55", "KUMASI", None),
    ("P. O. Box CT 1234, Cantonments, Accra", "P. O. Box CT 1234", "Accra", None),
    ("PMB 5021, Ibadan", "PMB 5021", "Ibadan", None),
    ("P.M.B. 12, Kaduna", "P.M.B. 12", "Kaduna", None),
    ("Private Bag X9, Bellville, 7535", "Private Bag X9", "Bellville", "7535"),
    # Kenya writes the postcode after the box.
    ("P.O. Box 991-00100, Nairobi", "P.O. Box 991", "Nairobi", "00100"),
    ("P.O. Box 991 - 00100 Nairobi, Kenya", "P.O. Box 991", "Nairobi", "00100"),
])
def test_a_box_is_not_a_house_number(text, box, city, code):
    c = parse_address(text).components
    assert (c.po_box, c.city, c.postal_code) == (box, city, code)
    assert c.plot is None and c.street_number is None


@pytest.mark.parametrize("text", [
    "12 Ajala Road, P.O. Box 55, Ikeja, Lagos",
    "P.O. Box 55, 12 Ajala Road, Ikeja, Lagos",
])
def test_a_box_beside_a_street_is_kept_with_it(text):
    c = parse_address(text).components
    assert (c.po_box, c.street_number, c.street) == ("P.O. Box 55", "12", "Ajala Road")
    assert (c.neighborhood, c.city) == ("Ikeja", "Lagos")


def test_a_box_before_the_street_gives_its_postcode():
    c = parse_address("P.O. Box 991-00100, 12 Moi Avenue, Nairobi").components
    assert (c.po_box, c.street_number, c.postal_code) == ("P.O. Box 991", "12", "00100")


def test_a_lettered_box_is_not_a_landmark():
    c = parse_address("12 Ajala Road, P.O. Box CT 55, Osu, Accra").components
    assert c.po_box == "P.O. Box CT 55" and c.anchor is None


@pytest.mark.parametrize("text", ["see inbox 5 today", "mailbox 12, Lagos"])
def test_the_end_of_a_word_is_not_a_box(text):
    assert all(a.components.po_box is None for a in parse_addresses(text))


def test_every_landmark_is_kept_in_order():
    c = parse_address(
        "Plot 12, Akintan Crescent, off Unity Road, opposite the old cinema, Ikeja, Lagos"
    ).components
    assert c.anchor == "off Unity Road"
    assert c.anchors == ("off Unity Road", "opposite the old cinema")
    assert (c.neighborhood, c.city) == ("Ikeja", "Lagos")


def test_a_landmark_named_twice_is_kept_once_where_it_came_first():
    c = parse_address(
        "12 Ajala Road, near Obodo Market, behind Sample Bank, near Obodo Market, Kano").components
    assert c.anchors == ("near Obodo Market", "behind Sample Bank")


def test_landmarks_with_no_street_are_one_address():
    found = parse_addresses(
        "behind the Total filling station, opposite the central mosque, Madina, Accra")
    assert len(found) == 1
    assert found[0].components.anchors == (
        "behind the Total filling station", "opposite the central mosque")
    assert found[0].components.city == "Accra"


def test_landmarks_before_and_after_the_street():
    c = parse_address("opposite the old cinema, 12 Ajala Road, off Unity Road, Lagos").components
    assert (c.street_number, c.street) == ("12", "Ajala Road")
    assert c.anchors == ("opposite the old cinema", "off Unity Road")


def test_a_landmark_between_the_places_is_not_a_place():
    c = parse_address("opposite Sample School, Unity Estate, behind Obodo Hotel, Osogbo").components
    assert c.anchors == ("opposite Sample School", "behind Obodo Hotel")
    assert c.city == "Osogbo"


@pytest.mark.parametrize("text", [
    "12 AJALA ROAD, NEAR OBODO MARKET, BEHIND SAMPLE BANK, KANO",
    "12 ajala road, near obodo market, behind sample bank, kano",
])
def test_one_case_text_keeps_its_own_letters(text):
    c = parse_address(text).components
    assert [a.casefold() for a in c.anchors] == ["near obodo market", "behind sample bank"]
    assert all(a in text for a in c.anchors)


def test_a_road_named_after_a_hospital_is_the_road():
    c = parse_address("Along Hospital Road, near Obodo Market").components
    assert c.street == "Hospital Road"


def test_no_landmark_gives_no_landmarks():
    assert AddressComponents().anchors == ()
    assert parse_locality("Osu, Accra").anchors == ()


def test_boxes_still_decide_a_box_address():
    same = compare_addresses("P.O. Box 55, Kumasi", "P.O. Box 55, Kumasi")
    other = compare_addresses("P.O. Box 55, Kumasi", "P.O. Box 77, Kumasi")
    assert same == 1.0 and other < 0.7
    parsed = parse_address("P.O. Box 55, Kumasi").components
    assert compare_addresses(parsed, "P.O. Box 77, Kumasi") < 0.7


def test_a_box_beside_a_street_does_not_move_a_match():
    plain = compare_addresses("12 Ajala Road, Ikeja, Lagos", "12 Ajala Road, Ikeja, Lagos")
    boxed = compare_addresses("12 Ajala Road, P.O. Box 55, Ikeja, Lagos",
                              "12 Ajala Road, Ikeja, Lagos")
    assert boxed == plain


@pytest.mark.parametrize("unit", [
    "behind Obodo Mosque, ", "P.O. Box 55, ", "near ", "P.O. Box ", "Behind Obodo ",
    "opposite Obodo Kanyiri Ajala ", "P.O. Box 55, 12 Ajala Road. ",
    "12 Ajala Road, off Unity Road, ",
])
def test_long_text_costs_no_more_per_letter(unit):
    def cost(n):
        text = (unit * (n // len(unit) + 1))[:n]
        t = time.process_time()
        parse_addresses(text)
        return time.process_time() - t
    cost(2_000)
    small, large = min(cost(10_000) for _ in range(3)), cost(40_000)
    assert large < max(1.0, small * 10)
