"""The US state-breach baseline and GHANA-DPA v0.2. All values are invented."""

import re
import warnings

import pytest
from arche.policy import list_available_statutes, load_statute, statute_for
from arche.workflow import Pipeline

# ── US-STATE-BREACH ─────────────────────────────────────────────────────────

ELEMENTS = [
    "PII-2-SSN", "PII-2-DRIVERS_LICENCE", "PII-2-NATIONAL_ID", "PII-5-BANK_ACCOUNT",
    "PII-5-CARD", "PII-8-PASSWORD", "PII-8-LOGIN", "PII-2-PASSPORT", "PII-2-ITIN",
    "PII-2-TIN", "PII-6-HEALTH", "PII-2-MRN", "PII-2-HEALTH_PLAN_ID", "PII-6-BIOMETRIC",
    "PII-7-FINGERPRINT_REF", "PII-7-FACE_TEMPLATE",
]


@pytest.fixture(scope="module")
def breach():
    return load_statute("US-STATE-BREACH")


def test_the_breach_pack_ships_and_is_offered_for_us(breach):
    assert "US-STATE-BREACH" in list_available_statutes()
    assert breach.jurisdiction == "US"
    assert breach.review_status == "self-reviewed"
    choice = statute_for("US")
    assert not choice.available
    assert choice.alternatives == ("HIPAA-SAFE-HARBOR", "US-STATE-BREACH", "BASELINE")


@pytest.mark.parametrize("category", ELEMENTS)
def test_every_data_element_is_masked_or_dropped_and_cites_a_state(breach, category):
    action, reference, _ = breach.action_for(category)
    assert action in ("mask", "drop")
    assert "§" in reference


def test_the_name_alone_is_tokenized_and_cites_no_statute(breach):
    action, reference, _ = breach.action_for("PII-1-NAME")
    assert action == "tokenize"
    assert "§" not in reference


def test_an_unmapped_category_says_it_is_not_law(breach):
    action, reference, _ = breach.action_for("PII-9-UNMAPPED")
    assert action == "mask"
    assert "not law" in reference


def test_the_window_is_the_shortest_fixed_deadline(breach):
    assert breach.breach_notification_window_hours == 30 * 24


def test_a_us_record_loses_its_ssn_and_card_under_the_breach_pack():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pipe = Pipeline(jurisdiction="US", statute="US-STATE-BREACH", backend="basic")
    result = pipe.process("Patient SSN 123-45-6789, card 4111 1111 1111 1111.")
    assert "123-45-6789" not in result.redacted_text
    assert "4111 1111 1111 1111" not in result.redacted_text
    actions = {o.category: o.action for o in result.policy_outcomes}
    assert actions.get("PII-2-SSN") == "mask"


# ── GHANA-DPA v0.2 ──────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def ghana():
    return load_statute("GHANA-DPA")


def test_ghana_v02_cites_the_special_data_section_not_consent(ghana):
    assert ghana.version == "v0.2"
    for category in ("PII-6-HEALTH", "PII-6-RELIGION", "PII-6-RACE", "PII-6-TRADE_UNION",
                     "PII-6-POLITICAL_AFFILIATION", "PII-6-CRIMINAL_RECORD"):
        _, reference, _ = ghana.action_for(category)
        assert "s.37" in reference, category


def test_ghana_sets_no_breach_hours_and_no_transfer_section(ghana):
    # s.31: "as soon as reasonably practicable"; the Act has no transfer section.
    assert ghana.breach_notification_window_hours is None
    assert ghana.cross_border_transfer["permitted_basis"] == []
    assert "no cross-border transfer section" in ghana.cross_border_transfer["notes"]


def test_every_ghana_reference_names_a_section(ghana):
    for category, mapping in ghana.policy_mappings.items():
        assert re.search(r"s\.\d+", mapping["statute_reference"]), category


def test_ghana_drops_a_card_and_retains_a_company_number(ghana):
    assert ghana.action_for("PII-5-CARD")[0] == "drop"
    assert ghana.action_for("PII-2-RC")[0] == "retain"
