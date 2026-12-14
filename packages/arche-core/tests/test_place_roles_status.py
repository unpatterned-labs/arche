# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Place roles: trips that are not going ahead, motion words, and route lines.

Every sentence here is invented.
"""

from __future__ import annotations

import pytest
from arche.addr import extract_places


def _roles(text: str) -> list[tuple[str, str]]:
    return [(m.text, m.role) for m in extract_places(text)]


@pytest.mark.parametrize("text", [
    "We used to send samples to Temanu every week.",
    "If the road is open we will drive to Temanu.",
    "The weekly run to Temanu was cancelled in March.",
    "The courier hopes to deliver to Temanu by Friday.",
    "Under no circumstances should the boxes go to Temanu.",
    "No lorry is permitted to travel to Temanu after dark.",
    "Do you deliver to Temanu?",
])
def test_a_trip_that_is_not_going_ahead_abstains(text):
    roles = dict(_roles(text))
    assert roles["Temanu"] == "unknown", roles


def test_a_request_is_a_trip():
    assert dict(_roles("Can you send the parcel to Temanu?"))["Temanu"] == "destination"


def test_status_stays_in_its_clause():
    roles = dict(_roles("The van left Obodo this morning and nobody knows if it reached Kanyiri."))
    assert roles["Obodo"] == "origin"


@pytest.mark.parametrize(("text", "place", "role"), [
    ("Rider don comot Obodo since morning.", "Obodo", "origin"),
    ("The parcel left Obodo on Monday.", "Obodo", "origin"),
    ("E don reach Kanyiri now.", "Kanyiri", "destination"),
    ("Nimetoka Obodo saa hii.", "Obodo", "origin"),
    ("The lorry stops in Kanyiri for fuel.", "Kanyiri", "via"),
    ("It will be with you in Kanyiri on Thursday.", "Kanyiri", "destination"),
])
def test_motion_words(text, place, role):
    assert dict(_roles(text))[place] == role


@pytest.mark.parametrize("text", ["20 bags. Obodo to Kanyiri. Seal intact.",
                                  "Obodo - Kanyiri, 9 boxes, keep cool"])
def test_a_route_line(text):
    roles = dict(_roles(text))
    assert (roles["Obodo"], roles["Kanyiri"]) == ("origin", "destination")


# A model proposal goes through the same status rule as the cue rules.
def _fake(proposals):
    import json as _json
    return lambda _messages: _json.dumps(proposals)


def test_model_destination_in_cancelled_trip_is_downgraded():
    text = "The run to Kano was cancelled."
    prop = [{"text": "Kano", "role": "destination", "cue": "to"}]
    found = extract_places(text, propose=_fake(prop))
    kano = [m for m in found if m.text == "Kano"]
    assert kano and kano[0].role == "unknown"
    assert any("not going ahead" in d for d in found.proposal.downgrades)


def test_model_destination_in_going_trip_is_kept():
    text = "The van left for Kano at dawn with the parts."
    prop = [{"text": "Kano", "role": "destination", "cue": "for"}]
    found = extract_places(text, propose=_fake(prop))
    assert [m.role for m in found if m.text == "Kano"] == ["destination"]
