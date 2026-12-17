# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""A language model reads what a time expression means; code works out the date.

This is the model hook behind ``arche.time.extract_times(text, anchor=...,
read=...)``. Unlike ``propose=`` (:mod:`arche.llm.temporal`), the model reads
the whole text and decides; the rules check and compute.

**The model never works out a date.** For each expression it names steps from a
closed list: "the coming Friday", "3 weeks on", "the first week of that month",
"the day item 2 is on". Code applies them to ``anchor``. A calendar date is
taken as the model read it from the text. What is checked:

* the expression must be in the text word for word, or it is dropped (a
  **violation**), and so is one whose steps cannot be computed;
* a clock time the rules can read in the expression's own words ("5pm",
  "saa mbili asubuhi") is the rules' reading, not the model's; one that
  contradicts the digits in the expression is dropped;
* a day the rules find two readings for ("12/07/2026", "next weekend") is
  marked ambiguous, with both readings, whatever the model said.

Which day an expression belongs to, and what an idiom means, is the model's
judgment, not a check.
"""

from __future__ import annotations

import calendar
import datetime as _dt
from collections.abc import Callable
from typing import Any

from arche.llm.spatial import _ask, _digest, _stands
from arche.llm.temporal import LLMTimeExtraction
from arche.time._extract import TimeMention

_READER_PROMPT = """You read one short text and say what each time expression in it means. A program does the calendar work: you never
work out a date yourself. You are told when the text was written.

The text may be English, Nigerian Pidgin, Swahili, Yoruba, Hausa or a mix. List every expression that says when, how
long or how often, in text order, also words that point back ("then", "that day") and named days. Leave out numbers that
are not times (rooms, prices, scores, phone lines). Put a day and its clock time in one item when they stand together
("Friday 5pm", "tomorrow morning"). When other words stand between them, they are two items, and the clock time counts
from the day's item. Put a span in one item ("Monday to Friday", "9-5", "from 3 to 10 May"), but days in a list are one
item each: "every Tuesday and Thursday at 6" is "every Tuesday" and "Thursday at 6", both repeats at 6.

Each item:
{"text": the words copied exactly, without a leading by, before, after, until, since, from, around,
 "limit": null, "by" (by, until, no later than, within, due), "before", "after", "from" (from, since, starting), or "around",
 "kind": "point" (a day, a time, a week, a month ...), "range", "length" (for two weeks), or "repeat" (every Friday),
 "start": POINT, "end": POINT for a range only, "other": POINT only if a careful reader really could not tell which of
 two is meant ("next Friday" said on a Monday; "at 8" with nothing to settle morning or evening; 3/12),
 "n": number and "unit": for a length or a repeat, "on": for a repeat, {"weekday": ...} or {"monthday": n} or {"clock": ...} or {"part": ...}}

POINT is {"base": ..., "steps": [...], "clock": ..., "part": ..., "edge": ...}. Leave out what does not apply.

base, what it counts from:
- "written": the moment of writing. Use it for today, tomorrow, weekdays, dates, and everything not listed below.
- a number, the place in your list (the first is 1) of the item whose day it belongs to or counts from, earlier or later
  in the list: "two days later", "then", "a week after the launch, which is on the 9th", or a clock time whose day was given earlier ("The meeting is on Friday. Doors open at 7": 7 belongs to Friday).
- "unknown": it counts from something the text gives no date for ("30 days after delivery", "this term").

steps, applied one after another:
- {"add": n, "unit": "minute|hour|day|working_day|week|month|year"}: n may be negative. Today is add 0 day, tomorrow 1,
  yesterday -1, "next tomorrow" 2, "in 3 weeks" 3 week.
- {"weekday": "friday", "which": ...}: "coming" (the next one, today included; a bare weekday about the future),
  "last" (the latest one before; a bare weekday about the past), "this_week", "next_week", "last_week", or "after" /
  "before" (the first one strictly after or before the day reached so far, "the Monday after").
- {"month": 3, "day": 12, "year": 2026}: a calendar date as the text gives it. Leave out year if it is not written and add
  "when": "future" or "past" from the sense. Leave out day for a whole month; give only "day" for "the 15th"; give only
  "year" for a year. Named days with a fixed date go here too (Christmas Eve is 12, 24). For 3/12, use the order usual
  in the country the text comes from (US: month first).
- {"period": "week|weekend|month|quarter|year", "shift": 0}: this week is 0, next month 1, last year -1.
- {"nth": 1, "of": "week"} or {"nth": 4, "of": "thursday"}: the first week, the fourth Thursday, inside the month, quarter
  or year reached by the step before. Use -1 for the last one; "the final day" of a span is {"nth": -1, "of": "day"}.

clock: {"h": 0-23, "m": 0-59}, in the 24-hour clock, decided from the sense (dinner at 8 is 20). Swahili hours count from
sunrise: saa mbili asubuhi is 8, saa tatu usiku is 21. "Half seven" in British use is 19:30 or 7:30.
part: "morning", "afternoon", "evening" or "night" (tonight is night), only when the words say so and there is no clock time.
edge: "start", "middle" or "end", for early May, mid-June, the end of the month.

Examples.
Written Wednesday 4 March 2026, 10:00, Kenya. Text: "Tutaonana kesho saa tatu asubuhi. Bring the forms by then, or 2 days later."
[{"text": "kesho saa tatu asubuhi", "limit": null, "kind": "point", "start": {"base": "written", "steps": [{"add": 1, "unit": "day"}], "clock": {"h": 9, "m": 0}}},
 {"text": "then", "limit": "by", "kind": "point", "start": {"base": 1}},
 {"text": "2 days later", "limit": null, "kind": "point", "start": {"base": 1, "steps": [{"add": 2, "unit": "day"}]}}]
Written Monday 6 July 2026, 09:00, Britain. Text: "Surgery's shut from the last week of August to 4 September, then Mon-Fri 8-5. Closed every second Friday for two hours."
[{"text": "the last week of August to 4 September", "limit": null, "kind": "range", "start": {"base": "written", "steps": [{"month": 8, "when": "future"}, {"nth": -1, "of": "week"}]}, "end": {"base": "written", "steps": [{"month": 9, "day": 4, "when": "future"}]}},
 {"text": "Mon-Fri 8-5", "limit": null, "kind": "repeat", "n": 1, "unit": "week", "on": {"weekday": "weekdays", "clock": {"h": 8, "m": 0}}},
 {"text": "every second Friday", "limit": null, "kind": "repeat", "n": 2, "unit": "week", "on": {"weekday": "friday"}},
 {"text": "two hours", "limit": null, "kind": "length", "n": 2, "unit": "hour"}]

Answer with the JSON array only. No time expression: []"""  # noqa: E501

_COUNTRY = {"NG": "Nigeria", "GB": "Britain", "UK": "Britain", "KE": "Kenya", "GH": "Ghana",
            "ZA": "South Africa", "US": "the USA"}
_WD = {w: i for i, w in enumerate(
    ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))}
_LIMIT = {"by": "ON_OR_BEFORE", "before": "BEFORE", "after": "AFTER", "from": "ON_OR_AFTER",
          "around": "APPROX"}
_EDGE = {"start": "START", "middle": "MID", "end": "END"}
_PART = {"morning": (6, 12, "TMO"), "afternoon": (12, 17, "TAF"), "evening": (17, 21, "TEV"),
         "night": (21, 30, "TNI")}
_CODE = {"minute": "TM", "hour": "TH", "day": "D", "working_day": "BD", "week": "W",
         "fortnight": "W", "month": "M", "quarter": "M", "year": "Y"}
DAY, MIN = _dt.timedelta(days=1), _dt.timedelta(minutes=1)
_NO_ANCHOR = _dt.datetime(2000, 1, 1)
_FAILS = (KeyError, ValueError, TypeError, IndexError, AttributeError, OverflowError)


class _BadAnswerError(ValueError):
    """An answer the calendar cannot compute."""


def build_time_reader_messages(
    text: str, anchor: _dt.datetime | None = None, jurisdiction: str | None = None
) -> list[dict[str, str]]:
    """Build the chat messages ``extract_times(text, read=...)`` sends.

    Parameters
    ----------
    text : str
        The text to read. It goes in the user message, unchanged.
    anchor : datetime, optional
        When the text was written. The model is told it so that it can tell the
        coming Friday from the last one; it is asked not to work out dates.
    jurisdiction : str, optional
        A country code (``"KE"``), which settles the order of 3/12 and words
        such as "half seven".

    Returns
    -------
    list of dict
        A system message with the instructions, then the user message.

    Examples
    --------
    >>> from datetime import datetime
    >>> from arche.llm import build_time_reader_messages
    >>> messages = build_time_reader_messages("See you at 5.", datetime(2026, 3, 4, 10), "KE")
    >>> print(messages[1]["content"])
    Written Wednesday 4 March 2026, 10:00, Kenya. Text:
    See you at 5.
    """
    code = (jurisdiction or "").upper()
    country = _COUNTRY.get(code, f"country {code}" if code else "country not known")
    when = (f"{anchor:%A} {anchor.day} {anchor:%B %Y, %H:%M}" if anchor is not None
            else "at a time that is not known")
    return [{"role": "system", "content": _READER_PROMPT},
            {"role": "user", "content": f"Written {when}, {country}. Text:\n{text}"}]


# ── the calendar ─────────────────────────────────────────────────────────────


def _mid(d: _dt.date) -> _dt.datetime:
    return _dt.datetime(d.year, d.month, d.day)


def _months(d: _dt.date, n: int) -> _dt.date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return _dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def _span(kind: str, d: _dt.date) -> tuple[_dt.datetime, _dt.datetime]:
    """The week, weekend, month, quarter or year holding ``d``."""
    if kind in ("week", "weekend"):
        mon = d - DAY * d.weekday()
        return _mid(mon + DAY * (5 if kind == "weekend" else 0)), _mid(mon + 7 * DAY)
    size = {"month": 1, "quarter": 3, "year": 12}[kind]
    a = _dt.date(d.year, (d.month - 1) // size * size + 1, 1)
    return _mid(a), _mid(_months(a, size))


def _step(s: dict, lo: _dt.datetime, hi: _dt.datetime,
          grain: str) -> tuple[_dt.datetime, _dt.datetime, str]:
    """One step of the closed list, applied to the interval reached so far."""
    d = lo.date()
    if "add" in s:
        n, u = int(s["add"]), str(s.get("unit", "day")).rstrip("s")
        if u in ("minute", "hour"):
            t = (lo + _dt.timedelta(**{u + "s": n})).replace(second=0)
            return t, t + MIN, "minute"
        if u == "working_day":
            left = abs(n)
            while left:
                d += DAY if n > 0 else -DAY
                left -= d.weekday() < 5
        elif u in ("month", "year"):
            d = _months(d, n * (12 if u == "year" else 1))
        elif u in ("day", "week", "fortnight"):
            d += DAY * n * {"day": 1, "week": 7, "fortnight": 14}[u]
        else:
            raise _BadAnswerError(f"unit {u}")
        return _mid(d), _mid(d) + DAY, "day"
    if "weekday" in s:
        w, which = _WD[str(s["weekday"]).lower()], s.get("which", "coming")
        monday = d - DAY * d.weekday()
        if which in ("this_week", "next_week", "last_week"):
            d = monday + DAY * (w + {"this_week": 0, "next_week": 7, "last_week": -7}[which])
        elif which == "coming":
            d += DAY * ((w - d.weekday()) % 7)
        elif which == "after":
            d = (hi - MIN).date()
            d += DAY * ((w - d.weekday()) % 7 or 7)
        elif which in ("last", "before"):
            d -= DAY * ((d.weekday() - w) % 7 or 7)
        else:
            raise _BadAnswerError(f"which {which}")
        return _mid(d), _mid(d) + DAY, "day"
    if "nth" in s:
        n, of = int(s["nth"]), str(s.get("of", "")).lower().rstrip("s")
        if of in _WD:
            days = [x for k in range((hi - lo).days) if (x := lo + DAY * k).weekday() == _WD[of]]
        elif of == "day":
            days = [lo + DAY * k for k in range((hi - lo).days)]
        elif of in ("week", "weekend"):
            mon = lo - DAY * lo.weekday()
            weeks = [mon + 7 * DAY * k for k in range(60)]
            days = [x + DAY * (5 if of == "weekend" else 0)
                    for x in weeks if x < hi and x + 7 * DAY > lo]
            x = days[n - 1 if n > 0 else n]
            return x, x + DAY * (2 if of == "weekend" else 7), of
        elif of in ("month", "quarter", "half"):
            size = {"month": 1, "quarter": 3, "half": 6}[of]
            firsts = (_mid(_months(lo.date(), k)) for k in range(0, 12, size))
            days = [x for x in firsts if x < hi]
            x = days[n - 1 if n > 0 else n]
            return x, _mid(_months(x.date(), size)), of
        else:
            raise _BadAnswerError(f"nth of {of}")
        x = days[n - 1 if n > 0 else n]
        return x, x + DAY, "day"
    if "period" in s:
        p, n = str(s["period"]).lower(), int(s.get("shift", 0))
        if p in ("week", "weekend"):
            d += 7 * n * DAY
        else:
            d = _months(d.replace(day=1), n * {"month": 1, "quarter": 3, "year": 12}[p])
        return (*_span(p, d), p)
    if {"month", "day", "year"} & set(s):
        y, m, day = s.get("year"), s.get("month"), s.get("day")
        when = s.get("when")
        if y is not None and int(y) < 100:
            y = 2000 + int(y)
        if m is None and day is None:
            return (*_span("year", _dt.date(int(y), 1, 1)), "year")
        if day is None:
            if y is None:
                y = d.year
                if when == "past":
                    y -= int(m) > d.month
                else:
                    y += int(m) < d.month
            return (*_span("month", _dt.date(int(y), int(m), 1)), "month")
        if m is None:
            for k in ((0, -1, -2) if when == "past" else (0, 1, 2)):
                x = _months(d.replace(day=1), k)
                if int(day) <= calendar.monthrange(x.year, x.month)[1]:
                    x = x.replace(day=int(day))
                    if (x <= d) if when == "past" else (x >= d):
                        return _mid(x), _mid(x) + DAY, "day"
            raise _BadAnswerError("no such day")
        if y is None:
            for yy in ((d.year, d.year - 1, d.year - 2, d.year - 3, d.year - 4) if when == "past"
                       else (d.year, d.year + 1, d.year + 2, d.year + 3, d.year + 4)):
                try:
                    x = _dt.date(yy, int(m), int(day))
                except ValueError:
                    continue
                if (x <= d) if when == "past" else (x >= d):
                    return _mid(x), _mid(x) + DAY, "day"
            raise _BadAnswerError("no such date")
        x = _dt.date(int(y), int(m), int(day))
        return _mid(x), _mid(x) + DAY, "day"
    raise _BadAnswerError(f"step {sorted(s)}")


class _Days:
    """The day each item is on, worked out when another item asks, in either direction."""

    def __init__(self, items: list, anchor: _dt.datetime | None):
        self.items, self.anchor, self.open = items, anchor, set()

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, k: int) -> dict | None:
        it = self.items[k]
        if k in self.open or not isinstance(it, dict) or it.get("kind") not in ("point", "range"):
            return None  # counts from itself, or from something that is not a day
        self.open.add(k)
        try:
            a = _point(it["start"], self)
            if it["kind"] == "range" and a:
                b = _point(it["end"], self)
                return b and {**a, "hi": b["lo"] if b["grain"] == "minute" else b["hi"]}
            return a
        finally:
            self.open.discard(k)


def _point(p: dict, days: _Days) -> dict | None:
    """``{lo, hi, grain, value, mod}``, or None when the text gives nothing to count from."""
    base, steps = p.get("base", "written"), p.get("steps") or []
    if base == "unknown":
        return None
    if base == "written":
        start = days.anchor
        if start is None:
            if not steps or steps[0].get("year") is None:
                return None  # no anchor, no date
            start = _NO_ANCHOR
        lo = start.replace(second=0, microsecond=0)
        hi, grain = lo + MIN, "minute"
        steps = steps or [{"add": 0, "unit": "day"}]
    else:
        k = int(base) - 1
        b = days[k] if 0 <= k < len(days) else None
        if b is None:
            return None
        lo, hi, grain = b["lo"], b["hi"], b["grain"]
    for s in steps:
        lo, hi, grain = _step(s, lo, hi, grain)
    mod = _EDGE.get(p.get("edge"))
    if p.get("clock"):
        h, m = _clock(p["clock"])
        lo = _mid(lo.date()) + _dt.timedelta(hours=h, minutes=m)
        hi, grain = lo + MIN, "minute"
    elif p.get("part"):
        a, b, code = _PART[p["part"]]
        day = _mid(lo.date())
        return {"lo": day + _dt.timedelta(hours=a), "hi": day + _dt.timedelta(hours=b),
                "grain": "part", "value": day.date().isoformat() + code, "mod": mod}
    return {"lo": lo, "hi": hi, "grain": grain, "value": _value(lo, grain), "mod": mod}


def _clock(c: dict) -> tuple[int, int]:
    h, m = int(c["h"]), int(c.get("m") or 0)
    if not (0 <= h <= 24 and 0 <= m < 60):
        raise _BadAnswerError("no such clock time")
    return h, m


def _value(lo: _dt.datetime, grain: str) -> str:
    if grain == "minute":
        return lo.strftime("%Y-%m-%dT%H:%M")
    if grain in ("week", "weekend"):
        y, w, _ = lo.isocalendar()
        return f"{y}-W{w:02d}" + ("-WE" if grain == "weekend" else "")
    return {"month": lo.strftime("%Y-%m"), "quarter": f"{lo.year}-Q{(lo.month + 2) // 3}",
            "year": str(lo.year), "half": f"{lo.year}-H{1 if lo.month < 7 else 2}"}.get(
                grain, lo.strftime("%Y-%m-%d"))


def _iso(t: _dt.datetime, fine: bool) -> str:
    return t.strftime("%Y-%m-%dT%H:%M" if fine else "%Y-%m-%d")


def _length(n, unit: str) -> str:
    u = str(unit).lower().rstrip("s").replace(" ", "_")
    n = n * {"fortnight": 2, "quarter": 3}.get(u, 1)
    if u == "hour" and n % 1 == 0.5:
        return f"PT{int(n)}H30M" if n > 1 else "PT30M"
    n = int(n) if float(n).is_integer() else n
    c = _CODE[u]
    return f"PT{n}{c[1]}" if c[0] == "T" else f"P{n}{c}"


def _repeat(it: dict) -> str:
    on = it.get("on") or {}
    if on.get("weekday"):
        w = str(on["weekday"]).lower().rstrip("s")
        stem = (f"XXXX-WXX-{_WD[w] + 1}" if w in _WD
                else "XXXX-WXX-WE" if "end" in w else "XXXX-WXX-WD")
    elif on.get("monthday"):
        stem = f"XXXX-XX-{int(on['monthday']):02d}"
    elif on.get("clock") or on.get("part"):
        stem = "XXXX-XX-XX"
    else:
        return _length(it.get("n") or 1, it.get("unit") or "day")
    if on.get("clock"):
        h, m = _clock(on["clock"])
        return f"{stem}T{h:02d}:{m:02d}"
    return stem + (_PART[on["part"]][2] if on.get("part") in _PART else "")


# ── reading ──────────────────────────────────────────────────────────────────


def _checked_clock(words: str, c: dict) -> dict:
    """The clock time, as the rules read it in the expression's own words where they can."""
    from arche.time import extract_times

    h, m = _clock(c)
    reads: list[list[str]] = []
    for x in extract_times(words, anchor=_NO_ANCHOR):
        one = x.start and "T" in x.start and x.type in ("time", "datetime") and x.end == _iso(
            _dt.datetime.fromisoformat(x.start) + MIN, True)
        if one:
            reads.append([s[11:] for s, _ in x.alternatives] or [x.start[11:]])
    if len(reads) != 1:
        return {"h": h, "m": m}
    if len(reads[0]) == 1:
        return {"h": int(reads[0][0][:2]), "m": int(reads[0][0][3:])}
    if f"{h % 24:02d}:{m:02d}" not in reads[0]:
        raise _BadAnswerError("the clock time is not the one in the words")
    return {"h": h, "m": m}


def _offset(p: dict) -> dict[str, int] | None:
    steps = p.get("steps") or []
    if len(steps) == 1 and "add" in steps[0]:
        unit = str(steps[0].get("unit", "day")).rstrip("s")
        return {f"{unit}s": int(steps[0]["add"])}
    return None


def _relative(p: dict, n: int) -> str | None:
    base = p.get("base", "written")
    if base == "unknown":
        return "event"
    if base != "written":
        return "previous" if int(base) <= n else "following"
    dated = any({"month", "day", "year"} & set(s) for s in p.get("steps") or [])
    return None if dated else "anchor"


def _mention(it: dict, n: int, days: _Days, span: tuple[int, int],
             ruled: list[TimeMention]) -> TimeMention:
    kind, words = it.get("kind"), it["text"]
    mod = _LIMIT.get(it.get("limit"))
    start = end = value = offset = rel = None
    alts: tuple = ()
    if kind == "length":
        typ = "duration"
        value = _length(it["n"], it["unit"]) if it.get("n") else None
    elif kind == "repeat":
        typ, value = "set", _repeat(it)
    elif kind == "range":
        typ = "range"
        a, b = _point(it["start"], days), _point(it["end"], days)
        if a and b:
            fine = a["grain"] in ("minute", "part") or b["grain"] in ("minute", "part")
            stop = b["lo"] if b["grain"] == "minute" else b["hi"]
            if stop <= a["lo"] and b["grain"] == "minute":
                stop += DAY  # "10pm to 2am"
                b = {**b, "value": _value(stop, "minute")}
            elif stop <= a["lo"] and any("weekday" in s for s in it["end"].get("steps") or []):
                stop += 7 * DAY  # "Monday to Friday", said on a Wednesday
                b = {**b, "value": _value(b["lo"] + 7 * DAY, b["grain"])}
            if stop <= a["lo"]:
                raise _BadAnswerError("the end is before the start")
            start, end = _iso(a["lo"], fine), _iso(stop, fine)
            value = f"{a['value']}/{b['value']}"
    elif kind == "point":
        p = dict(it["start"])
        if p.get("clock"):
            p["clock"] = _checked_clock(words, p["clock"])
        days.items[n] = {**it, "start": p}
        offset, rel = _offset(p), _relative(p, n)
        a = _point(p, days)
        alone = not p.get("steps") and p.get("base", "written") == "written"
        typ = ("time" if alone else "datetime") if p.get("clock") or p.get("part") else "date"
        if a:
            fine = a["grain"] in ("minute", "part")
            if fine and typ == "date":
                typ = "datetime"
            start, end = _iso(a["lo"], fine), _iso(a["hi"], fine)
            value, mod = a["value"], mod or a["mod"]
            b = _point(it["other"], days) if it.get("other") else None
            if b and b["lo"] != a["lo"]:
                alts = ((start, end), (_iso(b["lo"], fine), _iso(b["hi"], fine)))
            elif not fine:
                # A day the rules read two ways stays ambiguous: 12/07, next weekend.
                both = next((m.alternatives for m in ruled if m.ambiguous
                             and m.span[0] < span[1] and span[0] < m.span[1]), ())
                if (start, end) in both:
                    alts = ((start, end), *(x for x in both if x != (start, end)))
        elif p.get("clock"):
            h, m = _clock(p["clock"])
            value = f"T{h:02d}:{m:02d}"
        elif p.get("part"):
            value = _PART[p["part"]][2]
    else:
        raise _BadAnswerError(f"kind {kind!r} is not one of length, point, range, repeat")
    return TimeMention(
        text=words, span=span, type=typ, value=value, start=start, end=end, mod=mod,
        ambiguous=bool(alts), alternatives=alts, offset=offset, relative_to=rel,
        confidence=0.6 if alts else 0.8, language="und")


def _read_times(
    text: str,
    ruled: list[TimeMention],
    anchor: _dt.datetime | None,
    *,
    jurisdiction: str | None = None,
    config: Any = None,
    complete_fn: Callable[[list[dict[str, str]]], str] | None = None,
) -> LLMTimeExtraction:
    """Ask the model what each expression means, check it, and compute the dates."""
    messages = build_time_reader_messages(text, anchor, jurisdiction)
    items, model = _ask(messages, config, complete_fn, "")
    days = _Days(list(items), anchor)
    mentions: list[TimeMention] = []
    violations: list[str] = []
    at = 0
    for n, it in enumerate(items):
        if not isinstance(it, dict) or not isinstance(it.get("text"), str):
            violations.append(f"answer[{n}]: not an object with 'text'")
            continue
        stands = _stands(text, it["text"])
        if not stands:
            violations.append(f"answer[{n}]: the words are not in the text")
            continue
        span = next((x for x in stands if x[0] >= at), stands[0])
        if any(span[0] < m.span[1] and m.span[0] < span[1] for m in mentions):
            violations.append(f"answer[{n}]: overlaps an expression already read")
            continue
        at = span[1]
        days.open = {n}
        try:
            mentions.append(_mention(it, n, days, span, ruled))
        except _FAILS as exc:
            why = str(exc) if isinstance(exc, _BadAnswerError) else "its steps cannot be computed"
            violations.append(f"answer[{n}] ({it['text'][:32]!r}): {why}")
    mentions.sort(key=lambda m: m.span)
    return LLMTimeExtraction(mentions=mentions, violations=violations, model=model,
                             prompt_sha256=_digest(messages))


__all__ = ["build_time_reader_messages"]
