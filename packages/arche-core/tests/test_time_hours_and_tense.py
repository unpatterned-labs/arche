# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Hours before their day, "last night", weekdays with a number, tense, and lengths of time.

Every sentence is invented; the anchor is a Wednesday."""

from __future__ import annotations

import time

import pytest
from arche.time import extract_times

A = "2026-11-25T10:00"


def found(text, anchor=A):
    return [(m.type, m.start, m.end, m.mod) for m in extract_times(text, anchor=anchor)]


@pytest.mark.parametrize("text,start,end", [
    ("The plumber comes between 1 and 3pm today", "2026-11-25T13:00", "2026-11-25T15:00"),
    ("Ring the bell between 8 and 11 tomorrow", "2026-11-26T08:00", "2026-11-26T11:00"),
    ("between 7 and 9 tonight suits us", "2026-11-25T19:00", "2026-11-25T21:00"),
    ("power was off from 5 to 10 this morning", "2026-11-25T05:00", "2026-11-25T10:00"),
    ("the stall opens 9 to 5 on Friday", "2026-11-27T09:00", "2026-11-27T17:00"),
    ("Collection: 4-6pm tomorrow", "2026-11-26T16:00", "2026-11-26T18:00"),
    ("closed between 3rd and 9th January", "2027-01-03", "2027-01-10"),
    ("on tour from the 2nd to the 6th of December", "2026-12-02", "2026-12-07"),
    ("The rains last from June to September", "2027-06-01", "2027-10-01"),
])
def test_a_range_keeps_both_ends(text, start, end):
    assert found(text) == [("range", start, end, None)]


@pytest.mark.parametrize("text,start", [
    ("The gate was forced last night.", "2026-11-24T21:00"),
    ("reach me by 9 tonight", "2026-11-25T21:00"),
    ("the launch is on Saturday 5th", "2026-12-05"),
    ("He spoke on Tuesday 10th and left", "2026-11-10"),
    ("sat was a mess, never again", "2026-11-21"),
    ("The levy must be paid before Monday", "2026-11-30"),
    ("Drivers have called a strike for Monday", "2026-11-30"),
    ("It has been shut since Monday", "2026-11-23"),
    ("Tangu Jumatatu hajapiga simu", "2026-11-23"),
    ("Tulifika Kisumu jumatatu", "2026-11-23"),
    ("Collection confirmed for the 28th.", "2026-11-28"),
    ("moving out in like 2 wks", "2026-12-09"),
    ("Lesson starts at half 3", "2026-11-25T15:30"),
    ("Mkutano ni tarehe 5 Januari", "2027-01-05"),
    ("see you 2day", "2026-11-25"),
    ("I go see am gobe", "2026-11-26"),
    ("Exams begin the week after next", "2026-12-07"),
    ("The card expires 09/2027", "2027-09-01"),
    ("Statement for Sep '26", "2026-09-01"),
    ("my lease ends 6/30", "2027-06-30"),
    ("The bridge will open in late 2028", "2028-01-01"),
])
def test_resolves(text, start):
    assert [f[1] for f in found(text)] == [start]


def test_a_weekday_beside_another_date():
    assert [f[1] for f in found("The wedding is on Saturday 5th and the rehearsal is the Thursday "
                                "before.")] == ["2026-12-05", "2026-12-03"]
    assert [f[1] for f in found("Jan leaves on 4 December and hands over the Monday after.")] == [
        "2026-12-04", "2026-12-07"]


def test_a_period_counts_from_the_date_the_text_gave_the_event():
    got = found("Invoice dated 1 November; payment due 30 days after the invoice date.")
    assert got[-1][1:] == ("2026-12-01", "2026-12-02", "ON_OR_BEFORE")


def test_a_moved_date_is_two_dates():
    got = extract_times("The clinic moved from Monday to next Friday.", anchor=A)
    assert [m.type for m in got] == ["date", "date"]


@pytest.mark.parametrize("text,value", [
    ("The meeting lasted two hours before anyone voted", "PT2H"),
    ("They farmed there for ten years before moving", "P10Y"),
    ("Keep the patient in for 24 hours after the operation", "PT24H"),
    ("we have waited half an hour already", "PT30M"),
    ("The road opened after two years of works", "P2Y"),
    ("The course runs for one academic year", "P1Y"),
])
def test_a_length_of_time_is_not_a_date(text, value):
    got = extract_times(text, anchor=A)
    assert [(m.type, m.value) for m in got] == [("duration", value)]


@pytest.mark.parametrize("text,value", [
    ("Rent is paid monthly on the 1st", "XXXX-XX-01"),
    ("The market opens every five days", "P5D"),
    ("Prices are reviewed every quarter", "P3M"),
])
def test_repeats(text, value):
    assert [(m.type, m.value) for m in extract_times(text, anchor=A)] == [("set", value)]


@pytest.mark.parametrize("text,mod", [
    ("ready Thursday latest", "ON_OR_BEFORE"),
    ("be here 5pm at the latest", "ON_OR_BEFORE"),
    ("refill no sooner than 7 days from now", "ON_OR_AFTER"),
])
def test_limits(text, mod):
    assert [f[3] for f in found(text)] == [mod]


@pytest.mark.parametrize("text", [
    "The 24/7 line is free", "Score was 6/30", "add half 3 cups", "The March to the sea",
    "We march to May Road", "It was 5 to 8 degrees",
])
def test_not_a_time(text):
    assert found(text) == []


def test_time_taken_stays_linear():
    text = "Come between 2 and 4pm today, or on Saturday 5th, for two hours before dark. " * 600

    def best(n):
        runs = []
        for _ in range(3):
            t = time.perf_counter()
            extract_times(text[:n], anchor=A)
            runs.append(time.perf_counter() - t)
        return min(runs)

    assert best(20000) < 4 * best(10000)
