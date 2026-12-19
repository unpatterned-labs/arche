# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``extract_places(text, read=...)``: the model decides the role, the code
checks that its words are in the text. Offline: the model is a stub."""

from __future__ import annotations

import json

import pytest
from arche.addr import extract_places
from arche.llm import build_reader_messages

TEXT = "Collect 4 drums at Temanu depot, change truck in Obodo, Kanyiri by 5. Ashgrove run is off."


def _model(*answers):
    return lambda messages: json.dumps([
        dict(zip(("text", "role", "status", "because"), a, strict=True)) for a in answers])


def _roles(found):
    return [(m.text, m.role) for m in found]


def test_the_model_decides_without_the_cue_pack():
    found = extract_places(TEXT, read=_model(
        ("Temanu depot", "origin", "going", "Collect"),
        ("Obodo", "via", "going", "change truck in"),
        ("Kanyiri", "destination", "going", "by 5"),
        ("Ashgrove", "destination", "not_going", "is off")))
    assert _roles(found) == [("Temanu depot", "origin"), ("Obodo", "via"),
                             ("Kanyiri", "destination"), ("Ashgrove", "unknown")]
    for m in found:
        assert TEXT[slice(*m.span)] == m.text
        if m.cue_span:
            assert TEXT[slice(*m.cue_span)] == m.cue
    assert found[2].evidence[-1] == "cue:model_read"
    assert found[3].evidence[-1] == "status:not_going"
    assert len(found.proposal.downgrades) == 1 and found.proposal.prompt_sha256


@pytest.mark.parametrize("answer", [
    ("Temanu Depot", "origin", "going", "Collect"),      # not as written
    ("Teman", "origin", "going", "Collect"),             # part of a word
    ("Nowhere", "origin", "going", "Collect"),
    ("", "origin", "going", "Collect"),
    ("Temanu depot", "sender", "going", "Collect"),
])
def test_an_answer_that_is_not_in_the_text_is_dropped(answer):
    found = extract_places(TEXT, read=_model(answer))
    assert list(found) == [] and len(found.proposal.violations) == 1


@pytest.mark.parametrize("because", ["picked up", "Coll", "", None])
def test_a_role_needs_its_deciding_words(because):
    found = extract_places(TEXT, read=_model(("Temanu depot", "origin", "going", because)))
    assert _roles(found) == [("Temanu depot", "unknown")]
    assert found[0].cue is None and found[0].evidence[-1] == "cue:unverified"


@pytest.mark.parametrize("status", ["not_going", None, "maybe"])
def test_only_going_commits_a_movement_role(status):
    found = extract_places(TEXT, read=_model(("Kanyiri", "destination", status, "by 5")))
    assert _roles(found) == [("Kanyiri", "unknown")]


def test_a_static_location_needs_no_trip():
    found = extract_places("The clinic is at Obodo Road.", read=_model(
        ("Obodo Road", "location", "not_going", "is at")))
    assert _roles(found) == [("Obodo Road", "location")]


def test_a_place_only_named_has_no_role():
    found = extract_places(TEXT, read=_model(("Obodo", "none", "going", "")))
    assert _roles(found) == [("Obodo", "unknown")] and not found.proposal.downgrades


def test_a_place_named_twice_is_read_twice_and_spans_never_overlap():
    text = "Obodo to Kanyiri, then back to Obodo."
    found = extract_places(text, read=_model(
        ("Obodo", "origin", "going", "to"), ("Kanyiri", "destination", "going", "to"),
        ("Obodo", "destination", "going", "back to"), ("Obodo", "via", "going", "to")))
    assert _roles(found) == [("Obodo", "origin"), ("Kanyiri", "destination"),
                             ("Obodo", "destination")]
    assert len(found.proposal.violations) == 1


def test_the_printed_form_never_carries_the_deciding_words():
    found = extract_places(TEXT, read=_model(
        ("Temanu depot", "origin", "going", "at Temanu depot")))
    assert found[0].cue == "at Temanu depot"
    assert "Temanu" not in json.dumps(found[0].to_dict())


def test_an_answer_that_is_not_json_raises():
    with pytest.raises(ValueError, match="valid JSON"):
        extract_places(TEXT, read=lambda messages: "Temanu is the origin")


def test_read_is_given_alone():
    with pytest.raises(ValueError, match="alone"):
        extract_places(TEXT, read=_model(), propose=_model())


def test_no_text_calls_no_model():
    assert extract_places("  ", read=lambda messages: 1 / 0) == []


def test_the_text_is_in_the_user_message_only():
    system, user = build_reader_messages("Xyzzy depot")
    assert "Xyzzy" in user["content"] and "Xyzzy" not in system["content"]
