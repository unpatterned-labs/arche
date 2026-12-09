"""South Africa: the CIPC company number, one tax-reference rule and legal forms (Z4),
and landlines (Z5).

All numbers are invented.
"""

import pytest
from arche.detect._africa.ids import detect_african_ids
from arche.detect._africa.phones import normalize_phone, parse_african_phone
from arche.detect.phones import detect_phones
from arche.detect.za.ids import _validate_za_tax_ref, detect_south_african_ids
from arche.jurisdictions.south_africa import validate_tax_number
from arche.resolve._legal_form import compare_legal_form_names, extract_legal_form
from arche.workflow import Pipeline

# ── Z4: the CIPC company number ─────────────────────────────────────────────


@pytest.mark.parametrize("text, number, entity_type", [
    ("Acme (Pty) Ltd, reg. no. 2015/123456/07, Sandton", "2015/123456/07", "private_company"),
    ("Ubuntu Care NPC (2019/654321/08)", "2019/654321/08", "non_profit_company"),
    ("Mzansi Traders CC, CK1998/012345/23", "CK1998/012345/23", "close_corporation"),
])
def test_a_company_number_is_a_company_registration(text, number, entity_type):
    found = [i for i in detect_south_african_ids(text) if i.id_type == "RC"]
    assert [i.text for i in found] == [number]
    assert found[0].metadata["entity_type"] == entity_type
    assert [i.text for i in detect_african_ids(text) if i.id_type == "RC"] == [number]


def test_an_unknown_enterprise_type_is_kept_without_a_name():
    found = detect_south_african_ids("Reg 2011/223344/99")
    assert [i.text for i in found] == ["2011/223344/99"]
    assert "entity_type" not in found[0].metadata


@pytest.mark.parametrize("text", [
    "Invoice dated 2024/05/01",  # a date
    "Ref 2024/123456/7",  # one digit at the end
    "Batch 1850/123456/07",  # no company was registered in 1850
    "Path 2015/123456/07/2",  # part of a longer path
])
def test_a_look_alike_is_not_a_company_number(text):
    assert not [i for i in detect_south_african_ids(text) if i.id_type == "RC"]


def test_popia_retains_a_company_number_and_names_the_juristic_person():
    result = Pipeline(jurisdiction="ZA").process("Supplier: Acme (Pty) Ltd, 2015/123456/07.")
    rc = [d for d in result.detections if d.category == "PII-2-RC"]
    assert len(rc) == 1
    outcome = next(o for o in result.policy_outcomes if o.category == "PII-2-RC")
    assert outcome.action == "retain"
    assert "juristic" in rc[0].regulatory_citation
    assert "2015/123456/07" in result.redacted_text


# ── Z4: one tax-reference rule ──────────────────────────────────────────────


@pytest.mark.parametrize("value", [
    "0123456789", "1234567890", "9876543210", "4123456789", "512345678", "01234567890",
])
def test_the_jurisdiction_and_the_detector_agree_on_a_tax_reference(value):
    assert validate_tax_number(value).is_valid == _validate_za_tax_ref(value)[0]


def test_a_tax_reference_cannot_start_with_4_to_8():
    assert not validate_tax_number("4123456789").is_valid
    assert validate_tax_number("9123-456-789").is_valid


# ── Z4: legal forms ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("name, form", [
    ("Eskom Holdings SOC Ltd", "SOC_LTD"),
    ("Ubuntu Care NPC", "NPC"),
    ("Mpho Logistics (RF) NPC", "NPC"),
    ("Mzansi Traders CC", "CC"),
    ("Mzansi Traders Close Corporation", "CC"),
    ("Dlamini & Naidoo Inc", "INC"),
    ("Grace Fellowship Incorporated Trustees", "INC_TRUSTEES"),
    ("Karfi Agro Co-operative Soc.", None),  # "Soc." is a society, not a state-owned company
])
def test_za_legal_forms_are_read(name, form):
    assert extract_legal_form(name) == form


def test_za_forms_that_one_company_can_carry_do_not_refute():
    assert compare_legal_form_names("Acme Pty Ltd", "Acme (Pty) Ltd") is None
    assert compare_legal_form_names("Eskom Holdings SOC Ltd", "Eskom Holdings Limited") == 0.5
    assert compare_legal_form_names("Mzansi Traders CC", "Mzansi Traders (Pty) Ltd") == 0.5
    assert compare_legal_form_names("Ubuntu Care NPC", "Ubuntu Care (Pty) Ltd") == 0.0


# ── Z5: landlines ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("text, e164", [
    ("Call the office on 011 234 5678.", "+27112345678"),
    ("Cape Town branch: 021-555-0198", "+27215550198"),
    ("Durban (031) 555 0123", "+27315550123"),
])
def test_a_za_landline_is_a_phone_when_the_text_is_south_african(text, e164):
    found = detect_phones(text, default_country="ZA")
    assert [d.metadata["international"] for d in found] == [e164]
    assert found[0].metadata["line_type"] == "fixed_line"


def test_a_written_country_code_is_enough_anywhere():
    found = detect_phones("Ring +27 21 555 0198 today", default_country="NG")
    found = [(d.metadata["country"], d.metadata["line_type"]) for d in found]
    assert found == [("ZA", "fixed_line")]


def test_a_mobile_is_still_a_mobile():
    found = detect_phones("Mobile 082 555 1234", default_country="ZA")
    assert found[0].metadata["line_type"] == "mobile"


def test_a_bare_landline_shape_is_not_read_as_za_without_the_country():
    hits = parse_african_phone("Order 0312345678 shipped", default_country="KE")
    assert not [h for h in hits if h["country"] == "ZA"]


def test_a_number_after_a_tax_label_is_not_a_phone():
    assert detect_phones("SARS tax number: 0123456789", default_country="ZA") == []


def test_normalize_phone_reads_a_za_landline():
    assert normalize_phone("012 345 6789", default_country="ZA") == "+27123456789"


def test_landline_detection_stays_linear():
    import time

    text = "Tel 011 234 5678, " * 1200  # about 20,000 characters
    t0 = time.perf_counter()
    detect_phones(text, default_country="ZA")
    assert time.perf_counter() - t0 < 2.0
