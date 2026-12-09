# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""`expand_acronyms`: a name wholly a known acronym becomes the full name, before matching."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from arche.resolve import acronyms_pin, expand_acronyms, reconcile

DATA = Path(__file__).resolve().parents[1] / "src" / "arche" / "resolve" / "_data" / "acronyms"


def _one(name: str, **kw) -> dict:
    return expand_acronyms([{"id": 1, "name": name}], **kw)[0]


class TestExpands:
    def test_a_national_acronym(self):
        out = _one("NPHCDA", country="NG")
        assert out["name"] == "National Primary Health Care Development Agency"
        assert out["name_as_written"] == "NPHCDA"
        assert out["acronym"]["expanded"] is True
        assert out["acronym"]["scope"] == "ng"

    def test_an_international_body_with_no_country(self):
        assert _one("WHO")["name"] == "World Health Organization"

    def test_the_global_table_still_applies_when_a_country_is_named(self):
        assert _one("UNICEF", country="NG")["name"] == "United Nations Children's Fund"

    def test_written_as_the_body_writes_it_or_in_capitals(self):
        assert _one("AfDB")["name"] == "African Development Bank"
        assert _one("AFDB")["name"] == "African Development Bank"

    def test_dots_are_ignored(self):
        nerc = "Nigerian Electricity Regulatory Commission"
        assert _one("N.E.R.C.", country="NG")["name"] == nerc

    def test_a_renamed_body_gets_its_current_name(self):
        assert _one("FMoH", country="NG")["name"] == "Federal Ministry of Health and Social Welfare"
        assert _one("FMOH&SW", country="NG")["name"] == _one("FMoH", country="NG")["name"]
        assert _one("FIRS", country="NG")["name"] == "Nigeria Revenue Service"

    def test_a_records_own_country_adds_its_table(self):
        out = expand_acronyms([{"id": 1, "name": "NPHCDA", "country": "NG"}])[0]
        assert out["name"] == "National Primary Health Care Development Agency"


class TestFindsTheCountry:
    def test_with_no_country_an_acronym_with_one_meaning_anywhere_is_read(self):
        out = _one("NPHCDA")
        assert out["name"] == "National Primary Health Care Development Agency"
        assert out["acronym"]["country_from"] == "not found: every table"

    def test_from_a_city_in_the_record(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "address": "Plot 1, Garki, Abuja"}])[0]
        assert out["name"] == "Rural Electrification Agency"
        assert out["acronym"]["country"] == "NG"
        assert out["acronym"]["country_from"] == "record text: city Abuja"

    def test_from_a_phone_number_in_the_record(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "phone": "+234 803 555 7890"}])[0]
        assert out["acronym"]["country"] == "NG"

    def test_from_the_other_records_when_they_agree(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "city": "Kano"},
                               {"id": 2, "name": "NPHCDA"}])
        assert out[1]["acronym"]["country_from"] == "other records"

    def test_not_from_the_other_records_when_they_disagree(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "city": "Kano"},
                               {"id": 2, "name": "WHO", "city": "Columbus, Ohio"},
                               {"id": 3, "name": "NPHCDA"}])
        assert out[2]["acronym"]["country_from"] == "not found: every table"

    def test_the_argument_wins(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "city": "Kano"}], country="KE")[0]
        assert out["name"] == "REA"


class TestLeavesAlone:
    def test_a_lower_case_word_is_not_an_acronym(self):
        assert _one("who") == {"id": 1, "name": "who"}

    def test_an_acronym_inside_a_longer_name(self):
        assert _one("REA Kano office") == {"id": 1, "name": "REA Kano office"}

    def test_an_unknown_acronym(self):
        assert _one("XYZQ") == {"id": 1, "name": "XYZQ"}

    def test_two_meanings_are_listed_never_chosen(self):
        out = _one("NCS", country="NG")
        assert out["name"] == "NCS"
        assert out["acronym"]["expanded"] is False
        assert out["acronym"]["options"] == ["Nigeria Computer Society", "Nigeria Customs Service"]

    @pytest.mark.parametrize("acronym", ["NCC", "NPC"])
    def test_two_federal_bodies_with_one_acronym(self, acronym):
        assert _one(acronym, country="NG")["acronym"]["expanded"] is False

    def test_a_record_in_another_country_is_not_read_as_nigerian(self):
        out = expand_acronyms([{"id": 1, "name": "REA", "address": "Columbus, Ohio"}])[0]
        assert out == {"id": 1, "name": "REA", "address": "Columbus, Ohio"}

    def test_two_countries_in_one_record_is_no_answer(self):
        rec = {"id": 1, "name": "NCS", "address": "Abuja office, Nairobi desk"}
        assert expand_acronyms([rec])[0]["acronym"]["country_from"] == "not found: every table"

    def test_a_country_with_no_table_falls_back_to_the_global_one(self):
        assert _one("NPHCDA", country="KE") == {"id": 1, "name": "NPHCDA"}
        assert _one("WHO", country="KE")["name"] == "World Health Organization"

    def test_a_records_own_country_is_used(self):
        out = expand_acronyms([{"id": 1, "name": "NPHCDA", "country": "KE"}])[0]
        assert out["name"] == "NPHCDA"

    def test_input_is_not_changed(self):
        records = [{"id": 1, "name": "NPHCDA"}]
        expand_acronyms(records)
        assert records == [{"id": 1, "name": "NPHCDA"}]


class TestTables:
    @pytest.mark.parametrize("path", sorted(DATA.glob("*.json")), ids=lambda p: p.stem)
    def test_every_entry_names_the_page_it_was_read_on(self, path):
        body = json.loads(path.read_text(encoding="utf-8"))
        assert body["schema"] == "arche.acronyms.v1"
        for entry in body["entries"]:
            assert entry["acronym"] and entry["name"] and entry["checked"]
            assert entry["source_url"].startswith(("http://", "https://")), entry
            assert "wikipedia.org" not in entry["source_url"], entry

    def test_the_pin_is_in_every_record_read(self):
        assert _one("WHO")["acronym"]["table"] == acronyms_pin()
        assert _one("NCS", country="NG")["acronym"]["table"] == acronyms_pin()


def test_before_reconcile_an_acronym_joins_its_full_name():
    left = expand_acronyms([{"id": "doc", "name": "NPHCDA"}], country="NG")
    right = [{"id": "b", "name": "NATIONAL PRIMARY HEALTH CARE DEVELOPMENT AGENCY"}]
    out = reconcile(left, right, entity="legal_entity", id_field="id")
    assert out["matches"][0]["decision"] == "match"
