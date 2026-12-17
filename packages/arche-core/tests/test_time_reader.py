# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``extract_times(text, read=...)``: the model says what the words mean, code
works out the date. Offline: the model is a stub. The anchor is a Wednesday."""

from __future__ import annotations

import json

import pytest
from arche.llm import build_time_reader_messages
from arche.time import extract_times

A = "2026-11-25T10:00"


def read(text, *items, anchor=A, **kw):
    return extract_times(text, anchor=anchor, read=lambda messages: json.dumps(list(items)), **kw)


def at(words, *steps, base="written", kind="point", limit=None, **rest):
    return {"text": words, "kind": kind, "limit": limit,
            "start": {"base": base, "steps": list(steps), **rest}}


@pytest.mark.parametrize("steps,start,end,value", [
    ([{"add": 1, "unit": "day"}], "2026-11-26", "2026-11-27", "2026-11-26"),
    ([{"add": -2, "unit": "week"}], "2026-11-11", "2026-11-12", "2026-11-11"),
    ([{"add": 3, "unit": "working_day"}], "2026-11-30", "2026-12-01", "2026-11-30"),
    ([{"weekday": "wednesday", "which": "coming"}], "2026-11-25", "2026-11-26", "2026-11-25"),
    ([{"weekday": "wednesday", "which": "last"}], "2026-11-18", "2026-11-19", "2026-11-18"),
    ([{"weekday": "friday", "which": "next_week"}], "2026-12-04", "2026-12-05", "2026-12-04"),
    ([{"period": "week", "shift": 1}], "2026-11-30", "2026-12-07", "2026-W49"),
    ([{"period": "quarter", "shift": 1}], "2027-01-01", "2027-04-01", "2027-Q1"),
    ([{"month": 2, "when": "future"}], "2027-02-01", "2027-03-01", "2027-02"),
    ([{"month": 2, "when": "past"}], "2026-02-01", "2026-03-01", "2026-02"),
    ([{"month": 12, "day": 24, "when": "future"}], "2026-12-24", "2026-12-25", "2026-12-24"),
    ([{"day": 3, "when": "future"}], "2026-12-03", "2026-12-04", "2026-12-03"),
    ([{"month": 12, "when": "future"}, {"nth": -1, "of": "sunday"}],
     "2026-12-27", "2026-12-28", "2026-12-27"),
    ([{"month": 4, "when": "future"}, {"nth": 1, "of": "week"}],
     "2027-03-29", "2027-04-05", "2027-W13"),
    ([{"month": 12, "day": 25, "when": "future"}, {"weekday": "monday", "which": "after"}],
     "2026-12-28", "2026-12-29", "2026-12-28"),
])
def test_code_applies_the_steps(steps, start, end, value):
    m = read("It is then.", at("then", *steps))[0]
    assert (m.start, m.end, m.value) == (start, end, value)


def test_an_item_counts_from_another_before_or_after_it():
    text = "Doors at 7pm on Friday; two days later we pack, a week before the audit on 14 December."
    friday = at("Friday", {"weekday": "friday", "which": "coming"})
    found = read(text, at("7pm", base=2, clock={"h": 19, "m": 0}), friday,
                 at("two days later", {"add": 2, "unit": "day"}, base=2),
                 at("a week before the audit", {"add": -1, "unit": "week"}, base=5),
                 at("14 December", {"month": 12, "day": 14, "when": "future"}))
    assert [m.start for m in found] == ["2026-11-27T19:00", "2026-11-27", "2026-11-29",
                                        "2026-12-07", "2026-12-14"]
    assert [m.relative_to for m in found] == ["following", "anchor", "previous", "following", None]


def test_items_that_count_from_each_other_get_no_date():
    found = read("then and then again", at("then", base=2), at("again", base=1))
    assert [m.start for m in found] == [None, None]


def test_no_anchor_no_date():
    found = read("Tomorrow at 5pm, or on 3 May 2027.",
                 at("Tomorrow", {"add": 1, "unit": "day"}),
                 at("5pm", base=1, clock={"h": 17, "m": 0}),
                 at("3 May 2027", {"month": 5, "day": 3, "year": 2027}), anchor=None)
    assert [(m.start, m.value) for m in found] == [
        (None, None), (None, "T17:00"), ("2027-05-03", "2027-05-03")]
    assert found[0].offset == {"days": 1}


def test_an_event_with_no_date_gets_none():
    m = read("Pay 30 days after delivery.",
             at("30 days after delivery", {"add": 30, "unit": "day"}, base="unknown"))[0]
    assert m.start is None and m.relative_to == "event" and m.offset == {"days": 30}


def test_the_rules_read_a_clock_time_they_can_read():
    swahili = at("saa mbili asubuhi", clock={"h": 2, "m": 0})
    assert read("Njoo saa mbili asubuhi.", swahili)[0].start == "2026-11-25T08:00"
    assert read("Come at 5pm.", at("5pm", clock={"h": 5, "m": 0}))[0].start == "2026-11-25T17:00"


def test_a_clock_time_that_is_not_in_the_words_is_dropped():
    found = read("Come at 4:30.", at("4:30", clock={"h": 9, "m": 0}))
    assert list(found) == [] and "clock time" in found.proposal.violations[0]
    assert read("Come at 4:30.", at("4:30", clock={"h": 16, "m": 30}))[0].start[11:] == "16:30"


def test_a_day_with_two_readings_stays_ambiguous():
    m = read("Due on 12/07/2026.", at("12/07/2026", {"month": 7, "day": 12, "year": 2026}))[0]
    assert m.ambiguous and [a for a, _ in m.alternatives] == ["2026-07-12", "2026-12-07"]


def test_the_model_can_give_two_readings():
    item = {**at("8", clock={"h": 20, "m": 0}), "other": {"base": "written", "clock": {"h": 8}}}
    m = read("Call me at 8.", item)[0]
    assert m.ambiguous and [a[11:] for a, _ in m.alternatives] == ["20:00", "08:00"]


def test_ranges():
    def span(words, a, b):
        return {"text": words, "kind": "range", "start": {"base": "written", **a},
                "end": {"base": "written", **b}}
    days = span("Monday till Friday", {"steps": [{"weekday": "monday", "which": "coming"}]},
                {"steps": [{"weekday": "friday", "which": "coming"}]})
    m = read("Away Monday till Friday.", days)[0]
    assert (m.type, m.start, m.end) == ("range", "2026-11-30", "2026-12-05")
    night = span("10pm to 2am", {"clock": {"h": 22}}, {"clock": {"h": 2}})
    m = read("Open 10pm to 2am.", night)[0]
    assert (m.start, m.end) == ("2026-11-25T22:00", "2026-11-26T02:00")
    assert m.value == "2026-11-25T22:00/2026-11-26T02:00"


@pytest.mark.parametrize("item,typ,value", [
    ({"kind": "length", "n": 2, "unit": "weeks"}, "duration", "P2W"),
    ({"kind": "length", "n": 1.5, "unit": "hour"}, "duration", "PT1H30M"),
    ({"kind": "length", "n": None, "unit": "day"}, "duration", None),
    ({"kind": "repeat", "n": 1, "unit": "week", "on": {"weekday": "friday"}}, "set", "XXXX-WXX-5"),
    ({"kind": "repeat", "n": 1, "unit": "day", "on": {"clock": {"h": 8}}}, "set",
     "XXXX-XX-XXT08:00"),
    ({"kind": "repeat", "n": 2, "unit": "week"}, "set", "P2W"),
])
def test_lengths_and_repeats(item, typ, value):
    m = read("It is so.", {"text": "so", "limit": None, **item})[0]
    assert (m.type, m.value, m.start) == (typ, value, None)


@pytest.mark.parametrize("limit,mod", [("by", "ON_OR_BEFORE"), ("after", "AFTER"),
                                       ("from", "ON_OR_AFTER"), (None, None)])
def test_limits(limit, mod):
    item = at("tomorrow", {"add": 1, "unit": "day"}, limit=limit)
    assert read("by tomorrow", item)[0].mod == mod


@pytest.mark.parametrize("item", [
    "tomorrow", {"kind": "point"}, at("yesterday", {"add": -1, "unit": "day"}),
    at("morrow", {"add": 1, "unit": "day"}), at("tomorrow", {"add": "x"}),
    at("tomorrow", {"jump": 1}), at("tomorrow", {"month": 2, "day": 30, "year": 2026}),
    {"text": "tomorrow", "kind": "guess"}, {"text": "tomorrow", "kind": "point"},
    at("tomorrow", {"weekday": ["monday"]}), at("tomorrow", {"nth": 9, "of": "day"}),
    at("tomorrow", clock={"h": 31}), at("tomorrow", {"add": 10**9, "unit": "year"}),
])
def test_a_bad_answer_is_dropped_and_listed(item):
    found = read("See you tomorrow.", item)
    assert list(found) == [] and len(found.proposal.violations) == 1


def test_mentions_never_overlap():
    found = read("tomorrow morning", at("tomorrow morning", {"add": 1, "unit": "day"}),
                 at("morning", part="morning"))
    assert len(found) == 1 and len(found.proposal.violations) == 1


def test_the_model_is_told_when_and_where_and_nothing_is_called_for_no_text():
    from datetime import datetime

    system, user = build_time_reader_messages("Xyz at 5", datetime(2026, 11, 25, 10), "za")
    assert user["content"].startswith("Written Wednesday 25 November 2026, 10:00, South Africa.")
    assert "Xyz" not in system["content"]
    assert extract_times("  ", anchor=A, read=lambda messages: 1 / 0) == []


def test_read_or_propose_not_both():
    with pytest.raises(ValueError, match="not both"):
        extract_times("now", read=lambda m: "[]", propose=lambda m: "[]")


def test_an_answer_that_is_not_json_raises():
    with pytest.raises(ValueError, match="valid JSON"):
        extract_times("now", anchor=A, read=lambda messages: "It is now")
