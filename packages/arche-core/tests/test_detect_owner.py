# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0
"""Whose detail is it, and the kinds of detail that had no rule. Every text here is invented."""

from __future__ import annotations

import pytest
from arche import Pipeline
from arche.detect.owner import is_role_mailbox
from arche.policy import list_available_statutes, load_statute
from arche.protect import deidentify


def masked(text: str, country: str = "GB") -> str:
    return deidentify(text, jurisdiction=country, backend="basic").text


def kinds(text: str, country: str = "GB") -> dict[str, str]:
    return {d.text: d.category for d in Pipeline(jurisdiction=country).process(text).detections}


@pytest.mark.parametrize(
    ("address", "role"),
    [
        ("accounts@firm.example", True),
        ("front.desk@firm.example", True),
        ("customer-care@firm.example", True),
        ("accounts_payable@firm.example", True),
        ("grace@firm.example", False),
        ("grace.accounts@firm.example", False),
        ("info.kemi@firm.example", False),
        ("t.mokoena@firm.example", False),
    ],
)
def test_a_role_mailbox_names_only_functions(address, role):
    assert is_role_mailbox(address) is role


def test_a_shared_mailbox_stays_and_a_persons_goes():
    out = masked("Write to accounts@firm.example or ngozi.eze@firm.example.")
    assert "accounts@firm.example" in out and "ngozi.eze" not in out


@pytest.mark.parametrize(
    ("text", "number", "stays"),
    [
        ("Call the switchboard on 0161 496 0000.", "0161 496 0000", True),
        ("Reception: 0161 496 0000", "0161 496 0000", True),
        ("Don't use the switchboard, her direct line is 0161 496 0001.", "0161 496 0001", False),
        ("Reception will pass you to Grace Obi on 0161 496 0002.", "0161 496 0002", False),
        ("Ring me on 0161 496 0003.", "0161 496 0003", False),
        ("Questions: office@school.example or 0161 496 0004", "0161 496 0004", True),
    ],
)
def test_a_switchboard_stays_and_a_direct_line_goes(text, number, stays):
    assert (number in masked(text)) is stays


@pytest.mark.parametrize(
    ("country", "text", "number", "stays"),
    [
        ("KE", "Umoja Traders Ltd, KRA PIN P051234567Q", "P051234567Q", True),
        ("KE", "Wanjiru Njeri, KRA PIN A004567891K", "A004567891K", False),
        ("GH", "Volta Foods Ltd, TIN C0001234567", "C0001234567", True),
        ("GH", "Ama Boateng, TIN P0001234567", "P0001234567", False),
        ("GH", "Adjoa Boateng trading as Adjoa's Kitchen, TIN C0001234567", "C0001234567", False),
    ],
)
def test_a_companys_number_stays_and_a_persons_or_sole_traders_goes(country, text, number, stays):
    assert (number in masked(text, country)) is stays


def test_every_pack_that_keeps_org_contacts_says_why():
    for name in list_available_statutes():
        action, citation, rationale = load_statute(name).action_for("PII-3-ORG_CONTACT")
        if name == "HIPAA-SAFE-HARBOR":
            assert action == "mask"  # an employer's details are on the Safe Harbor list
        else:
            assert action == "retain" and citation and rationale, name


def test_the_change_is_recorded_on_the_detection():
    d = next(d for d in Pipeline(jurisdiction="GB").process("Mail hr@firm.example").detections)
    assert d.category == "PII-3-ORG_CONTACT"
    assert (
        d.metadata["owner"] == "organisation"
        and d.metadata["was"] == "PII-3-EMAIL"
        and d.metadata["why"]
    )


@pytest.mark.parametrize(
    ("country", "text", "left"),
    [
        (
            "US",
            "Mailing address 18 Birch Hollow Rd, Apt 4, Dayton, OH 45402",
            ("Apt", "Dayton", "45402"),
        ),
        ("GB", "Property: 9 Weaver's Yard, Leeds LS6 3QT", ("Weaver", "Leeds", "LS6")),
        ("ZA", "She stays at 21 Acacia Street, Linden, Johannesburg 2195", ("Linden", "2195")),
    ],
)
def test_an_address_is_hidden_to_its_end(country, text, left):
    out = masked(text, country)
    assert not [w for w in left if w in out], out


def test_a_road_or_court_with_no_door_is_a_place():
    assert "Mombasa Road" in masked("The truck left the Mombasa Road warehouse.", "KE")
    assert "County Court" in masked("Listed at Norwich County Court on Monday.")


@pytest.mark.parametrize(
    ("country", "text", "plate", "stays"),
    [
        ("NG", "He drives a red Golf, GGE 731 AA.", "GGE 731 AA", False),
        ("KE", "His Vitz KCR 905M was stolen.", "KCR 905M", False),
        ("US", "Her car (plate 14-B729) was hit.", "14-B729", False),
        ("KE", "Company van KDG 417P is due for service.", "KDG 417P", True),
        (
            "NG",
            "Fleet truck LND 482 XG. A private Corolla, KJA 609 DB, blocked it.",
            "LND 482 XG",
            True,
        ),
        (
            "NG",
            "Fleet truck LND 482 XG. A private Corolla, KJA 609 DB, blocked it.",
            "KJA 609 DB",
            False,
        ),
    ],
)
def test_a_private_plate_goes_and_a_fleet_plate_stays(country, text, plate, stays):
    assert (plate in masked(text, country)) is stays


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("The wifi password is Plum!Tree9", "Plum!Tree9"),
        ("Password: hunter_22", "hunter_22"),
        ("He reset the password, the old one was Lagos#118.", "Lagos#118"),
        ("Username kemi_a91 is locked", "kemi_a91"),
        ("Card on file, CVV 607", "607"),
    ],
)
def test_credentials_go(text, secret):
    assert secret not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "The password is wrong again.",
        "My login is not working.",
        "Forgot password? Visit the help page.",
    ],
)
def test_talk_about_passwords_is_not_a_password(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("country", "text", "name"),
    [
        ("ZA", "Sawubona Zanele, ngicela usizo.", "Zanele"),
        ("GB", "The parcel came.\nThanks, Oyindrila", "Oyindrila"),
        ("GB", "My sister Quenby will collect it.", "Quenby"),
        ("KE", "Niko na rafiki yangu Shiko.", "Shiko"),
        ("US", "Tenant: L. Haverbrook", "Haverbrook"),
    ],
)
def test_a_name_is_found_by_where_it_stands(country, text, name):
    assert name not in masked(text, country)


@pytest.mark.parametrize(
    "text", ["Hi Team, the order is in.", "Dear Customer Care, please help.", "Thanks, Support"]
)
def test_a_greeting_to_no_one_in_particular_is_left(text):
    assert masked(text) == text


def test_a_name_found_once_is_hidden_everywhere():
    out = masked("Ngingumama kaSibusiso Ngcobo. USibusiso uyagula.", "ZA")
    assert "Sibusiso" not in out


def test_a_repeated_name_is_not_taken_from_a_companys_name():
    assert "Okonkwo Ltd" in masked("Dr Okonkwo called. Invoice Okonkwo Ltd for it.", "NG")


def test_birth_dates_under_a_csv_heading():
    out = masked(
        "name,dob,region\nAma Mensah,1994-08-30,Ashanti\nKofi Owusu,1987-01-12,Volta", "GH"
    )
    assert "1994-08-30" not in out and "1987-01-12" not in out
    assert "2026-11-02" in masked("item,ordered,qty\nchairs,2026-11-02,4", "GH")


@pytest.mark.parametrize(
    ("country", "text", "hidden"),
    [
        ("KE", "Naishi Likoni karibu na msikiti, nyumba ya kijani.", "msikiti"),
        ("NG", "Address: No 5 Odo Lane off Marina, blue gate", "Odo Lane"),
        ("GH", "Meet me at home, GA-183-8164.", "GA-183-8164"),
        ("GH", "Drop it at 6.71234, -1.61234, my house.", "6.71234"),
        ("GB", "Old address: 5 Priory Cottages, Abbey Road, Newport NP20 4QD", "Priory"),
    ],
)
def test_a_home_given_in_words_is_an_address(country, text, hidden):
    assert hidden not in masked(text, country)


def test_living_in_a_city_is_not_an_address():
    assert "Kisumu" in masked("She lives in Kisumu.", "KE")


def test_a_traders_own_name_hides_the_business_name():
    out = masked("Amaka Obi trading as Obi Tyres & Alignment, BN 2233445", "NG")
    assert "Tyres" not in out and "2233445" not in out


def test_a_company_is_not_a_persons_name():
    assert "Savannah Couriers Ltd" in masked("KDE 915H,Savannah Couriers Ltd,company", "KE")


def test_names_under_a_csv_heading():
    out = masked("account,customer,area\n77004,R Okonedo-Smythe,BN2\n77005,Pat Quibell,BN3", "GB")
    assert "Okonedo" not in out and "Quibell" not in out


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("her venmo is @tanya-pdx", "@tanya-pdx"),
        ("login,sess_9fK2vLq80TzR", "sess_9fK2vLq80TzR"),
        ("My username na big_chidon77", "big_chidon77"),
    ],
)
def test_handles_tokens_and_pidgin_logins(text, secret):
    assert secret not in masked(text)


def test_weekday_names_and_weekdays():
    assert "Sunday" not in masked("Na Sunday Okafor for night shift.", "NG")
    assert "Sunday" in masked("She works on Sunday Okafor said.", "NG")


def test_weak_words_keep_a_mobile_masked():
    """A mobile called "the clinic" may be one nurse's; a landline is the clinic's."""
    assert "08031234567" not in masked("Call the clinic on 08031234567.", "NG")
    assert "0161 496 0000" in masked("Call the clinic on 0161 496 0000.")
    assert "0799 120 634" not in masked("Nimeacha kwa desk, number yake ni 0799 120 634.", "KE")


def test_an_ein_is_kept_only_when_the_text_says_it_is_the_employers():
    assert "46-3180925" in masked("Our EIN is 46-3180925.", "US")
    assert "12-3456789" not in masked("practice EIN 12-3456789", "US")


@pytest.mark.parametrize(
    ("country", "text", "hidden"),
    [
        ("GB", "passport 561 208 847, British", "561 208 847"),
        ("ZA", "die kaart nommer is 5221 0048 7716 3905", "5221 0048"),
        ("US", "Gate code 4471#, leave at side door", "4471#"),
        ("NG", "the app shows session a91f-77c0-bd2e expired", "a91f-77c0"),
        ("NG", "find him at t.me/dayocooks22", "dayocooks22"),
        ("US", "id,user,zip\n1,brisketking77,37013\n2,smokyjo_9,37014", "brisketking77"),
    ],
)
def test_labelled_details_with_gaps_or_mistyped_digits(country, text, hidden):
    assert hidden not in masked(text, country)


@pytest.mark.parametrize(
    ("country", "text", "name"),
    [
        ("ZA", "ubone uthisha uNkk Cele.", "Cele"),
        ("ZA", "Mzali, u-Ayanda Mthiyane akaphasanga.", "Ayanda"),
        ("ZA", "Yebo S'bu, kunjani?", "S'bu"),
        ("GH", "Cover will be her deputy, Selorm.", "Selorm"),
    ],
)
def test_names_after_titles_prefixes_and_roles(country, text, name):
    assert name not in masked(text, country)


def test_a_companys_address_stays_and_its_customers_goes():
    assert "88 Foundry Road" in masked(
        "Pallets from Umbono Steel (Pty) Ltd, 88 Foundry Road, Germiston.", "ZA"
    )
    assert "88 Foundry Road" not in masked(
        "From Umbono Steel (Pty) Ltd to Zodwa Nkosi, 88 Foundry Road, Germiston.", "ZA"
    )


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("KE", "shipped with firmware 10.2.14.7"),
        ("NG", "She moved from Minna to Bida."),
        ("GB", "Fault line 0161 496 0000."),
        ("US", "File with clerk@court.example"),
    ],
)
def test_versions_cities_and_service_lines_are_left(country, text):
    assert masked(text, country) == text


def test_a_person_named_first_owns_the_road_and_the_number():
    out = masked("Amina Abdullahi, KRA PIN P246641220F, Moi Avenue, Nairobi.", "KE")
    assert "P246641220F" not in out and "Moi Avenue" not in out


def test_a_password_with_no_is():
    assert "G6gFXY5KtF" not in masked("Temporary password G6gFXY5KtF.")
