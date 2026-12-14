# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""US, Australian, South African and UK address shapes beyond a closing postcode.

Town names, states and postcode areas are real; the streets are invented.
"""

from __future__ import annotations

import pytest
from arche.addr import extract_unit, parse_address


def _c(text: str):
    a = parse_address(text)
    assert a is not None, text
    return a.components


@pytest.mark.parametrize(("text", "number", "street"), [
    ("481 Ajala Ct NW, Kennesaw, GA 30144", "481", "Ajala Ct NW"),        # short suffix, direction
    ("10 Ajala Village Circle, Fernandina Beach, FL, 32034", "10", "Ajala Village Circle"),
    ("2455-B W Ajala Rd, Othello, WA 99344", "2455-B", "W Ajala Rd"),     # letter after a hyphen
    ("921 83 Street, Kenosha, WI 53140", "921", "83 Street"),             # a numbered street
    ("17 ajala circuit, fitzgibbon brisbane 4018", "17", "ajala circuit"),  # lowercase
])
def test_us_and_au_road_shapes(text, number, street):
    c = _c(text)
    assert (c.street_number, c.street) == (number, street)


def test_a_dotted_us_state_closes_the_address():
    a = parse_address("660 Ajala Ave, Brooklyn, N.Y., 11216")
    assert a.components.postal_code == "11216"
    assert a.components.region == "NY"
    assert a.country_inferred == "US"


@pytest.mark.parametrize(("text", "suburb", "city", "state", "postcode"), [
    ("63 Ajala Street, Everton Park QLD 4053", None, "Everton Park", "QLD", "4053"),
    ("63 ajala street, everton park brisbane 4053", "everton park", "brisbane", None, "4053"),
])
def test_australian_endings(text, suburb, city, state, postcode):
    c = _c(text)
    assert c.neighborhood == suburb
    assert c.city == city
    assert c.region == state
    assert c.postal_code == postcode


def test_an_australian_state_settles_the_country():
    assert parse_address("63 Ajala Street, Everton Park QLD 4053").country_inferred == "AU"


@pytest.mark.parametrize(("text", "city", "region", "postcode"), [
    ("15 Ajala St, Braamfontein Johannesburg, 2001, South Africa", "Johannesburg", None, "2001"),
    ("52 ajala place, pinelands 7405, za", "pinelands", None, "7405"),
    ("128 Ajala Street, Cape Town, Western Cape, 8005", "Cape Town", "Western Cape", "8005"),
    ("53 ajala crescent, port elizabeth 6001", "port elizabeth", None, "6001"),  # one town, not two
])
def test_south_african_endings(text, city, region, postcode):
    c = _c(text)
    assert c.city == city
    assert c.region == region
    assert c.postal_code == postcode


@pytest.mark.parametrize(("text", "city", "region", "postcode"), [
    ("1 Ajala Dr Liverpool, Merseyside L3 4EN", "Liverpool", "Merseyside", "L3 4EN"),
    ("Ajala Ln, Knutsford, Cheshire East WA16 9EX, UK", "Knutsford", "Cheshire East", "WA16 9EX"),
    ("318 Ajala Street, N1 2XQ London", "London", None, "N1 2XQ"),        # postcode before town
    ("21, Ajala Road SW2 4JE, London", "London", None, "SW2 4JE"),        # postcode after street
])
def test_uk_county_and_postcode_positions(text, city, region, postcode):
    c = _c(text)
    assert c.city == city
    assert c.region == region
    assert c.postal_code == postcode


def test_a_building_name_before_the_numbered_street():
    c = _c("Ajala Court, 4-6 Princes Road, Hull, HU5 2RD")
    assert (c.street_number, c.street, c.city) == ("4-6", "Princes Road", "Hull")


def test_a_postcode_outward_code_is_not_a_unit():
    assert extract_unit("22B Ajala Parade, South Ockendon RM15 5EE") is None
    assert extract_unit("Rm 15, Ajala House") == "Rm 15"


@pytest.mark.parametrize(("text", "number", "street", "postcode"), [
    ("24 Lilac, Irvine 92618", "24", "Lilac", "92618"),
    ("11555 Route 176, Cato NY 13033", "11555", "Route 176", "13033"),
])
def test_a_road_without_a_suffix_on_a_line_closed_by_a_postcode(text, number, street, postcode):
    c = _c(text)
    assert (c.street_number, c.street, c.postal_code) == (number, street, postcode)


def test_the_no_suffix_reading_needs_a_postcode():
    # Without a postcode closing the line, a number and words are not an address.
    a = parse_address("24 Lilac, Irvine")
    assert a is None or a.components.street != "Lilac"


@pytest.mark.parametrize(("text", "unit"), [
    ("123 Main St Apt 456 Oakland CA 94789", "Apt 456"),
    ("444 South 5th St Apt. 3A Brooklyn, N.Y. 11211", "Apt. 3A"),
    ("260 West 39th Street #202, New York NY 10018", "#202"),
    ("30 W 26th St 6th Fl", "6th Fl"),
    ("30 West 26th Street Sixth Floor", "Sixth Floor"),
    ("5850 US Highway 431, STE 1, Albertville, AL 35950", "STE 1"),
])
def test_us_units(text, unit):
    assert extract_unit(text) == unit


def test_a_unit_after_the_street_is_not_the_town():
    c = _c("123 Main St Apt 456 Oakland CA 94789")
    assert (c.unit, c.city, c.region) == ("Apt 456", "Oakland", "CA")


@pytest.mark.parametrize(("text", "city", "region"), [
    ("Canal Rd, Deltona FL", "Deltona", "FL"),
    ("103 BEAL PKWY SE, FT WALTON BEACH, FL", "FT WALTON BEACH", "FL"),
    ("4411 Stone Way, Seattle, King County, WA 98103", "Seattle", "WA"),  # state, not county
])
def test_a_us_state_without_a_zip_or_after_a_county(text, city, region):
    c = _c(text)
    assert (c.city, c.region) == (city, region)


def test_a_lowercase_or_word_is_not_a_state():
    c = _c("12 Ajala Road, Ikeja or")
    assert c.region is None


def test_a_us_po_box_reads_its_ending():
    c = _c("PO Box 1, Seattle, WA 98103")
    assert (c.city, c.region, c.postal_code) == ("Seattle", "WA", "98103")


@pytest.mark.parametrize(("text", "street"), [
    ("5850 US Highway 431, Albertville, AL 35950", "US Highway 431"),
    ("2513 State Route 30, Mayfield NY 12117", "State Route 30"),
    ("1041 US-302, Barre VT 05641", "US-302"),
])
def test_numbered_highways(text, street):
    assert _c(text).street == street


@pytest.mark.parametrize("text", ["3/12 Ajala Street, Everton Park QLD 4053",
                                  "3/12 ajala street, everton park brisbane 4053"])
def test_an_australian_unit_before_a_slash(text):
    c = _c(text)
    assert (c.unit, c.street_number, c.country) == ("3", "12", "AU")


def test_a_number_pair_elsewhere_stays_a_pair():
    c = _c("213/215 Ajala Road, Ikeja, Lagos")
    assert (c.unit, c.street_number) == (None, "213/215")
