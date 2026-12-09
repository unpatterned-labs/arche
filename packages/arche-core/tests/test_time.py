# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""`arche.time.extract_times`. Every sentence is invented; the anchor is a Wednesday."""

from __future__ import annotations

import time

import pytest
from arche.time import extract_times

A = "2026-11-25T10:00"


def one(text, **kw):
    got = extract_times(text, anchor=kw.pop("anchor", A), **kw)
    assert len(got) == 1, [m.text for m in got]
    return got[0]


@pytest.mark.parametrize("text,start,typ", [
    ("deliver tomorrow", "2026-11-26", "date"),
    ("pick it up today", "2026-11-25", "date"),
    ("it came yesterday", "2026-11-24", "date"),
    ("na next tomorrow we go", "2026-11-27", "date"),
    ("two weeks from today", "2026-12-09", "date"),
    ("in 3 days", "2026-11-28", "date"),
    ("10 days ago", "2026-11-15", "date"),
    ("a week on Monday", "2026-12-07", "date"),
    ("last week Tuesday", "2026-11-17", "date"),
    ("Jumatatu ijayo", "2026-11-30", "date"),
    ("siku tatu zilizopita", "2026-11-22", "date"),
    ("by 25th Dec", "2026-12-25", "date"),
    ("2026-04-01 at 16:30", "2026-04-01T16:30", "datetime"),
    ("deliver tomorrow at 4pm", "2026-11-26T16:00", "datetime"),
    ("this evening around 7", "2026-11-25T19:00", "time"),
])
def test_resolves_against_the_anchor(text, start, typ):
    m = one(text)
    assert (m.start, m.type) == (start, typ)


@pytest.mark.parametrize("text,start", [
    ("kesho saa mbili asubuhi", "2026-11-26T08:00"),   # Swahili hours run from sunrise
    ("saa nne usiku", "2026-11-25T22:00"),
    ("saa sita mchana", "2026-11-25T12:00"),
    ("saa moja jioni", "2026-11-25T19:00"),
])
def test_swahili_time(text, start):
    assert one(text).start == start


def test_by_is_a_deadline():
    m = one("Deliver tomorrow by 4pm to Temanu")
    assert (m.start, m.mod) == ("2026-11-26T16:00", "ON_OR_BEFORE")


def test_a_chained_date_counts_from_the_one_before_it():
    got = extract_times("Admitted on 12 March 2026, discharged 2 days later", anchor=A)
    assert [m.start for m in got] == ["2026-03-12", "2026-03-14"]
    assert got[1].relative_to == "previous"


def test_or_from_the_one_after_it():
    got = extract_times("the day before the wedding on 12 May", anchor=A)
    assert [m.start for m in got] == ["2027-05-11", "2027-05-12"]


@pytest.mark.parametrize("text,start,end", [
    ("Monday to Friday", "2026-11-30", "2026-12-05"),
    ("Monday to Friday 8-5", "2026-11-30T08:00", "2026-12-04T17:00"),
    ("between 2 and 4pm", "2026-11-25T14:00", "2026-11-25T16:00"),
    ("from the 3rd to the 10th", "2026-12-03", "2026-12-11"),
])
def test_ranges(text, start, end):
    m = extract_times(text, anchor=A)[0]
    assert (m.type, m.start, m.end) == ("range", start, end)


def test_working_hours_run_into_the_afternoon():
    hours = one("Open 8-5")
    assert (hours.start, hours.end) == ("2026-11-25T08:00", "2026-11-25T17:00")


@pytest.mark.parametrize("text,span,value", [
    ("Open Mon-Fri 8am-5pm.", "Mon-Fri 8am-5pm", "2026-11-30T08:00/2026-12-04T17:00"),
    ("Open Monday to Friday 8-5.", "Monday to Friday 8-5", "2026-11-30T08:00/2026-12-04T17:00"),
    ("Open Mon to Sat, 9am-6pm.", "Mon to Sat, 9am-6pm", "2026-11-30T09:00/2026-12-05T18:00"),
    ("Open Tue-Thu", "Tue-Thu", "2026-12-01/2026-12-03"),
    ("Open Sat-Mon", "Sat-Mon", "2026-11-28/2026-11-30"),
    ("We were open Mon-Fri", "Mon-Fri", "2026-11-23/2026-11-27"),
    # one day with its hours: the hours fall on that day, not the anchor's
    ("Friday 8-5.", "Friday 8-5", "2026-11-27T08:00/2026-11-27T17:00"),
    ("On Friday from 8am to 5pm.", "On Friday from 8am to 5pm",
     "2026-11-27T08:00/2026-11-27T17:00"),
    ("On Friday between 2 and 4pm.", "On Friday between 2 and 4pm",
     "2026-11-27T14:00/2026-11-27T16:00"),
    ("Friday 10pm-2am.", "Friday 10pm-2am", "2026-11-27T22:00/2026-11-28T02:00"),
])
def test_days_with_their_hours_are_one_range(text, span, value):
    m = one(text)
    assert (m.text, m.type, m.value, m.mod) == (span.rstrip("."), "range", value, None)


def test_day_hours_with_no_half_of_the_day_keep_both_readings():
    m = one("Friday 9-11")
    assert m.ambiguous
    assert m.alternatives == (("2026-11-27T09:00", "2026-11-27T11:00"),
                              ("2026-11-27T21:00", "2026-11-27T23:00"))


def test_day_hours_without_an_anchor_name_the_days_and_the_hours():
    m = extract_times("Mon-Fri 8-5")[0]
    assert (m.value, m.start) == ("XXXX-WXX-1T08:00/XXXX-WXX-5T17:00", None)


@pytest.mark.parametrize("text", ["we leave at 6", "pay on 3/12", "next Friday", "half past two"])
def test_ambiguity_is_said(text):
    m = one(text)
    assert m.ambiguous and len(m.alternatives) == 2


def test_a_reading_is_not_invented_without_an_anchor():
    m = extract_times("tomorrow at 4pm")[0]
    assert m.start is None and m.offset == {"days": 1}


@pytest.mark.parametrize("text,value,typ", [
    ("every Tuesday", "XXXX-WXX-2", "set"), ("for 3 days", "P3D", "duration"),
    ("this weekend", "2026-W48-WE", "date"), ("Q3", "2026-Q3", "date"),
])
def test_values(text, value, typ):
    m = one(text)
    assert (m.value, m.type) == (value, typ)


@pytest.mark.parametrize("text", [
    "Room 4 is on the 2nd floor", "a 4 by 4 truck", "May will call you", "meet at 6 Ajala Street",
    "it is a two-way street", "since day one", "for good",
])
def test_look_alikes_are_not_times(text):
    assert extract_times(text, anchor=A) == []


def test_yoruba_and_hausa_need_tone_marks_or_a_language():
    assert one("mu pade ni ọ̀la").start == "2026-11-26"
    assert extract_times("Ola will come", anchor=A) == []
    assert one("gobe da safe", language="ha").start == "2026-11-26T06:00"   # da safe: the morning


def test_hausa_is_recognised_by_its_function_words():
    got = extract_times("Yau ba ni da lokaci, sai jibi.", anchor=A)
    assert [(m.text, m.start, m.language) for m in got] == [
        ("Yau", "2026-11-25", "ha"), ("jibi", "2026-11-27", "ha")]
    assert extract_times("I saw ya da man", anchor=A) == []


def test_the_tense_nearest_the_date_decides_its_direction():
    fri = "2026-09-26T11:00"   # a Saturday
    assert one("Your order will be dispatched on Monday.", anchor=fri).start == "2026-09-28"
    got_start = one("Rail strikes planned for Thursday have been called off.", anchor=fri).start
    assert got_start == "2026-10-01"
    assert one("She lent him the money on Thursday.", anchor=fri).start == "2026-09-24"


def test_a_date_with_no_year_and_no_tense_is_the_nearest_one():
    got = extract_times("Last posting date for Christmas is 18 December.",
                        anchor="2026-12-02T12:00")
    assert [(m.text, m.start) for m in got] == [
        ("Christmas", "2026-12-25"), ("18 December", "2026-12-18")
    ]
    assert one("dem ship am 1st Nov", anchor="2026-11-09T13:00").start == "2026-11-01"
    assert one("Estimated arrival: Feb 3.", anchor="2027-01-25T08:00").start == "2027-02-03"


@pytest.mark.parametrize("text,mod", [
    ("Oga go finish am by wednesday", "ON_OR_BEFORE"),
    ("Timesheets are due Thursday.", "ON_OR_BEFORE"),
    ("Kindly settle the amount by close of business Friday.", "ON_OR_BEFORE"),
    ("Tafadhali lipa deni lako kabla ya Ijumaa.", "BEFORE"),
    ("i don dey wait since 5am", "AFTER"),
    ("Price increase effective 2026-04-01.", "AFTER"),
])
def test_deadline_and_from_marks(text, mod):
    assert extract_times(text, anchor=A)[0].mod == mod


def test_a_clock_time_with_no_am_or_pm_is_the_next_one():
    got_start = one("Your waakye order will be ready at 4:45.", anchor="2027-11-03T16:00").start
    assert got_start == "2027-11-03T16:45"
    got_start = one("Your driver will deliver by 6.", anchor="2026-07-08T09:00").start
    assert got_start == "2026-07-08T18:00"
    got_start = one("we go dey club till midnight", anchor="2027-02-14T19:00").start
    assert got_start == "2027-02-15T00:00"
    got_start = one("Aftercare closes at 17h30 sharp.", anchor="2026-10-09T15:30").start
    assert got_start == "2026-10-09T17:30"
    m = one("Kindly come at 10ish", anchor="2027-01-30T09:10")
    assert (m.start, m.mod) == ("2027-01-30T10:00", "APPROX")


@pytest.mark.parametrize("text", ["tomorrow " * 4000, "4 " * 8000, "every " * 5000, "3/" * 6000],
                         ids=["tomorrow", "fours", "every", "slashes"])
def test_long_text_is_quick(text):
    t = time.perf_counter()
    extract_times(text, anchor=A)
    assert time.perf_counter() - t < 3.0


@pytest.mark.parametrize("text,start,end", [
    ("5 business days from today", "2026-12-02", "2026-12-03"),
    ("refund in 7 working days", "2026-12-04", "2026-12-05"),
    ("ships in 3-5 business days", "2026-11-30", "2026-12-03"),
])
def test_business_days_skip_the_weekend(text, start, end):
    m = one(text)
    assert (m.start, m.end) == (start, end)


def test_holidays_are_skipped_when_given():
    assert one("ships in 5 business days", holidays=["2026-11-27"]).start == "2026-12-03"


def test_a_count_from_an_event_with_no_date_gives_no_date():
    m = one("payment due 30 days after invoice")
    assert (m.start, m.relative_to, m.offset) == (None, "event:invoice", {"days": 30})
    m = one("Delivery within 5 business days from shipping")
    assert (m.start, m.relative_to, m.mod) == (None, "event:shipping", "ON_OR_BEFORE")


def test_or_from_the_date_the_text_gives_it():
    got = extract_times("payment due 30 days after invoice dated 3 November", anchor=A)
    assert got[0].start == "2026-12-03"
    got = extract_times("shipped on 27 Nov, delivery 5 business days later", anchor=A)
    assert [m.start for m in got] == ["2025-11-27", "2025-12-04"]


def test_working_days_as_a_length():
    assert one("for 3 business days").value == "P3BD"


def test_day_ranges_holidays_and_a_weekday_named_with_its_date():
    got = extract_times("booked the cottage 9-16 Aug!!", anchor="2025-07-28T14:20")
    assert [(m.type, m.start, m.end) for m in got] == [("range", "2025-08-09", "2025-08-17")]
    got = extract_times("Sports day: Wednesday 3 June (reserve day Friday 5 June).",
                        anchor="2026-05-21T08:40")
    assert [(m.text, m.start) for m in got] == [
        ("Wednesday 3 June", "2026-06-03"), ("Friday 5 June", "2026-06-05")
    ]
    got = extract_times("na 1st of may we go do the party, workers day", anchor="2026-04-18T19:00")
    assert [(m.text, m.start) for m in got] == [
        ("1st of may", "2026-05-01"), ("workers day", "2026-05-01")
    ]
    got_start = one("Matter postponed to 2027/11/18 for trial.", anchor="2027-10-29T10:00").start
    assert got_start == "2027-11-18"


def test_last_weekday_is_the_most_recent_one_first():
    m = one("Labs drawn last Wednesday showed normal levels.", anchor="2027-01-08T10:30")
    assert m.start == "2027-01-06" and m.ambiguous


def test_text_past_20000_characters_is_read_in_parts():
    text = "The meeting is on 3 March. " * 800 + "We close on 9 April."
    got = extract_times(text, anchor="2026-01-10T09:00")
    assert len(got) == 801
    last = got[-1]
    assert (last.start, text[last.span[0]:last.span[1]]) == ("2026-04-09", last.text)


@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("We will meet on 3/12.", "3/12"),
        ("Come at 5pm.", "5pm"),
        ("Meet at 5.30pm.", "5.30pm"),
        ("Open every Saturday.", "every Saturday"),
        ("See you on Friday.", "on Friday"),
        ("Ends 5pm. Then we go.", "5pm"),
        # an abbreviation keeps its own full stop
        ("Opened at 5 p.m.", "5 p.m."),
        ("See you Fri.", "Fri."),
        ("Due 5 Sept.", "5 Sept."),
    ],
)
def test_a_sentence_full_stop_is_not_part_of_the_mention(text, span):
    from datetime import datetime

    found = extract_times(text, anchor=datetime(2026, 11, 25, 9, 0))
    assert [m.text for m in found] == [span]
    assert text[found[0].span[0] : found[0].span[1]] == span


def test_a_dot_before_a_digit_is_still_not_a_short_date():
    from datetime import datetime

    assert extract_times("Mix 3/12.5 ml of it.", anchor=datetime(2026, 11, 25)) == []


@pytest.mark.parametrize("text,span,value", [
    ("Open every Saturday morning.", "every Saturday morning", "XXXX-WXX-6TMO"),
    ("Every Friday evening.", "Every Friday evening", "XXXX-WXX-5TEV"),
    ("Every Monday at 9am we meet.", "Every Monday at 9am", "XXXX-WXX-1T09:00"),
    ("Every day at 8pm.", "Every day at 8pm", "XXXX-XX-XXT20:00"),
    ("Daily at 6pm.", "Daily at 6pm", "XXXX-XX-XXT18:00"),
    ("Every morning at 7.", "Every morning at 7", "XXXX-XX-XXT07:00"),
    ("Every night at 10.", "Every night at 10", "XXXX-XX-XXT22:00"),
    ("Every Saturday night at 11", "Every Saturday night at 11", "XXXX-WXX-6T23:00"),
    ("Kila siku asubuhi.", "Kila siku asubuhi", "XXXX-XX-XXTMO"),
    ("Every weekday 8-5.", "Every weekday 8-5", "XXXX-WXX-WDT08:00/XXXX-WXX-WDT17:00"),
    ("Every Saturday from 9am to 1pm.", "Every Saturday from 9am to 1pm",
     "XXXX-WXX-6T09:00/XXXX-WXX-6T13:00"),
])
def test_a_repeat_keeps_its_time_of_day(text, span, value):
    m = one(text)
    assert (m.text, m.type, m.value, m.start) == (span, "set", value, None)


def test_a_repeat_hour_with_no_half_of_the_day_reads_as_on_another_day():
    m = one("Every Monday at 3")
    assert m.value == "XXXX-WXX-1T15:00" and m.confidence <= 0.6


def test_a_deadline_on_a_repeat_keeps_its_mark():
    assert one("every day by 5pm").mod == "ON_OR_BEFORE"


def test_a_time_of_day_in_the_next_sentence_is_not_joined():
    got = extract_times("Every Saturday. Morning is busy.", anchor=A)
    assert [(m.text, m.type) for m in got] == [("Every Saturday", "set"), ("Morning", "time")]
    got = extract_times("On Friday. 8pm is late.", anchor=A)
    assert [m.text for m in got] == ["On Friday", "8pm"]


@pytest.mark.parametrize("text,expected", [
    ("Every Tuesday and Thursday at 3pm.",
     [("Every Tuesday", "XXXX-WXX-2T15:00"), ("Thursday at 3pm", "XXXX-WXX-4T15:00")]),
    ("Every Tuesday and Thursday.", [("Every Tuesday", "XXXX-WXX-2"), ("Thursday", "XXXX-WXX-4")]),
    ("Every Monday, Wednesday and Friday morning.",
     [("Every Monday", "XXXX-WXX-1TMO"), ("Wednesday", "XXXX-WXX-3TMO"),
      ("Friday morning", "XXXX-WXX-5TMO")]),
    ("On Tuesdays and Thursdays at 3pm.",
     [("On Tuesdays", "XXXX-WXX-2T15:00"), ("Thursdays at 3pm", "XXXX-WXX-4T15:00")]),
    ("Every Tue & Thu 9-11am.",
     [("Every Tue", "XXXX-WXX-2T09:00/XXXX-WXX-2T11:00"),
      ("Thu 9-11am", "XXXX-WXX-4T09:00/XXXX-WXX-4T11:00")]),
    ("Every Monday at 9 and Thursday at 3pm.",
     [("Every Monday at 9", "XXXX-WXX-1T09:00"), ("Thursday at 3pm", "XXXX-WXX-4T15:00")]),
])
def test_days_listed_after_a_repeat_repeat_and_share_its_time(text, expected):
    got = extract_times(text, anchor=A)
    assert [(m.text, m.value) for m in got] == expected
    assert all(m.type == "set" and text[m.span[0]:m.span[1]] == m.text for m in got)


def test_a_list_does_not_run_past_a_sentence_or_a_dated_day():
    assert [m.type for m in extract_times("Every Monday. Thursday is off.", anchor=A)] == [
        "set", "date"]
    got = extract_times("Every Tuesday and on Thursday we rest.", anchor=A)
    assert [(m.text, m.type) for m in got] == [("Every Tuesday", "set"), ("on Thursday", "date")]
    assert [m.mod for m in extract_times("Every Tuesday and Thursday by 5pm.", anchor=A)] == [
        "ON_OR_BEFORE", "ON_OR_BEFORE"]


@pytest.mark.parametrize("text,words,value,mod", [
    ("pls deliver next tomorrow b4 5pm", "next tomorrow b4 5pm", "2026-11-27T17:00", "BEFORE"),
    ("come tmrw b4 10am", "tmrw b4 10am", "2026-11-26T10:00", "BEFORE"),
    ("deliver on Friday latest 4pm", "on Friday latest 4pm", "2026-11-27T16:00", "ON_OR_BEFORE"),
    ("Friday no later than 4pm", "Friday no later than 4pm", "2026-11-27T16:00", "ON_OR_BEFORE"),
    ("tomorrow until 6pm", "tomorrow until 6pm", "2026-11-26T18:00", "ON_OR_BEFORE"),
    ("tomorrow, b4 noon", "tomorrow, b4 noon", "2026-11-26T12:00", "BEFORE"),
    ("Monday b4 evening", "Monday b4 evening", "2026-11-30TEV", "BEFORE"),
])
def test_a_deadline_time_after_a_day_is_that_days_deadline(text, words, value, mod):
    (m,) = extract_times(text, anchor=A)
    assert (m.text, m.value, m.mod) == (words, value, mod)


def test_a_deadline_word_does_not_join_a_time_to_a_later_day():
    got = extract_times("open 9am until Friday", anchor=A)
    assert [m.text for m in got] == ["9am", "Friday"]
