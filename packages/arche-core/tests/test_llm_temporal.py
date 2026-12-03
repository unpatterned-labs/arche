# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``extract_times(text, propose=...)``: the rules first, a model proposes, the rules verify.

Offline: every model here is a stub returning fixed JSON.
"""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from arche.llm.temporal import build_times_messages
from arche.time import TimeMentions, extract_times

ANCHOR = datetime(2026, 11, 27, 10, 0)  # a Friday


def _stub(payload, seen=None):
    def fn(messages):
        assert messages[0]["role"] == "system"
        if seen is not None:
            seen.append(messages)
        return json.dumps(payload)

    return fn


def _read(text, payload, anchor=ANCHOR):
    return extract_times(text, anchor=anchor, propose=_stub(payload))


class TestWithoutAModel:
    def test_nothing_is_proposed_and_the_result_is_a_list(self):
        found = extract_times("See you tomorrow.", anchor=ANCHOR)
        assert isinstance(found, TimeMentions) and isinstance(found, list)
        assert found.proposal is None
        assert [m.value for m in found] == ["2026-11-28"]


class TestThePrompt:
    def test_the_model_is_told_what_the_rules_found(self):
        seen = []
        extract_times("Come tonight around eight.", anchor=ANCHOR, propose=_stub([], seen))
        user = seen[0][1]["content"]
        assert '"tonight"' in user and "Come tonight around eight." in user

    def test_the_prompt_never_carries_the_anchor(self):
        # The model is not asked to compute a date, so it is not given the date.
        msgs = build_times_messages("Come at 8.", [])
        assert "2026" not in json.dumps(msgs)

    def test_the_prompt_digest_and_model_are_pinned(self):
        found = _read("Come at 8.", [])
        pin = found.proposal.pins()["time_extraction"]
        assert len(pin["prompt_sha256"]) == 64 and pin["reproducible"] is False


class TestTheRulesStand:
    def test_a_proposal_over_a_rule_mention_that_adds_nothing_is_dropped(self):
        ruled = extract_times("Meet next Thursday.", anchor=ANCHOR)
        found = _read(
            "Meet next Thursday.", [{"text": "next Thursday", "day": {"weekday": "thursday"}}]
        )
        assert [(m.text, m.value) for m in found] == [(m.text, m.value) for m in ruled]
        assert "adds no clock time" in found.proposal.superseded[0]

    def test_a_day_the_span_does_not_say_is_dropped(self):
        found = _read(
            "Pay by Friday at seven pm.",
            [{"text": "Friday at seven pm", "day": {"days_from_anchor": 1}, "clock": {"hour": 7}}],
        )
        # "days_from_anchor": 1 has no day word in the span: a violation, not a new day.
        assert found.proposal.violations
        assert [m.text for m in found] == ["by Friday"]


class TestWhatTheModelAdds:
    def test_a_missed_expression_is_added_with_the_date_the_rules_compute(self):
        found = _read(
            "Ring me around eight in the evening.",
            [
                {
                    "text": "around eight in the evening",
                    "clock": {"hour": 8},
                    "part_cue": "evening",
                    "mark_cue": "around",
                }
            ],
        )
        m = next(m for m in found if "eight" in m.text)
        assert (m.value, m.mod, m.ambiguous) == ("2026-11-27T20:00", "APPROX", False)
        assert m.confidence < 0.7  # a model reading is never as sure as a rule

    def test_a_clock_the_rules_dropped_completes_their_mention(self):
        found = _read(
            "See you tonight around eight.",
            [
                {
                    "text": "tonight around eight",
                    "day": {"days_from_anchor": 0},
                    "clock": {"hour": 8},
                    "part_cue": "tonight",
                    "mark_cue": "around",
                }
            ],
        )
        assert [(m.text, m.value, m.mod) for m in found] == [
            ("tonight around eight", "2026-11-27T20:00", "APPROX")
        ]

    def test_a_completion_keeps_the_rules_deadline(self):
        found = _read(
            "Pay by Friday at seven pm.",
            [
                {
                    "text": "Friday at seven pm",
                    "day": {"weekday": "friday"},
                    "clock": {"hour": 7},
                    "part_cue": "pm",
                }
            ],
        )
        assert [(m.text, m.value, m.mod) for m in found] == [
            ("by Friday at seven pm", "2026-11-27T19:00", "ON_OR_BEFORE")
        ]

    def test_a_duration(self):
        found = _read(
            "The repair took the better part of three days.",
            [{"text": "three days", "duration": {"amount": 3, "unit": "day"}}],
        )
        assert any(m.type == "duration" and m.value == "P3D" for m in found)

    def test_swahili_hours_count_from_sunrise(self):
        # "saa mbili" is the second hour after sunrise: the model may give 8.
        found = extract_times(
            "Njoo saa mbili.",
            anchor=ANCHOR,
            propose=_stub([{"text": "saa mbili", "clock": {"hour": 8}}]),
        )
        m = found[0]
        assert m.ambiguous and {a[0][11:] for a in m.alternatives} == {"08:00", "20:00"}


class TestTheModelCannotInvent:
    def test_a_span_not_in_the_text(self):
        found = _read("Ring me later.", [{"text": "at 9 tomorrow", "clock": {"hour": 9}}])
        assert not [m for m in found if "9" in m.text]
        assert "verbatim" in found.proposal.violations[0]

    def test_a_number_not_written_in_the_span(self):
        found = _read(
            "See you tonight around eight.",
            [
                {
                    "text": "tonight around eight",
                    "day": {"days_from_anchor": 0},
                    "clock": {"hour": 20},
                }
            ],
        )
        assert "hour 20 is not written" in found.proposal.violations[0]
        assert [m.text for m in found] == ["tonight"]

    def test_a_weekday_not_in_the_span(self):
        found = _read(
            "Come round at 4.",
            [{"text": "at 4", "day": {"weekday": "monday"}, "clock": {"hour": 4}}],
        )
        assert "weekday" in found.proposal.violations[0]

    def test_evening_without_a_word_for_it_stays_ambiguous(self):
        found = _read(
            "Ring me around eight.",
            [{"text": "eight", "clock": {"hour": 8}, "part_cue": "evening"}],
        )
        m = next(m for m in found if m.text == "eight")
        assert m.ambiguous and len(m.alternatives) == 2
        assert "not next to the span" in found.proposal.downgrades[0]

    def test_a_deadline_word_the_rules_do_not_read_as_one_is_dropped(self):
        found = _read(
            "Ring me around eight in the evening.",
            [
                {
                    "text": "eight in the evening",
                    "clock": {"hour": 8},
                    "part_cue": "evening",
                    "mark_cue": "maybe",
                }
            ],
        )
        m = next(m for m in found if "eight" in m.text)
        assert m.mod is None and found.proposal.downgrades

    def test_next_needs_the_word_next(self):
        found = _read(
            "We meet Thursday at 9 in the morning.",
            [
                {
                    "text": "Thursday at 9 in the morning",
                    "day": {"weekday": "thursday", "which": "next"},
                    "clock": {"hour": 9},
                    "part_cue": "morning",
                }
            ],
        )
        assert any("which='next'" in d for d in found.proposal.downgrades)

    def test_a_model_that_returns_prose_is_an_error(self):
        with pytest.raises(ValueError, match="valid JSON"):
            extract_times("Come at 8.", anchor=ANCHOR, propose=lambda m: "Sure! Here you go")


class TestWithoutAnAnchor:
    def test_no_anchor_no_date(self):
        found = extract_times(
            "Ring me around eight in the evening.",
            propose=_stub(
                [{"text": "eight in the evening", "clock": {"hour": 8}, "part_cue": "evening"}]
            ),
        )
        m = next(m for m in found if "eight" in m.text)
        assert m.start is None and m.value == "T20:00"


def test_an_object_holding_the_list_is_read_as_the_list():
    # JSON mode (OpenAI, LiteLLM, Ollama) makes models wrap the array in an object.
    def model(messages):
        return json.dumps({"times": [{"text": "eight in the evening", "clock": {"hour": 8},
                                      "part_cue": "evening"}]})

    got = extract_times("Call me at eight in the evening.", anchor=ANCHOR, propose=model)
    assert got.proposal.violations == []
    assert len(got.proposal.mentions) == 1
