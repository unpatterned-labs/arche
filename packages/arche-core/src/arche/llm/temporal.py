# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""A language model proposes time expressions; the rules compute and verify them.

This is the model hook behind ``arche.time.extract_times(text, anchor=...,
propose=...)``. The rules run first. The model is shown what they found and
asked only for what they missed, or for a found expression it can complete
from the words next to it ("tonight" read, "around eight" dropped).

**The model never writes a date.** It points at the text: a verbatim span, the
numbers in it, a weekday or month it names, and the words that set the part of
the day ("tonight", "pm", "usiku") or a deadline ("by", "before"). The rules
then check each part and compute the date from the anchor:

* the span must be a verbatim substring of the text, or the proposal is
  dropped (a **violation**);
* every number used must be written in the span, as digits or as a word
  ("eight", "saa mbili"); a weekday, month or day word must be in the span; a
  number or day word that is not there is a violation;
* a part-of-day cue and a deadline cue must be in the text, next to the span,
  and their meaning comes from the rules' own tables, not from the model. A cue
  that fails is dropped from the reading (a **downgrade**): a clock time with no
  supported part of day keeps both its morning and its evening reading, as the
  rules do on their own.

The rules' own mentions always stand. A verified proposal is added where the
rules found nothing, or completes one rule mention with a clock time it lacked,
on the same day ("tonight" becomes "tonight around eight").
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from arche.llm.providers import _unwrap_list
from arche.time._extract import (
    _DAY_WORDS,
    _DAY_WORDS_PLAIN,
    _MOD,
    _MONTHS,
    _NUM_WORDS,
    _SW_NUMS,
    _SW_WEEKDAYS,
    _WD_FORMS,
    TimeMention,
)

_FENCE = re.compile(r"^```[a-zA-Z]*\n|\n```$")
_D = _dt.timedelta

# What a part-of-day cue means for a 1-12 clock hour. The model names the cue;
# this table, not the model, says which half of the day it is.
_AM_CUES = frozenset({"am", "a.m.", "a.m", "morning", "mrng", "asubuhi", "safe", "da safe"})
_PM_CUES = frozenset(
    {
        "pm",
        "p.m.",
        "p.m",
        "afternoon",
        "evening",
        "tonight",
        "tonite",
        "night",
        "noon",
        "midday",
        "mchana",
        "alasiri",
        "jioni",
        "usiku",
        "rana",
        "yamma",
        "dare",
        "da rana",
        "da yamma",
        "da dare",
    }
)
_NIGHT_CUES = frozenset({"night", "tonight", "tonite", "usiku", "dare", "da dare"})
_MARKS = {**_MOD, "ish": "APPROX", "roughly": "APPROX"}
_WHICH = {"next": ("next", "coming"), "last": ("last", "past", "previous"), "this": ("this",)}
_UNITS = {
    "minute": ("TM", ("minute", "minutes", "min", "mins", "dakika")),
    "hour": ("TH", ("hour", "hours", "hr", "hrs", "saa")),
    "day": ("D", ("day", "days", "siku", "kwana")),
    "week": ("W", ("week", "weeks", "wk", "wks", "wiki")),
    "month": ("M", ("month", "months", "mwezi", "miezi")),
    "year": ("Y", ("year", "years", "yr", "yrs", "mwaka", "miaka")),
}
_ORDINALS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "twentieth": 20,
    "thirtieth": 30,
}
_WEEKDAY_WORDS = {**_WD_FORMS, **_SW_WEEKDAYS}
_ADJACENT = 16  # characters a cue may sit outside the span


def build_times_messages(text: str, found: list[TimeMention]) -> list[dict[str, str]]:
    """Build the chat messages that ask a model for the time expressions the rules missed.

    Parameters
    ----------
    text : str
        The text being read.
    found : list of TimeMention
        What the rules found; the model is shown their words and asked not to
        repeat them unless it can complete one.

    Returns
    -------
    list of dict
        A system message describing the closed form and its rules, and a user
        message with what was found and the text. The anchor is never sent:
        the model is not asked to compute a date.

    Examples
    --------
    >>> from arche.llm.temporal import build_times_messages
    >>> messages = build_times_messages("Come at 8.", [])
    >>> [m["role"] for m in messages]
    ['system', 'user']
    >>> "You never write a date." in messages[0]["content"]
    True
    """
    system = (
        "You find time expressions in text that a rule-based reader missed or read only in part.\n"
        "You never write a date. You point at words in the text, and code computes the date.\n\n"
        "For each expression, emit one object:\n"
        '  {"text": "<verbatim substring>",\n'
        '   "day": {"weekday": "<name>", "which": "this|next|last|null"}\n'
        '          | {"day": <n>, "month": <n or name>, "year": <n or null>}\n'
        '          | {"days_from_anchor": <n>} | null,\n'
        '   "clock": {"hour": <0-23>, "minute": <0-59>} | null,\n'
        '   "part_cue": "<verbatim word for morning/evening/night: tonight, pm, usiku>"'
        " | null,\n"
        '   "duration": {"amount": <n>, "unit": "minute|hour|day|week|month|year"} | null,\n'
        '   "mark_cue": "<verbatim word that makes it a limit: by, before, since, around>"'
        " | null}\n\n"
        "Rules:\n"
        "- text, part_cue and mark_cue MUST be verbatim from the input, next to the expression.\n"
        "- Every number you give must be written in the text, as digits or words.\n"
        "- Give hour as written (8 for 'eight'); do not turn it into 20. The part_cue decides.\n"
        "- If nothing in the text says morning or evening, give part_cue null. Do not guess.\n"
        "- Do not repeat an expression already found, unless you complete it\n"
        "  with words next to it.\n"
        "Respond with a JSON array only."
    )
    already = [m.text for m in found]
    user = f"Already found: {json.dumps(already, ensure_ascii=False)}\n\nText:\n{text}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


@dataclass
class LLMTimeExtraction:
    """What a model proposed for :func:`arche.time.extract_times`, after verification.

    Attributes
    ----------
    mentions : list of TimeMention
        The proposals that passed, as :class:`~arche.time.TimeMention` with the
        date computed by the rules.
    violations : list of str
        Proposals dropped: a span not in the text, a number or word not in the
        span, a malformed object.
    downgrades : list of str
        Proposals kept with a cue removed: a part of day or a deadline word that
        is not next to the span, or that the rules do not read that way.
    superseded : list of str
        Proposals dropped because a rule mention already covers them.
    model, prompt_sha256 : str
        Which model proposed, and the digest of the exact prompt.

    Examples
    --------
    >>> import json
    >>> from arche.time import extract_times
    >>> def model(messages):
    ...     return json.dumps([{"text": "eight in the evening", "clock": {"hour": 8},
    ...                         "part_cue": "evening"},
    ...                        {"text": "at 9 tomorrow", "clock": {"hour": 9}}])
    >>> found = extract_times("Ring me at eight in the evening.", anchor="2026-11-27T10:00",
    ...                       propose=model)
    >>> [(m.text, m.value) for m in found]
    [('eight in the evening', '2026-11-27T20:00')]
    >>> found.proposal.violations
    ["proposal[1] ('at 9 tomorrow'): span is not a verbatim substring of the text"]
    """

    mentions: list[TimeMention]
    violations: list[str] = field(default_factory=list)
    downgrades: list[str] = field(default_factory=list)
    superseded: list[str] = field(default_factory=list)
    model: str = ""
    prompt_sha256: str = ""

    def pins(self) -> dict[str, Any]:
        """Provenance: the model and prompt behind the proposals, and that the
        proposal step is not reproducible (the verification step is)."""
        return {
            "time_extraction": {
                "model": self.model or "unknown",
                "prompt_sha256": self.prompt_sha256,
                "reproducible": False,
            }
        }


# ── verification helpers ─────────────────────────────────────────────────────


def _words(s: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:\.[^\W\d_]+\.?)?", s.casefold())


def _has_word(s: str, phrase: str) -> bool:
    p = re.escape(phrase.casefold()).replace(r"\ ", r"\s+")
    return re.search(rf"(?<![^\W\d_]){p}(?![^\W\d_])", s.casefold()) is not None


def _numbers_in(s: str) -> set[int]:
    """Every number the text writes, as digits or words (Swahili clock hours included)."""
    low = s.casefold()
    out = {int(d) for d in re.findall(r"\d+", low)}
    words = _words(low)
    for w in words:
        if w in _NUM_WORDS and w not in {"a", "an", "few"}:
            out.add(_NUM_WORDS[w])
        if w in _ORDINALS:
            out.add(_ORDINALS[w])
    for w, n in _SW_NUMS.items():
        if _has_word(low, w):
            out.add(n)
            if _has_word(low, "saa"):
                out.add((n + 6) % 12 or 12)  # Swahili hours count from sunrise
    if "half" in words:
        out.add(30)
    if "quarter" in words:
        out.update({15, 45})
    if {"noon", "midday"} & set(words):
        out.add(12)
    if "midnight" in words:
        out.update({0, 12})
    return out


def _cue_near(text: str, span: tuple[int, int], cue: str) -> tuple[int, int] | None:
    """Where ``cue`` sits in the span or next to it, or ``None``."""
    lo, hi = max(0, span[0] - _ADJACENT), min(len(text), span[1] + _ADJACENT)
    window = text[lo:hi].casefold()
    p = re.escape(cue.casefold().strip()).replace(r"\ ", r"\s+")
    # a cue may follow a digit ("8pm") but not sit inside a word ("pm" in "upmarket")
    for m in re.finditer(rf"(?<![^\W\d_]){p}(?![^\W\d_])", window):
        start, end = lo + m.start(), lo + m.end()
        if end <= span[0] and re.search(r"[.!?;\n]", text[end : span[0]]):
            continue
        if start >= span[1] and re.search(r"[.!?;\n]", text[span[1] : start]):
            continue
        return (start, end)
    return None


def _locate(text: str, frag: str, taken: list[tuple[int, int]]) -> tuple[int, int] | None:
    """The first verbatim occurrence of ``frag``, preferring one no rule mention already holds."""
    hits, at = [], text.find(frag)
    while at != -1 and frag:
        hits.append((at, at + len(frag)))
        at = text.find(frag, at + 1)
    if not hits:
        return None
    free = [h for h in hits if not any(t[0] <= h[0] and h[1] <= t[1] for t in taken)]
    return (free or hits)[0]


def _language(s: str) -> str:
    low = s.casefold()
    sw = (
        set(_SW_NUMS)
        | set(_SW_WEEKDAYS)
        | {
            "saa",
            "asubuhi",
            "mchana",
            "jioni",
            "usiku",
            "alasiri",
            "leo",
            "kesho",
            "jana",
            "siku",
            "wiki",
        }
    )
    if any(_has_word(low, w) for w in sw):
        return "sw"
    if any(_has_word(low, w) for w in _DAY_WORDS_PLAIN["ha"]) or re.search(
        r"\bda\s+(safe|rana|yamma|dare)\b", low
    ):
        return "ha"
    return "en"


# ── computing the reading ────────────────────────────────────────────────────


class _RejectError(Exception):
    pass


def _int(v: Any, what: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        raise _RejectError(f"{what} {v!r} is not a whole number") from None


def _need(n: int, nums: set[int], what: str) -> None:
    if n not in nums:
        raise _RejectError(f"{what} {n} is not written in the span")


def _day(
    spec: dict,
    span_text: str,
    nums: set[int],
    text: str,
    span: tuple[int, int],
    anchor: _dt.datetime | None,
    notes: list[str],
) -> tuple[list[_dt.date], str | None, dict | None]:
    """Candidate days (the first is the reading), a TIMEX value when there is no
    anchor, and an offset."""
    if "weekday" in spec:
        name = str(spec["weekday"]).casefold().rstrip(".")
        if name not in _WEEKDAY_WORDS:
            raise _RejectError(f"weekday {spec['weekday']!r} is not a weekday")
        wd = _WEEKDAY_WORDS[name]
        if not any(_has_word(span_text, w) for w, i in _WEEKDAY_WORDS.items() if i == wd):
            raise _RejectError(f"weekday {name!r} is not written in the span")
        which = spec.get("which") or None
        if which and not any(_cue_near(text, span, w) for w in _WHICH.get(str(which), ())):
            notes.append(
                f"which={which!r} has no word for it next to the span; read as the coming one"
            )
            which = None
        if anchor is None:
            return [], f"XXXX-WXX-{wd + 1}", None
        today = anchor.date()
        ahead = (wd - today.weekday()) % 7
        if which == "last":
            back = (today.weekday() - wd) % 7 or 7
            return [today - _D(days=back)], None, None
        if which == "next":
            first = today + _D(days=ahead or 7)
            return (
                [first, first + _D(days=7)],
                None,
                None,
            )  # "next Friday": this coming one or the one after
        return [today + _D(days=ahead)], None, None
    if "days_from_anchor" in spec:
        n = _int(spec["days_from_anchor"], "days_from_anchor")
        words = {**_DAY_WORDS, **_DAY_WORDS_PLAIN["ha"], **_DAY_WORDS_PLAIN["yo"]}
        by_word = any(v == n and _has_word(span_text, w) for w, v in words.items())
        by_count = abs(n) in nums and any(_has_word(span_text, u) for u in _UNITS["day"][1])
        if not (by_word or by_count):
            raise _RejectError(f"days_from_anchor {n} has no day word or count in the span")
        if anchor is None:
            return [], None, {"days": n}
        return [anchor.date() + _D(days=n)], None, {"days": n}
    if "day" in spec:
        d = _int(spec["day"], "day")
        _need(d, nums, "day")
        month = spec.get("month")
        if isinstance(month, str) and not month.strip().isdigit():
            key = month.casefold().strip().rstrip(".")
            if key not in _MONTHS:
                raise _RejectError(f"month {month!r} is not a month")
            m = _MONTHS[key]
            if not any(_has_word(span_text, w) for w, i in _MONTHS.items() if i == m):
                raise _RejectError(f"month {month!r} is not written in the span")
        else:
            m = _int(month, "month")
            _need(m, nums, "month")
        y = spec.get("year")
        if y is not None:
            y = _int(y, "year")
            if y not in nums and y % 100 not in nums:
                raise _RejectError(f"year {y} is not written in the span")
        if y is None and anchor is None:
            return [], f"XXXX-{m:02d}-{d:02d}", None
        years = [y] if y is not None else [anchor.year - 1, anchor.year, anchor.year + 1]
        days = []
        for yy in years:
            with contextlib.suppress(ValueError):
                days.append(_dt.date(yy, m, d))
        if not days:
            raise _RejectError(f"{d}/{m} is not a real day")
        if y is None:  # no year written: the nearest occurrence
            days.sort(key=lambda x: abs((x - anchor.date()).days))
            days = days[:1]
        return days, None, None
    raise _RejectError("day has none of weekday, day, days_from_anchor")


def _hours(hour: int, part: str | None) -> list[int]:
    """The 24-hour readings of a written hour, given the part-of-day cue the rules accepted."""
    if hour == 0 or hour > 12:
        return [hour]
    if part in _AM_CUES:
        return [hour % 12]
    if part in _NIGHT_CUES and hour <= 5:
        return [hour]  # "2 at night" is 02:00
    if part in _PM_CUES:
        return [hour % 12 + 12]
    return [hour % 12, hour % 12 + 12]


def _verify(
    prop: dict,
    text: str,
    anchor: _dt.datetime | None,
    taken: list[tuple[int, int]],
    notes: list[str],
) -> TimeMention:
    frag = str(prop.get("text", ""))
    span = _locate(text, frag, taken)
    if span is None:
        raise _RejectError("span is not a verbatim substring of the text")
    st = text[span[0] : span[1]]
    nums = _numbers_in(st)
    cues: list[str] = []

    mod = None
    if prop.get("mark_cue"):
        cue = str(prop["mark_cue"]).casefold().strip()
        if cue not in _MARKS:
            notes.append(f"mark_cue {cue!r} is not a cue the rules read as a limit; dropped")
        elif _cue_near(text, span, cue) is None:
            notes.append(f"mark_cue {cue!r} is not next to the span; dropped")
        else:
            mod, _ = _MARKS[cue], cues.append(cue)

    lang = _language(st)
    if prop.get("duration"):
        dur = prop["duration"]
        unit = str(dur.get("unit", "")).casefold().rstrip("s")
        if unit not in _UNITS:
            raise _RejectError(f"duration unit {dur.get('unit')!r} is not one of {sorted(_UNITS)}")
        code, forms = _UNITS[unit]
        if not any(_has_word(st, f) for f in forms):
            raise _RejectError(f"no word for {unit!r} in the span")
        n = _int(dur.get("amount"), "amount")
        if n not in nums and not (n == 1 and re.search(r"(?i)\b(a|an|one)\b", st)):
            raise _RejectError(f"amount {n} is not written in the span")
        value = f"PT{n}{code[1]}" if code.startswith("T") else f"P{n}{code}"
        return TimeMention(
            text=st,
            span=span,
            type="duration",
            value=value,
            mod=mod,
            cue=" ".join(cues) or None,
            confidence=0.6,
            language=lang,
        )

    part = None
    if prop.get("part_cue"):
        cue = str(prop["part_cue"]).casefold().strip()
        if cue not in _AM_CUES | _PM_CUES:
            notes.append(f"part_cue {cue!r} is not a part of day the rules read; dropped")
        elif _cue_near(text, span, cue) is None:
            notes.append(f"part_cue {cue!r} is not next to the span; dropped")
        else:
            part = cue
            cues.append(cue)

    days: list[_dt.date] = []
    nodate_value, offset = None, None
    if prop.get("day"):
        if not isinstance(prop["day"], dict):
            raise _RejectError("day is not an object")
        days, nodate_value, offset = _day(prop["day"], st, nums, text, span, anchor, notes)
    clock = prop.get("clock")
    if not clock and not prop.get("day"):
        raise _RejectError("neither day, clock nor duration given")

    if not clock:
        if not days:
            return TimeMention(
                text=st,
                span=span,
                type="date",
                value=nodate_value,
                mod=mod,
                offset=offset,
                relative_to="anchor" if offset else None,
                cue=" ".join(cues) or None,
                confidence=0.6,
                language=lang,
            )
        iv = [(d.isoformat(), (d + _D(days=1)).isoformat()) for d in days]
        return TimeMention(
            text=st,
            span=span,
            type="date",
            value=iv[0][0],
            start=iv[0][0],
            end=iv[0][1],
            mod=mod,
            ambiguous=len(iv) > 1,
            alternatives=tuple(iv) if len(iv) > 1 else (),
            offset=offset,
            relative_to="anchor" if offset else None,
            cue=" ".join(cues) or None,
            confidence=0.5 if len(iv) > 1 else 0.6,
            language=lang,
        )

    hour = _int(clock.get("hour"), "hour")
    minute = _int(clock.get("minute", 0) or 0, "minute")
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise _RejectError(f"{hour}:{minute:02d} is not a clock time")
    if hour not in nums and not (hour == 12 and _numbers_in(st) & {12}):
        raise _RejectError(f"hour {hour} is not written in the span")
    if minute:
        _need(minute, nums, "minute")
    hours = _hours(hour, part)
    if anchor is None:
        hh = hours[0]
        return TimeMention(
            text=st,
            span=span,
            type="datetime" if prop.get("day") else "time",
            value=f"T{hh:02d}:{minute:02d}",
            mod=mod,
            ambiguous=len(hours) > 1,
            offset=offset,
            relative_to="anchor" if offset else None,
            cue=" ".join(cues) or None,
            confidence=0.5 if len(hours) > 1 else 0.6,
            language=lang,
        )
    readings: list[_dt.datetime] = []
    for d in days or [anchor.date()]:
        for h in hours:
            t = _dt.datetime.combine(d, _dt.time(h, minute))
            if not days and t < anchor:  # a clock time on its own is the next one to come
                t += _D(days=1)
            readings.append(t)
    if not days and len(readings) > 1:
        readings.sort()
    iv = [
        (t.strftime("%Y-%m-%dT%H:%M"), (t + _D(minutes=1)).strftime("%Y-%m-%dT%H:%M"))
        for t in readings
    ]
    return TimeMention(
        text=st,
        span=span,
        type="datetime" if prop.get("day") else "time",
        value=iv[0][0],
        start=iv[0][0],
        end=iv[0][1],
        mod=mod,
        ambiguous=len(iv) > 1,
        alternatives=tuple(iv) if len(iv) > 1 else (),
        offset=offset,
        relative_to="anchor" if offset else None,
        cue=" ".join(cues) or None,
        confidence=0.5 if len(iv) > 1 else 0.6,
        language=lang,
    )


def _has_clock(m: TimeMention) -> bool:
    return bool(m.value) and re.search(r"T\d\d:\d\d", m.value) is not None


def _merge(
    text: str, ruled: list[TimeMention], proposed: list[TimeMention], superseded: list[str]
) -> list[TimeMention]:
    """The rules' mentions, plus what verified proposals add or complete.

    A proposal overlapping no rule mention is added. A proposal overlapping one
    rule mention *completes* it when it adds a clock time the rule mention did
    not have and falls on the same day: the two become one mention over both
    spans ("by Friday" and "Friday at seven pm" become "by Friday at seven pm",
    still a deadline). Any other overlap leaves the rules' mention as it is.
    """
    out = list(ruled)
    for p in proposed:
        hit = [m for m in out if m.span[0] < p.span[1] and p.span[0] < m.span[1]]
        if not hit:
            out.append(p)
            continue
        r = hit[0]
        same_day = r.start is None or p.start is None or r.start[:10] == p.start[:10]
        if len(hit) == 1 and same_day and _has_clock(p) and not _has_clock(r):
            span = (min(p.span[0], r.span[0]), max(p.span[1], r.span[1]))
            out[out.index(r)] = replace(
                p,
                span=span,
                text=text[span[0] : span[1]],
                mod=p.mod or r.mod,
                cue=" ".join(dict.fromkeys(" ".join(c for c in (r.cue, p.cue) if c).split()))
                or None,
            )
            continue
        why = (
            "it overlaps more than one"
            if len(hit) > 1
            else "it disagrees with the rules on the day"
            if not same_day
            else "it adds no clock time the rules lacked"
        )
        superseded.append(f"{p.text!r}: the rules' {r.text!r} stands; {why}")
    out.sort(key=lambda m: m.span[0])
    return out


def _propose_times(
    text: str,
    ruled: list[TimeMention],
    anchor: _dt.datetime | None,
    *,
    config=None,
    complete_fn: Callable[[list[dict[str, str]]], str] | None = None,
    model: str = "",
) -> tuple[LLMTimeExtraction, list[TimeMention]]:
    """Ask the model, verify every proposal, merge with the rules' mentions."""
    if (config is None) == (complete_fn is None):
        raise ValueError("supply exactly one of config= or complete_fn=")
    messages = build_times_messages(text, ruled)
    prompt_sha = hashlib.sha256(json.dumps(messages, sort_keys=True).encode("utf-8")).hexdigest()
    if complete_fn is None:
        from arche.llm.providers import complete as _provider_complete

        raw = _provider_complete(config, messages, array=True)
        model = model or getattr(config, "model", "")
    else:
        raw = complete_fn(messages)
    cleaned = _FENCE.sub("", str(raw).strip()).strip()
    try:
        proposals = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"model did not return valid JSON: {exc}") from exc
    proposals = _unwrap_list(proposals)
    if not isinstance(proposals, list):
        raise ValueError(f"model returned {type(proposals).__name__}, expected a JSON array")

    result = LLMTimeExtraction(mentions=[], model=model, prompt_sha256=prompt_sha)
    taken = [m.span for m in ruled]
    for i, prop in enumerate(proposals):
        if not isinstance(prop, dict) or not prop.get("text"):
            result.violations.append(f"proposal[{i}]: not an object with 'text'")
            continue
        notes: list[str] = []
        try:
            m = _verify(prop, text, anchor, taken, notes)
        except _RejectError as why:
            result.violations.append(f"proposal[{i}] ({str(prop['text'])[:32]!r}): {why}")
            continue
        result.downgrades.extend(f"proposal[{i}] ({m.text[:32]!r}): {n}" for n in notes)
        result.mentions.append(m)
    merged = _merge(text, ruled, result.mentions, result.superseded)
    return result, merged


__all__ = ["LLMTimeExtraction", "build_times_messages"]
