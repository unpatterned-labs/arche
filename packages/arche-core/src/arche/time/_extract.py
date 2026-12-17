# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Rules for :func:`arche.time.extract_times`. See the package docstring."""

from __future__ import annotations

import calendar
import dataclasses
import datetime as _dt
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

_D = _dt.timedelta
DAY, MIN = _D(days=1), _D(minutes=1)

# ── words ────────────────────────────────────────────────────────────────────

_NUM_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "ninety": 90,
    "couple of": 2,
    "a couple of": 2,
    "few": 3,
    "a few": 3,
}
_NUM = (
    r"(?:\d{1,3}|"
    + "|".join(sorted((re.escape(w) for w in _NUM_WORDS), key=len, reverse=True))
    + r")"
)
_UNIT = (
    r"(?P<unit>(?:business|working|work|bank)[\s-]?days?|workdays?|clear\s+days?"
    r"|min(?:ute)?s?|mins|hours?|hrs?|days?|nights?|weeks?|wks?|fortnights?|months?|mths?"
    r"|years?|yrs?)"
)
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_WD_FORMS = {w: i for i, w in enumerate(_WEEKDAYS)}
_WD_FORMS.update(
    {
        "mon": 0,
        "tue": 1,
        "tues": 1,
        "wed": 2,
        "weds": 2,
        "thu": 3,
        "thur": 3,
        "thurs": 3,
        "fri": 4,
        "sat": 5,
        "sun": 6,
    }
)
_SW_WEEKDAYS = {
    "jumatatu": 0,
    "jumanne": 1,
    "jumatano": 2,
    "alhamisi": 3,
    "ijumaa": 4,
    "jumamosi": 5,
    "jumapili": 6,
}
_WD = r"(?P<wd>" + "|".join(sorted(_WD_FORMS, key=len, reverse=True)) + r")\.?"
_MONTHS: dict[str, int] = {}
for _i, _name in enumerate(calendar.month_name):
    if _i:
        _MONTHS[_name.lower()] = _i
        _MONTHS[_name[:3].lower()] = _i
_MONTHS["sept"] = 9
_MONTHS.update({w: i for i, w in enumerate(
    ("januari", "februari", "machi", "aprili", "mei", "juni", "julai", "agosti", "septemba",
     "oktoba", "novemba", "desemba"), 1)})  # Swahili
_MON = r"(?P<mon>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
# Month names that are also names or verbs: they need a day, a year or a preposition.
_MONTH_WORDS = {
    "may",
    "march",
    "june",
    "april",
    "august",
    "jan",
    "mar",
    "jun",
    "aug",
    "sept",
    "sep",
    "machi",
    "mei",
}

# Day words, by language. Plain Yoruba and Hausa forms need ``language``.
_DAY_WORDS = {
    "today": 0,
    "tonight": 0,
    "tonite": 0,
    "this night": 0,
    "2day": 0,
    "2nite": 0,
    "tomorrow": 1,
    "tomorow": 1,
    "tmrw": 1,
    "tmr": 1,
    "tmw": 1,
    "2moro": 1,
    "2morrow": 1,
    "2mrw": 1,
    "tomoro": 1,
    "yesterday": -1,
    "yday": -1,
    "ystday": -1,
    "ystrday": -1,
    "yesterdy": -1,
    "yestaday": -1,
    "day after tomorrow": 2,
    "the day after tomorrow": 2,
    "next tomorrow": 2,
    "next tomorow": 2,
    "day before yesterday": -2,
    "the day before yesterday": -2,
    "leo": 0,
    "kesho": 1,
    "jana": -1,
    "kesho kutwa": 2,
    "keshokutwa": 2,
    "juzi": -2,
    "òní": 0,
    "ọ̀la": 1,
    "ọla": 1,
    "òla": 1,
    "àná": -1,
    "ọ̀túnla": 2,
    "otunla": 2,
    # Hausa words with no other common meaning; "yau" and "jibi" need a Hausa text.
    "gobe": 1,
    "jiya": -1,
    "shekaranjiya": -2,
}
_DAY_WORDS_PLAIN = {
    "yo": {"oni": 0, "ola": 1, "ana": -1},
    "ha": {"yau": 0, "gobe": 1, "jiya": -1, "jibi": 2, "shekaranjiya": -2},
}
_DAY_NIGHT = {"tonight", "tonite", "2nite", "this night"}

_PARTS = {  # part of day -> (start hour, end hour); end may pass midnight
    "morning": (6, 12),
    "mrng": (6, 12),
    "afternoon": (12, 17),
    "evening": (17, 21),
    "night": (21, 30),
    "tonight": (21, 30),
    "midday": (12, 13),
    "noon": (12, 13),
    "asubuhi": (6, 12),
    "mchana": (12, 17),
    "jioni": (17, 21),
    "usiku": (21, 30),
    "alasiri": (12, 17),
    # Hausa, after "da": da safe, da rana, da yamma, da dare
    "safe": (6, 12),
    "rana": (12, 17),
    "yamma": (17, 21),
    "dare": (21, 30),
}

# Hausa is told apart by its function words: a text with enough of them reads
# its day words (yau, gobe, jiya, jibi) without the caller saying language="ha".
_HA_STRONG = frozenset({"zan", "za", "kar", "aka", "sai", "mun", "ban", "lokaci", "kuma", "amma",
                        "akwai", "wajen", "suka", "muka", "zai"})
_HA_WEAK = frozenset({"ba", "ni", "da", "ka", "ya", "ta", "a", "na", "ki", "mu"})
_HA_DAYS = frozenset({"yau", "gobe", "jiya", "jibi", "shekaranjiya"})
_RE_HA_PART = re.compile(r"(?i)(?<![\w])da\s+(?P<p>safe|rana|yamma|dare)(?![\w])")


def _looks_hausa(text: str) -> bool:
    words = re.findall(r"[a-z']+", text.casefold())
    if not _HA_DAYS.intersection(words):
        return False
    score = 2 * len(_HA_STRONG.intersection(words)) + len(_HA_WEAK.intersection(words))
    return score >= 3

# Swahili hours run from sunrise: saa moja is 7.
_SW_HOURS = {
    "moja": 1,
    "mbili": 2,
    "tatu": 3,
    "nne": 4,
    "tano": 5,
    "sita": 6,
    "saba": 7,
    "nane": 8,
    "tisa": 9,
    "kumi": 10,
    "kumi na moja": 11,
    "kumi na mbili": 12,
}

# Words after a bare number that make it a quantity or an address, not a time.
_NOT_TIME_AFTER = re.compile(
    r"^\s*(?:[A-Z][a-z]\w*\s+(?:[A-Z]|[Rr]oad|[Ss]treet|[Aa]venue|[Ll]ane|[Cc]lose|[Ww]ay|[Dd]rive|[Cc]rescent)"
    r"|[A-Z][a-z]*\s+(?:[Rr]oad|[Ss]treet|[Aa]venue|[Ll]ane|[Cc]lose)"
    r"|(?i:kg|g|km|m|%|percent|people|persons|items?|pieces?|pcs|boxes|bags|cartons|"
    r"crates|tons?|tonnes?|units?|naira|cedis|shillings|rand|dollars|pounds|ksh|ngn|by\b|x\b|of\b|"
    r"rooms?|flats?|floors?|street|road|avenue|lane|close)\b)"
)

# ── the mention ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TimeMention:
    """One time expression and what it means, as :func:`extract_times` returns it.

    Attributes
    ----------
    text : str
        The words of the expression, verbatim.
    span : tuple of (int, int)
        Character offsets of ``text`` in the source, end exclusive.
    type : str
        ``"date"``, ``"time"``, ``"datetime"``, ``"duration"``, ``"set"`` (a
        repeat, "every Monday") or ``"range"``.
    value : str or None
        TIMEX3-style: ``2026-03-15``, ``2026-03-15T16:00``, ``P3D``,
        ``XXXX-12-25``, ``2026-W12``, ``XXXX-WXX-2``; a part of day as
        ``2026-11-27TNI`` (night), ``TMO``, ``TAF``, ``TEV``.
    start, end : str or None
        The interval the expression covers, ISO, ``end`` exclusive: a date as
        ``YYYY-MM-DD``, anything finer as ``YYYY-MM-DDTHH:MM``. ``None`` when
        the expression has no interval or the anchor does not allow one.
    mod : str or None
        A TIMEX3 modifier: ``ON_OR_BEFORE`` ("by"), ``BEFORE``, ``AFTER``
        ("since", "from"), ``ON_OR_AFTER``, ``APPROX`` ("around"), ``START``.
    ambiguous : bool
        True when the words allow more than one reading.
    alternatives : tuple of (str, str)
        Every reading as a ``(start, end)`` pair when ``ambiguous``; the first
        is the one in ``start`` and ``end``.
    offset : dict or None
        A relative expression's offset, such as ``{"days": 3}``.
    relative_to : str or None
        What ``offset`` counts from: ``"anchor"``, ``"previous"`` (the time
        before it in the text), ``"following"``, or ``"event:<word>"``.
    cue : str or None
        The words that set the reading, so it can be checked against the text.
    confidence : float
        How sure the reader is, in [0, 1]. Calibration, not contract.
    language : str
        ``"en"``, ``"pcm"`` (Nigerian English: "next tomorrow"), ``"sw"``, ``"yo"`` or ``"ha"``;
        ``"und"`` for a mention a model read (``read=``).

    Examples
    --------
    >>> from arche.time import extract_times
    >>> m = extract_times("in two weeks", anchor="2026-11-25")[0]
    >>> m.type, m.value, m.offset
    ('date', '2026-12-09', {'weeks': 2})
    >>> sorted(m.to_dict())[:4]
    ['alternatives', 'ambiguous', 'confidence', 'cue']
    """

    text: str
    span: tuple[int, int]
    type: str
    value: str | None = None
    start: str | None = None
    end: str | None = None
    mod: str | None = None
    ambiguous: bool = False
    alternatives: tuple[tuple[str, str], ...] = ()
    offset: dict[str, int] | None = None
    relative_to: str | None = None
    cue: str | None = None
    confidence: float = 0.9
    language: str = "en"

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "span": list(self.span),
            "type": self.type,
            "value": self.value,
            "start": self.start,
            "end": self.end,
            "mod": self.mod,
            "ambiguous": self.ambiguous,
            "alternatives": [list(a) for a in self.alternatives],
            "offset": self.offset,
            "relative_to": self.relative_to,
            "cue": self.cue,
            "confidence": self.confidence,
            "language": self.language,
        }


@dataclass
class _Atom:
    """A matched piece before it is joined to its neighbours."""

    start: int
    end: int
    kind: str  # day, clock, part, period, duration, set
    lo: _dt.datetime | None = None
    hi: _dt.datetime | None = None
    grain: str = "day"  # day, minute, week, month, quarter, year
    value: str | None = None
    alts: list[tuple[_dt.datetime, _dt.datetime]] = field(default_factory=list)
    offset: dict[str, int] | None = None
    rel: str | None = None
    cue: str | None = None
    conf: float = 0.9
    lang: str = "en"
    hour: int | None = None  # clock: 0-23, or 1-12 when am/pm is open
    minute: int = 0
    open_ampm: bool = False
    part: tuple[int, int] | None = None
    mod: str | None = None


# ── helpers ──────────────────────────────────────────────────────────────────


def _num(word: str) -> int:
    w = word.casefold().strip()
    return int(w) if w.isdigit() else _NUM_WORDS[w]


def _midnight(d: _dt.date) -> _dt.datetime:
    return _dt.datetime(d.year, d.month, d.day)


def _add_months(d: _dt.date, n: int) -> _dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return _dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _month_span(y: int, m: int) -> tuple[_dt.datetime, _dt.datetime]:
    lo = _dt.datetime(y, m, 1)
    return lo, _midnight(_add_months(lo.date(), 1))


def _iso(t: _dt.datetime, grain: str) -> str:
    return t.strftime("%Y-%m-%d") if grain != "minute" else t.strftime("%Y-%m-%dT%H:%M")


def _day_value(lo: _dt.datetime) -> str:
    return lo.strftime("%Y-%m-%d")


_FUTURE_RE = re.compile(
    r"\b(?:will|shall|won't|wont|going\s+to|gonna|due|expected|scheduled|planned|booked|"
    r"estimated|upcoming|until|till|next|coming|expires|ends|starts|begins)\b|'ll\b"
)
_PAST_WORD_RE = re.compile(
    r"\b(?:was|were|did|had|went|came|sent|arrived|left|happened|ago|since|lent|gave|took|told|"
    r"got|made|said|bought|sold|ran|kept|found|spent|began|brought|caught|heard|lost|wrote|"
    r"saw|met|paid|yesterday|spoke|drove|fell|stood|broke|flew|won)\b"
)
_SINCE_BEFORE = re.compile(r"\b(?:since|tangu)\s+$")
# Swahili past and perfect verbs: tulifika, alienda, wamefika.
_SW_PAST_RE = re.compile(r"\b(?:ni|tu|wa|a)(?:li|me)[a-z]{2,}[aei]\b(?<!\balive)(?<!\balike)")
_ED_RE = re.compile(r"\b(\w+ed)\b")
_PASSIVE_BEFORE = re.compile(r"\b(?:be|been|being|is|are|am|get|gets)\s+$")
_NOT_PAST_ED = frozenset({"need", "needed", "required", "closed", "red", "bed", "shed", "feed",
                          "speed", "seed", "weed", "hundred", "proceed", "exceed", "succeed",
                          "indeed", "wed", "led"})


def _tense(text: str, start: int) -> str | None:
    """``"future"``, ``"past"`` or ``None`` for the clause before ``start``.

    The marker nearest the date decides: in "payment due 30 days after invoice
    dated 3 November" the 3 November is the invoice's, so "dated" (past) and not
    "due" (future). Future markers are will, shall, due, planned, booked,
    estimated and the like; a word in -ed counts as past only when it is not
    passive ("will be dispatched", "is booked") and not a word of state.
    """
    clause = re.split(r"[.;!?\n]", text[max(0, start - 300) : start])[-1].casefold()
    if _SINCE_BEFORE.search(clause) or re.match(r"(?i)[^\W\d]+\s+(?:was|were)\b", text[start:]):
        return "past"  # "since Tuesday", "fri was mad"
    if re.search(r"\bfor\s+(?:the\s+)?$", clause):
        return "future"  # "a strike called for Monday", "confirmed for the 15th"
    marks: list[tuple[int, str]] = [(m.end(), "future") for m in _FUTURE_RE.finditer(clause)]
    marks += [(m.end(), "past") for m in _PAST_WORD_RE.finditer(clause)
              if not re.search(r"\bbe\s+$", clause[: m.start()])]  # "should be paid"
    marks += [(m.end(), "past") for m in _SW_PAST_RE.finditer(clause)]
    for m in _ED_RE.finditer(clause):
        if (m[1] in _NOT_PAST_ED or _FUTURE_RE.fullmatch(m[1])
                or _PASSIVE_BEFORE.search(clause[: m.start()])):
            continue
        marks.append((m.end(), "past"))
    return max(marks)[1] if marks else None


def _past_tense(text: str, start: int) -> bool:
    """Whether the clause before ``start`` reads as the past."""
    return _tense(text, start) == "past"


def _ws(text: str, i: int, j: int) -> str:
    return text[i:j]


# ── atoms ────────────────────────────────────────────────────────────────────

_B, _E = r"(?<![\w/.:-])", r"(?![\w/-]|[.:]\d)"

_RE_DAYWORD = re.compile(
    _B
    + r"(?P<w>"
    + "|".join(sorted((re.escape(w) for w in _DAY_WORDS), key=len, reverse=True))
    + r")"
    + r"(?![\w])",
    re.IGNORECASE,
)
_RE_WEEKDAY = re.compile(
    _B
    + r"(?:(?P<q>this|next|last|coming|the\s+coming|on|by|this\s+coming|past|the\s+following)\s+)?"
    r"(?:(?P<wk>next|last|this)\s+week\s+)?" + _WD + r"(?:\s+(?P<wk2>next|last|this)\s+week)?"
    r"(?![\w])",
    re.IGNORECASE,
)
# "Monday to Friday", "Mon-Fri", "Tue - Thu": one span of days.
_RE_WD_RANGE = re.compile(
    _B
    + _WD.replace("?P<wd>", "?P<wd1>")
    + r"\s*(?:-|–|—|to|till|until|through|thru)\s*"
    + _WD.replace("?P<wd>", "?P<wd2>")
    + r"(?![\w-])",
    re.IGNORECASE,
)
_RE_WEEK_ON = re.compile(_B + r"a\s+week\s+(?:on\s+|from\s+)?" + _WD + r"(?![\w])", re.IGNORECASE)
_RE_SW_WEEKDAY = re.compile(
    _B + r"(?P<wd>" + "|".join(_SW_WEEKDAYS) + r")(?:\s+(?P<q>ijayo|iliyopita|hii))?(?![\w])",
    re.IGNORECASE,
)
#: Events a period is counted from when the text gives no date for them: "30 days after invoice".
_EVENTS = (
    r"shipping|shipment|dispatch|despatch|delivery|receipt|invoice|invoicing|order|ordering"
    r"|purchase|payment|signing|signature|approval|booking|registration|notice|notification"
    r"|collection|pickup|pick-up|submission|confirmation|completion|filing|application"
)
_RE_OFFSET = re.compile(
    _B
    + r"(?:(?P<in>in|within|after)\s+(?:the\s+next\s+)?"
    + r"(?P<apx>(?:like|about|around|roughly|approximately)\s+)?)?(?P<n>"
    + _NUM
    + r")(?:\s*(?:-|–|to)\s*(?P<n2>\d{1,3}))?\s+"
    + _UNIT
    + r"(?:\s+(?P<dir>from\s+(?:now|today|tomorrow|yesterday|the\s+(?:day|date)\b)"
    + r"|(?:after|from|following|of)\s+(?:the\s+|your\s+|our\s+|its\s+)?(?P<event>"
    + _EVENTS
    + r")\b"
    + r"|ago|time|later|after|before|earlier|prior"
    r"|from\s+" + _WD + r"))?(?![\w])",
    re.IGNORECASE,
)
# A length of time, not a date: "lasted two hours before the vote", "for ten years before".
_LENGTH_BEFORE = re.compile(r"(?i)\b(?:for|last(?:s|ed|ing)?|took|takes?|waited|spent)\s+$")
_RE_SW_OFFSET = re.compile(
    _B + r"(?:(?P<pre>baada\s+ya)\s+)?(?P<unit>siku|wiki|miezi|mwezi|miaka|mwaka|saa)\s+(?P<n>\w+)"
    r"(?:\s+(?P<post>zilizopita|iliyopita|zijazo|ijayo|ujao|zilizobaki|baadaye))?(?![\w])",
    re.IGNORECASE,
)
_SW_NUMS = {
    "moja": 1,
    "mbili": 2,
    "tatu": 3,
    "nne": 4,
    "tano": 5,
    "sita": 6,
    "saba": 7,
    "nane": 8,
    "tisa": 9,
    "kumi": 10,
}
_RE_CHAIN = re.compile(
    _B
    + r"(?:the\s+)?(?P<w>(?:next|following|previous|same)\s+"
    + r"(?P<u>day|morning|evening|night|week|month)"
    r"|day\s+(?P<d>before|after))(?![\w])",
    re.IGNORECASE,
)
_RE_PERIOD = re.compile(
    _B
    + r"(?:(?P<edge>end|start|beginning|middle|mid|early|later|late"
    + r"|the\s+end|the\s+start|the\s+beginning)"
    r"(?:\s+of)?\s+(?:the\s+)?)?(?P<q>this|next|last|coming|current|the\s+coming|the\s+following)\s+"
    r"(?P<p>week|weekend|month|year|quarter)(?![\w])"
    r"|"
    + _B
    + r"(?P<edge2>end|start|beginning|middle)\s+of\s+(?:the\s+)?"
    r"(?P<p2>week|month|year|quarter|day)(?![\w])"
    r"|" + _B + r"(?:the\s+)?(?P<p3>week|weekend|month)\s+"
    r"(?P<far>after\s+next|before\s+last)(?![\w])"
    r"|" + _B + r"(?P<edge3>early|mid|late|end\s+of|start\s+of)[\s-]+"
    r"(?P<y3>(?:19|20)\d{2})(?![\w/-])"
    r"|" + _B + r"(?P<we>(?:the|this)\s+weekend)(?![\w])"
    r"|" + _B + r"(?P<qn>Q[1-4])(?:\s+(?P<qy>\d{4}))?(?![\w])"
    r"|"
    + _B
    + r"(?P<sw>wiki|mwezi|mwaka)\s+(?P<swq>ijayo|ujao|iliyopita|uliopita|huu|hii)(?![\w])",
    re.IGNORECASE,
)
_RE_ABS = [  # full dates
    ("iso", re.compile(
        _B + r"(?P<y>\d{4})(?P<si>[-/])(?P<m>\d{2})(?P=si)(?P<d>\d{2})(?![\w/-]|[.:]\d)")),
    (
        "num",
        re.compile(_B + r"(?P<a>\d{1,2})(?P<s>[/.-])(?P<b>\d{1,2})(?P=s)(?P<y>\d{4}|\d{2})" + _E),
    ),
    (
        "dmy",
        re.compile(
            r"(?i)(?<![\w.-])(?P<d>\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?[\s-]+"
            + _MON
            + r"(?:[\s,-]+(?P<y>\d{4})|\s+(?P<ry>next|this|last)\s+year)?(?![\w/-]|[.:]\d)"
        ),
    ),
    (
        "mdy",
        re.compile(
            r"(?i)(?<![\w.-])" + _MON + r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?(?![\w])"
            r"(?:,?\s+(?P<y>\d{4}))?(?![\w/-]|[.:]\d)"
        ),
    ),
    (
        "my",
        re.compile(
            r"(?i)(?<![\w.-])(?:(?P<pre>in|by|since|until|till|from|next|last|this|early|late|mid|end\s+of)\s+)?"
            + _MON
            + r"(?:\s+(?P<y>\d{4})|\s*['’](?P<y2>\d{2}))?(?![\w])"
        ),
    ),
    ("mmyyyy", re.compile(_B + r"(?P<m>0?[1-9]|1[0-2])/(?P<y>(?:19|20)\d{2})(?![\w/-]|[.:]\d)")),
    (
        "ord",
        re.compile(
            r"(?i)(?<![\w.-])(?:the\s+)?(?P<d>\d{1,2})(?:st|nd|rd|th)(?!\s*(?:floor|time|edition|place|anniversary|birthday|grade|class|year|street))(?![\w])"
        ),
    ),
    ("short", re.compile(_B + r"(?P<a>\d{1,2})/(?P<b>\d{1,2})(?![\w/-]|[.:]\d)")),
]
_WD_LAST = re.compile(
    r"(?<!\w)" + _WD + r"\s*,?\s*(?:the\s+)?$")
_RE_CLOCK = re.compile(
    _B + r"(?:(?P<h>\d{1,2})(?:[:.](?P<mi>\d{2}))?\s*(?P<ap>a\.?\s?m\.?|p\.?\s?m\.?|am|pm)(?![\w])"
    r"|(?P<h24>[01]?\d|2[0-3])(?::|h(?=[0-5]\d\b))(?P<m24>[0-5]\d)(?:\s*(?:hrs?|h)\b)?"
    r"|(?P<hhmm>[01]\d|2[0-3])(?P<mm>[0-5]\d)\s*(?:hrs|hours|h)(?![\w])"
    r"|(?P<half>half(?:\s+past)?|quarter\s+past|quarter\s+to|(?P<mins>\d{1,2}|ten|twenty|five|twenty[\s-]five)\s+(?:minutes\s+)?(?P<pt>past|to))\s+(?P<hw>\d{1,2}|"
    + "|".join(
        w for w, n in _NUM_WORDS.items() if 1 <= n <= 12 and " " not in w and w not in ("a", "an")
    )
    + r")"
    r"|(?P<oc>\d{1,2}|"
    + "|".join(
        w for w, n in _NUM_WORDS.items() if 1 <= n <= 12 and " " not in w and w not in ("a", "an")
    )
    + r")\s*o'?\s?clock"
    r"|(?P<named>noon|midday|midnight|mid-day)"
    r")(?![\w])",
    re.IGNORECASE,
)
_RE_BARE = re.compile(  # "by 6", "around 7", "at 4:30" -- a time only after a time cue
    r"(?i)(?<![\w])(?P<cue>at|by|around|about|before|after|till|until|from|latest|between|and|to)\s+"
    r"(?P<h>\d{1,2})(?:[:.](?P<mi>[0-5]\d))?(?P<ish>ish)?(?![\w:/-]|[.,]\d)"
)
_RE_PART = re.compile(
    _B + r"(?:(?P<q>this|last|tomorrow|yesterday|in\s+the|early|late|on\s+\w+)\s+)?"
    r"(?P<p>morning|mrng|afternoon|evening|night|asubuhi|mchana|alasiri|jioni|usiku)(?![\w])",
    re.IGNORECASE,
)
_RE_SW_CLOCK = re.compile(
    r"(?i)(?<![\w])saa\s+(?P<h>\d{1,2}|kumi\s+na\s+(?:moja|mbili)|moja|mbili|tatu|nne|tano|sita|saba|nane|tisa|kumi)"
    r"(?:\s+(?P<frac>na\s+nusu|na\s+robo|kasorobo|kasoro\s+robo))?"
    r"(?:\s+(?:za\s+|ya\s+)?(?P<p>asubuhi|mchana|alasiri|jioni|usiku|alfajiri))?(?![\w])"
)
_RE_DURATION = re.compile(
    r"(?i)(?<![\w])(?P<cue>for|lasting|lasted|lasts|takes|took|over|about)\s+(?:(?:about|around|roughly|the\s+next)\s+)?"
    r"(?P<n>" + _NUM + r")\s+" + _UNIT + r"(?![\w])"
    r"|(?<![\w])(?P<n2>\d{1,3}|"
    + "|".join(w for w in _NUM_WORDS if " " not in w and w not in ("a", "an", "few"))
    + r")[\s-](?P<unit2>day|week|month|hour|minute|year|night)(?:s)?[\s-]?long(?![\w])"
)
_NUM_PLAIN = (
    r"(?:\d{1,3}|"
    + "|".join(sorted((re.escape(w) for w in _NUM_WORDS if w not in ("a", "an", "few")),
                      key=len, reverse=True))
    + r")"
)
# "45 mins", "7 hrs 30 mins", "one and a half hours", "a two-week recess": a length of
# time with no cue word, unless the words after it make it a date ("3 weeks back",
# "10 days from now", "6 months ago", "two weeks on Thursday").
_RE_DURATION_BARE = re.compile(
    r"(?i)(?<![\w-])(?P<n>" + _NUM_PLAIN + r")(?P<half>\s+and\s+a\s+half)?"
    r"(?:\s*|-|\s+(?:full|whole|academic|calendar)\s+)"
    r"(?P<unit>min(?:ute)?s?|hours?|hrs?|days?|weeks?|wks?|fortnights?|months?|mths?|years?|yrs?)"
    r"(?:\s+(?:and\s+)?(?P<n3>\d{1,2})\s*(?:min(?:ute)?s?))?(?![\w])"
    r"(?!\s+(?:ago|from|later|after|before|back|earlier|hence|prior|since|old|on|time|thereafter|afterwards"
    r"|of\s+(?:the|this|next|last|" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r"))\b)"
)
_RE_HALF_HOUR = re.compile(r"(?i)(?<![\w])(?:half\s+an\s+hour|half[\s-]hour)"
                           r"(?![\w])(?!\s+(?:ago|from|later|after|before|earlier)\b)")
_SW_NUM = {"moja": 1, "mbili": 2, "tatu": 3, "nne": 4, "tano": 5, "sita": 6, "saba": 7, "nane": 8,
           "tisa": 9, "kumi": 10}
_RE_SW_DURATION = re.compile(
    r"(?i)(?<![\w])(?P<u>siku|wiki|mwezi|miezi|mwaka|miaka|dakika)\s+(?P<n>"
    + "|".join(_SW_NUM) + r"|\d{1,3})(?![\w])"
)
_RE_SW_SET = re.compile(r"(?i)(?<![\w])kila\s+(?P<u>siku|wiki|mwezi|mwaka)(?![\w])")
_RE_SET_PLURAL = re.compile(
    r"(?i)(?<![\w])(?:on\s+)?(?P<wd>mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays)"
    r"(?![\w])"
)
_RE_SET = re.compile(
    r"(?i)(?<![\w])(?:(?P<mday>(?:monthly|every\s+month)\s+on\s+the\s+(?P<md>\d{1,2})(?:st|nd|rd|th))|"
    r"(?P<every>every|each)\s+(?:other\s+)?(?:"
    + _WD
    + r"|(?P<u>day|morning|evening|night|week|month|year|weekday|weekend))"
    r"|(?P<adv>daily|weekly|monthly|yearly|annually|fortnightly|nightly|hourly)"
    r"|(?:every|each)\s+(?P<n>\d{1,2}|two|three|four|five|six|seven|ten)\s+"
    r"(?P<nu>hours?|days?|weeks?|months?|years?)"
    r"|every\s+(?P<qt>quarter)"
    r"|(?P<k>once|twice|three\s+times|\d+\s+times)\s+(?:a|per|every)\s+(?P<ku>day|week|month|year))(?![\w])"
)

# "9-16 Aug", "17th–28th February", "from 25 to 28 December"
_RE_DAY_RANGE = re.compile(
    r"(?i)(?<![\w.-])(?:(?P<lead>from|between)\s+)?(?:the\s+)?(?P<d1>\d{1,2})(?:st|nd|rd|th)?\s*"
    r"(?P<sep>-|–|—|to|till|until|through|and)\s*(?:the\s+)?"
    r"(?P<d>\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?\s+" + _MON + r"(?:[\s,]+(?P<y>\d{4}))?(?![\w])"
)
# "from May to August", "June-August 2026"
_RE_MONTH_RANGE = re.compile(
    r"(?i)(?<![\w.-])(?:(?P<lead>from|between)\s+)?" + _MON.replace("?P<mon>", "?P<m1>")
    + r"\s*(?P<sep>-|–|—|to|till|until|through|and)\s*" + _MON.replace("?P<mon>", "?P<m2>")
    + r"(?:\s+(?P<y>\d{4}))?(?![\w])(?!\s+\d)"
)
_RE_WD_CHAIN = re.compile(
    _B + r"the\s+" + _WD + r"\s+(?P<d>before|after)(?![\w])", re.IGNORECASE)
_HOLIDAYS = {"christmas": (12, 25), "christmas day": (12, 25), "xmas": (12, 25),
             "boxing day": (12, 26), "new year's day": (1, 1), "new years day": (1, 1),
             "workers day": (5, 1), "workers' day": (5, 1), "worker's day": (5, 1),
             "labour day": (5, 1), "labor day": (5, 1), "may day": (5, 1),
             "valentine's day": (2, 14), "valentines day": (2, 14)}
_RE_HOLIDAY = re.compile(
    r"(?i)(?<![\w])(?P<h>"
    + "|".join(sorted((re.escape(h) for h in _HOLIDAYS), key=len, reverse=True))
    + r")(?![\w])"
)
_RE_HHRANGE = re.compile(
    r"(?i)(?<![\w:/.-])(?P<h1>\d{1,2})(?::(?P<m1>[0-5]\d))?\s*(?P<ap1>am|pm)?\s*(?:-|–|to)\s*"
    r"(?P<h2>\d{1,2})(?::(?P<m2>[0-5]\d))?\s*(?P<ap2>am|pm|a\.m\.|p\.m\.)?(?![\w:/-])"
)
_HOURS_BEFORE = re.compile(
    r"(?i)(?:\b(?:"
    + "|".join(sorted(_WD_FORMS, key=len, reverse=True))
    + r")\.?|\b(?:open|opens|hours|from|"
    r"between|time|times|working|daily|nightly|weekdays?|weekends?|today|tomorrow|tonight|morning|evening)\b)[\s,:]*$"
)


_DAY_AFTER = re.compile(  # "9 to 5 on Friday", "6 to 10 this morning"
    r"(?i)\s+(?:today|tomorrow|tonight|this\s+(?:morning|afternoon|evening)"
    r"|(?:on\s+)?(?:" + "|".join(_WEEKDAYS) + r"))\b"
)


def _atoms_hhrange(m: re.Match, c: _Ctx) -> list[_Atom]:
    h1, h2 = int(m["h1"]), int(m["h2"])
    if not (0 <= h1 <= 23 and 0 <= h2 <= 23):
        return []
    if not (
        m["ap1"]
        or m["ap2"]
        or _HOURS_BEFORE.search(c.text[max(0, m.start() - 30) : m.start()])
        or (h1 <= 12 and h2 <= 12 and _DAY_AFTER.match(c.text, m.end()))
    ):
        return []
    out = []
    for h, mi, ap, s, e in (
        (
            h1,
            m["m1"],
            m["ap1"],
            m.start("h1"),
            m.end("ap1") if m["ap1"] else m.end("m1") if m["m1"] else m.end("h1"),
        ),
        (h2, m["m2"], m["ap2"], m.start("h2"), m.end()),
    ):
        a = _Atom(s, e, "clock", grain="minute", cue="hours", conf=0.75)
        a.pair = True  # type: ignore[attr-defined]
        a.hour, a.minute = h, int(mi or 0)
        if ap:
            if not 1 <= h <= 12:
                return []
            a.hour = h % 12 + (12 if ap.casefold().startswith("p") else 0)
        else:
            a.open_ampm = 1 <= h <= 12
        out.append(a)
    return out


_CUE_BEFORE = re.compile(
    r"(?i)(?:\b(?P<c>by\s+(?:close\s+of\s+business|end\s+of\s+day|cob|eod)|due(?:\s+by)?|"
    r"takes\s+effect(?:\s+on)?|with\s+effect\s+from|effective|kabla\s+ya|b4|"
    r"by|before|after|until|till|til|up\s+to|no\s+later\s+than|not\s+later\s+than|latest(?:\s+by)?|"
    r"(?:no|not)\s+(?:sooner|earlier)\s+than|from|since|tangu|around|about|approximately|approx\.?|circa|starting|beginning|not\s+before|on\s+or\s+before)"
    r"\s*(?:on\s+)?,?\s*)$"
)
_LATEST_AFTER = re.compile(
    r"(?i)\s*,?\s*(?:at\s+(?:the\s+)?(?:very\s+)?)?latest\b(?!\s+(?:by\b|\d|news|version|update))")
# A cue the mention's own text starts with: "by wednesday" is one mention.
_CUE_LEAD = re.compile(
    r"(?i)^(?P<c>by|before|after|until|till|since|from|kabla\s+ya|b4)\s+"
)
_MOD = {
    "by": "ON_OR_BEFORE",
    "until": "ON_OR_BEFORE",
    "till": "ON_OR_BEFORE",
    "til": "ON_OR_BEFORE",
    "up to": "ON_OR_BEFORE",
    "no later than": "ON_OR_BEFORE",
    "not later than": "ON_OR_BEFORE",
    "latest": "ON_OR_BEFORE",
    "latest by": "ON_OR_BEFORE",
    "on or before": "ON_OR_BEFORE",
    "before": "BEFORE",
    "after": "AFTER",
    "not before": "ON_OR_AFTER",
    "no sooner than": "ON_OR_AFTER",
    "not sooner than": "ON_OR_AFTER",
    "no earlier than": "ON_OR_AFTER",
    "not earlier than": "ON_OR_AFTER",
    # From this point on (TIMEX3 AFTER); START is "the early part of", as in "early July".
    "from": "AFTER",
    "since": "AFTER",
    "tangu": "AFTER",
    "starting": "AFTER",
    "beginning": "AFTER",
    "effective": "AFTER",
    "with effect from": "AFTER",
    "takes effect": "AFTER",
    "takes effect on": "AFTER",
    "due": "ON_OR_BEFORE",
    "due by": "ON_OR_BEFORE",
    "by close of business": "ON_OR_BEFORE",
    "by end of day": "ON_OR_BEFORE",
    "by cob": "ON_OR_BEFORE",
    "by eod": "ON_OR_BEFORE",
    "b4": "BEFORE",
    "kabla ya": "BEFORE",
    "around": "APPROX",
    "about": "APPROX",
    "approximately": "APPROX",
    "approx": "APPROX",
    "approx.": "APPROX",
    "circa": "APPROX",
}


class _Ctx:
    weekend: tuple[int, ...] = (5, 6)
    holidays: frozenset = frozenset()

    def __init__(self, text: str, anchor: _dt.datetime | None, mdy: bool, language: str | None):
        self.text, self.anchor, self.mdy, self.language = (
            text,
            anchor,
            mdy,
            (language or "").casefold(),
        )

    @property
    def today(self) -> _dt.date | None:
        return self.anchor.date() if self.anchor else None


def _atom_dayword(m: re.Match, c: _Ctx) -> _Atom | None:
    w = re.sub(r"\s+", " ", m["w"].casefold())
    if w in ("gobe", "jiya") and m["w"][0].isupper() and re.search(
            r"[\w,]\s$", c.text[max(0, m.start() - 2) : m.start()]):
        return None  # a name in the middle of a sentence
    n = _DAY_WORDS.get(w, _DAY_WORDS_PLAIN.get(c.language, {}).get(w, 0))
    lang = (
        "sw"
        if w in ("leo", "kesho", "jana", "kesho kutwa", "keshokutwa", "juzi")
        else (
            "yo"
            if w in ("òní", "ọ̀la", "ọla", "òla", "àná", "ọ̀túnla", "otunla", "oni", "ola", "ana")
            else "ha"
            if w in ("yau", "gobe", "jiya", "jibi", "shekaranjiya")
            else "pcm"
            if w.startswith("next tom") or w == "this night"
            else "en"
        )
    )
    a = _Atom(m.start("w"), m.end("w"), "day", offset={"days": n}, rel="anchor", cue=w, lang=lang)
    if c.today:
        a.lo = _midnight(c.today + _D(days=n))
        a.hi = a.lo + DAY
        a.value = _day_value(a.lo)
    if w in _DAY_NIGHT:
        a.part = (21, 30)
    return a


def _next_weekday(today: _dt.date, wd: int, *, include_today: bool) -> _dt.date:
    ahead = (wd - today.weekday()) % 7
    if ahead == 0 and not include_today:
        ahead = 7
    return today + _D(days=ahead)


def _atom_weekday(
    m: re.Match, c: _Ctx, wd: int, q: str, week: str | None, lang: str = "en"
) -> _Atom:
    a = _Atom(m.start(), m.end(), "day", cue=(q + " " if q else "") + m["wd"].casefold(), lang=lang)
    a.is_weekday = not q and not week  # type: ignore[attr-defined]
    a.names_day = q in ("", "on") and not week  # type: ignore[attr-defined]
    if (
        m["wd"].casefold() in ("sun", "sat", "wed", "mon")
        and not q
        and not week
        and m["wd"] == m["wd"].lower()
    ):
        a.conf = 0.5
    a.value = f"XXXX-WXX-{wd + 1}"
    if not c.today:
        return a
    t = c.today
    monday = t - _D(days=t.weekday())
    readings: list[_dt.date] = []
    if week:
        shift = {"next": 7, "last": -7, "this": 0}[week]
        readings = [monday + _D(days=shift + wd)]
    elif q in ("next", "the following"):
        coming = _next_weekday(t, wd, include_today=False)
        following_week = monday + _D(days=7 + wd)
        readings = [following_week] if coming == following_week else [coming, following_week]
        if len(readings) == 2:
            # Both readings are common; the one inside next calendar week first.
            readings = [following_week, coming]
    elif q in ("last", "past"):
        recent = t - _D(days=((t.weekday() - wd) % 7) or 7)
        prev_week = monday - _D(days=7) + _D(days=wd)
        readings = [recent] if recent == prev_week else [recent, prev_week]
    elif q in ("this",):
        readings = (
            [monday + _D(days=wd)]
            if wd >= t.weekday()
            else [_next_weekday(t, wd, include_today=True)]
        )
    elif q in ("coming", "the coming", "this coming"):
        readings = [_next_weekday(t, wd, include_today=False)]
    else:  # bare or "on Friday": the coming one, or the last one when the clause is past
        if _past_tense(c.text, m.start()):
            readings = [t - _D(days=((t.weekday() - wd) % 7) or 7)]
        else:
            readings = [_next_weekday(t, wd, include_today=True)]
        a.conf = min(a.conf, 0.8)
    a.lo = _midnight(readings[0])
    a.hi = a.lo + DAY
    a.value = _day_value(a.lo)
    if len(readings) > 1:
        a.alts = [(_midnight(r), _midnight(r) + DAY) for r in readings]
        a.conf = 0.6
    return a


def _atom_wd_range(m: re.Match, c: _Ctx) -> _Atom | None:
    """"Monday to Friday": from the coming first day (the last one, in a past clause) forward."""
    w1 = _WD_FORMS[m["wd1"].casefold().rstrip(".")]
    w2 = _WD_FORMS[m["wd2"].casefold().rstrip(".")]
    if w1 == w2:
        return None
    a = _Atom(m.start(), m.end(), "day", cue="range", conf=0.8)
    a.is_range = True  # type: ignore[attr-defined]
    if not c.today:
        a.value = f"XXXX-WXX-{w1 + 1}/XXXX-WXX-{w2 + 1}"
        return a
    t = c.today
    if _past_tense(c.text, m.start()):
        first = t - _D(days=((t.weekday() - w1) % 7) or 7)
    else:
        first = _next_weekday(t, w1, include_today=True)
    last = first + _D(days=(w2 - w1) % 7)
    a.lo, a.hi = _midnight(first), _midnight(last) + DAY
    a.value = f"{_day_value(a.lo)}/{_day_value(_midnight(last))}"
    return a


def _atom_offset(m: re.Match, c: _Ctx) -> _Atom | None:
    n, unit = _num(m["n"]), m["unit"].casefold().rstrip("s")
    unit = {
        "min": "minute",
        "minute": "minute",
        "hour": "hour",
        "hr": "hour",
        "day": "day",
        "night": "day",
        "week": "week",
        "wk": "week",
        "fortnight": "fortnight",
        "month": "month",
        "mth": "month",
        "year": "year",
        "yr": "year",
    }.get(unit, unit)
    if re.match(r"(?:business|working|work|bank|clear)[\s-]*day|workday", unit):
        unit = "business_day"
    d = (m["dir"] or "").casefold()
    lead = (m["in"] or "").casefold()
    if not d and not lead:
        return None  # a bare quantity ("3 days") is a duration, read elsewhere
    if d in ("before", "after", "earlier", "later") and _LENGTH_BEFORE.search(
            c.text[max(0, m.start() - 16) : m.start()]):
        return None
    if lead == "after" and not d and re.match(r"\s+of\b", c.text[m.end() :]):
        return None  # "after two years of works"
    sign = -1 if d.startswith(("ago", "before", "earlier", "prior")) else 1
    base_days = 0
    rel = "anchor"
    if d.startswith("from tomorrow"):
        base_days = 1
    elif d.startswith("from yesterday"):
        base_days = -1
    elif d in ("later", "after", "before", "earlier", "prior") or d.startswith("from the"):
        rel = "previous"
    if m["event"]:
        rel = "event:" + re.sub(r"\s+", " ", m["event"].casefold())
    wd = m["wd"]
    a = _Atom(m.start(), m.end(), "day", cue=(lead + " " if lead else "") + (d or ""), rel=rel)
    if lead == "within":
        a.mod = "ON_OR_BEFORE"
    elif m["apx"]:
        a.mod = "APPROX"
    days = {"day": 1, "week": 7, "fortnight": 14}.get(unit)
    a.offset = {unit + "s": sign * n} if unit != "fortnight" else {"days": sign * 14 * n}
    if m["n2"]:
        a.offset_to = sign * int(m["n2"]) * (14 if unit == "fortnight" else 1)  # type: ignore[attr-defined]
        if a.offset_to * sign < n:  # type: ignore[attr-defined]
            return None
    if unit in ("hour", "minute"):
        a.grain = "minute"
    if c.anchor is None:
        return a
    if rel != "anchor":
        return a  # counted from another date in the text, or from an event with no date
    base = c.anchor
    if wd:
        base = _midnight(
            _next_weekday(c.today, _WD_FORMS[wd.casefold().rstrip(".")], include_today=False)
        )
    base = base + _D(days=base_days)
    _shift(a, base, unit, sign * n, days, c)
    _range_to(a, base, unit, days, c)
    return a


def _range_to(a: _Atom, base: _dt.datetime, unit: str, days: int | None, c: _Ctx) -> None:
    """ "3-5 business days": from the first count to the end of the last."""
    to = getattr(a, "offset_to", None)
    if to is None or a.lo is None:
        return
    lo, value = a.lo, a.value
    if a.offset:
        a.offset = {**a.offset, next(iter(a.offset)) + "_to": to}
    _shift(a, base, unit, to, days, c)
    a.lo, a.value = lo, f"{value}/{a.value}"
    a.is_range = True  # type: ignore[attr-defined]


def _business_days(d: _dt.date, n: int, c: _Ctx | None) -> _dt.date:
    """``n`` working days after ``d`` (before, when negative), skipping the weekend and holidays."""
    weekend = c.weekend if c else (5, 6)
    holidays = c.holidays if c else frozenset()
    step, left = (1 if n >= 0 else -1), abs(n)
    while left:
        d += _D(days=step)
        if d.weekday() not in weekend and d not in holidays:
            left -= 1
    return d


def _shift(
    a: _Atom, base: _dt.datetime, unit: str, n: int, days: int | None, c: _Ctx | None = None
) -> None:
    if unit in ("business_day", "business_days"):
        a.lo = _midnight(_business_days(base.date(), n, c))
        a.hi = a.lo + DAY
        a.value = _day_value(a.lo)
        return
    if unit in ("hour", "minute"):
        t = base + (_D(hours=n) if unit == "hour" else _D(minutes=n))
        t = t.replace(second=0, microsecond=0)
        a.lo, a.hi, a.grain = t, t + MIN, "minute"
        a.value = t.strftime("%Y-%m-%dT%H:%M")
        return
    if unit in ("month", "year"):
        dd = _add_months(base.date(), n if unit == "month" else 12 * n)
    else:
        dd = base.date() + _D(days=n * (days or 1))
    a.lo = _midnight(dd)
    a.hi = a.lo + DAY
    a.value = _day_value(a.lo)


def _atom_sw_offset(m: re.Match, c: _Ctx) -> _Atom | None:
    word = m["n"].casefold()
    if word not in _SW_NUMS and not word.isdigit():
        return None
    if not (m["pre"] or m["post"]):
        return None
    n = int(word) if word.isdigit() else _SW_NUMS[word]
    unit = {
        "siku": "day",
        "wiki": "week",
        "mwezi": "month",
        "miezi": "month",
        "mwaka": "year",
        "miaka": "year",
        "saa": "hour",
    }[m["unit"].casefold()]
    sign = -1 if (m["post"] or "").casefold() in ("zilizopita", "iliyopita") else 1
    a = _Atom(
        m.start(),
        m.end(),
        "day",
        cue=m.group(0).casefold(),
        rel="anchor",
        lang="sw",
        offset={unit + "s": sign * n},
    )
    if (m["post"] or "").casefold() == "baadaye":
        a.rel = "previous"  # "siku mbili baadaye": two days later
    elif c.anchor:
        _shift(a, c.anchor, unit, sign * n, {"day": 1, "week": 7}.get(unit))
    return a


def _atom_wd_chain(m: re.Match, c: _Ctx) -> _Atom:
    """"The Thursday before", "the Monday after": the weekday next to another date in the text."""
    wd = _WD_FORMS[m["wd"].casefold().rstrip(".")]
    a = _Atom(m.start(), m.end(), "day", cue=m.group(0).casefold(), rel="previous",
              value=f"XXXX-WXX-{wd + 1}", conf=0.8)
    a.wd_step = (wd, -1 if m["d"].casefold() == "before" else 1)  # type: ignore[attr-defined]
    return a


def _atom_chain(m: re.Match, c: _Ctx) -> _Atom:
    w = m["w"].casefold()
    if m["d"]:
        off = {"days": -1 if m["d"].casefold() == "before" else 1}
    else:
        q, u = w.split()[0], m["u"].casefold()
        step = {"next": 1, "following": 1, "previous": -1, "same": 0}[q]
        off = (
            {"weeks": step} if u == "week" else {"months": step} if u == "month" else {"days": step}
        )
    a = _Atom(m.start(), m.end(), "day", cue=w, rel="previous", offset=off)
    if m["u"] and m["u"].casefold() in ("morning", "evening", "night"):
        a.part = _PARTS[m["u"].casefold()]
    return a


def _atom_period(m: re.Match, c: _Ctx) -> _Atom | None:
    a = _Atom(m.start(), m.end(), "period", cue=m.group(0).casefold())
    t = c.today
    edge = (m["edge"] or m["edge2"] or m["edge3"] or "").casefold().replace("the ", "")
    edge = edge.removesuffix(" of")
    if m["y3"]:
        y = int(m["y3"])
        a.lo, a.hi = _dt.datetime(y, 1, 1), _dt.datetime(y + 1, 1, 1)
        a.value, a.grain = str(y), "year"
        a.mod = {"early": "START", "start": "START", "mid": "MID"}.get(edge, "END")
        return a
    if m["qn"]:
        qn = int(m["qn"][1])
        y = int(m["qy"]) if m["qy"] else (t.year if t else None)
        a.grain, a.value = "quarter", (f"{y}-Q{qn}" if y else f"XXXX-Q{qn}")
        if y:
            a.lo, a.hi = (
                _dt.datetime(y, 3 * qn - 2, 1),
                _midnight(_add_months(_dt.date(y, 3 * qn - 2, 1), 3)),
            )
        return a
    if m["sw"]:
        p = {"wiki": "week", "mwezi": "month", "mwaka": "year"}[m["sw"].casefold()]
        q = {
            "ijayo": "next",
            "ujao": "next",
            "iliyopita": "last",
            "uliopita": "last",
            "huu": "this",
            "hii": "this",
        }[m["swq"].casefold()]
        a.lang = "sw"
    elif m["we"]:
        p, q = "weekend", "this"
    elif m["p2"]:
        p, q = m["p2"].casefold(), "this"
    elif m["p3"]:
        p, q = m["p3"].casefold(), "after next" if "next" in m["far"].casefold() else "before last"
    else:
        p = m["p"].casefold()
        q = {
            "current": "this",
            "coming": "next",
            "the coming": "next",
            "the following": "next",
        }.get(m["q"].casefold(), m["q"].casefold())
    if not t:
        a.value = {
            "week": "XXXX-WXX",
            "weekend": "XXXX-WXX-WE",
            "month": "XXXX-XX",
            "year": "XXXX",
            "quarter": "XXXX-QX",
            "day": "XXXX-XX-XX",
        }[p]
        return a
    step = {"this": 0, "next": 1, "last": -1, "after next": 2, "before last": -2}[q]
    if p in ("week", "weekend"):
        monday = t - _D(days=t.weekday()) + _D(days=7 * step)
        lo, hi = _midnight(monday), _midnight(monday + _D(days=7))
        iso = monday.isocalendar()
        a.value = f"{iso[0]}-W{iso[1]:02d}"
        if p == "weekend":
            lo, hi = _midnight(monday + _D(days=5)), _midnight(monday + _D(days=7))
            a.value += "-WE"
        a.grain = "week"
    elif p == "month":
        first = _add_months(t.replace(day=1), step)
        lo, hi = _month_span(first.year, first.month)
        a.value, a.grain = first.strftime("%Y-%m"), "month"
    elif p == "year":
        lo, hi = _dt.datetime(t.year + step, 1, 1), _dt.datetime(t.year + step + 1, 1, 1)
        a.value, a.grain = str(t.year + step), "year"
    elif p == "quarter":
        qn = (t.month - 1) // 3 + 1 + step
        y = t.year + (qn - 1) // 4
        qn = (qn - 1) % 4 + 1
        lo, hi = (
            _dt.datetime(y, 3 * qn - 2, 1),
            _midnight(_add_months(_dt.date(y, 3 * qn - 2, 1), 3)),
        )
        a.value, a.grain = f"{y}-Q{qn}", "quarter"
    else:  # end of the day
        lo, hi = _midnight(t), _midnight(t) + DAY
        a.value = _day_value(lo)
    if edge == "later" and q == "this":
        lo = max(lo, _midnight(t))  # "later this month": from today on
    a.lo, a.hi = lo, hi
    week = _D(days=7)
    if p == "weekend" and q == "next" and t.weekday() < 5:
        # As with "next Friday": the weekend of next week, or the coming one.
        a.alts = [(lo, hi), (lo - week, hi - week)]
    elif p == "week" and q == "this" and edge == "end" and t.weekday() == 6:
        # "the end of the week", said on a Sunday: the week ahead, or the one ending today.
        iso = (t + _D(days=1)).isocalendar()
        a.lo, a.hi, a.value = lo + week, hi + week, f"{iso[0]}-W{iso[1]:02d}"
        a.alts = [(lo + week, hi + week), (lo, hi)]
    if edge in ("end",):
        a.mod = "END"
    elif edge in ("start", "beginning", "early"):
        a.mod = "START"
    elif edge in ("middle", "mid"):
        a.mod = "MID"
    elif edge == "late":
        a.mod = "END"
    return a


def _atom_abs(kind: str, m: re.Match, c: _Ctx) -> _Atom | None:
    g = m.groupdict()
    t = c.today
    a = _Atom(m.start(), m.end(), "day", cue=kind, conf=0.9)
    if kind in ("iso",):
        y, mo, d = int(g["y"]), int(g["m"]), int(g["d"])
        return _fix(a, y, mo, d)
    if kind == "mmyyyy":  # "expires 09/2026"
        a.lo, a.hi = _month_span(int(g["y"]), int(g["m"]))
        a.grain, a.kind, a.value = "month", "period", f"{int(g['y'])}-{int(g['m']):02d}"
        return a
    if kind == "num":
        x, b, yr = int(g["a"]), int(g["b"]), g["y"]
        y = int(yr) if len(yr) == 4 else 2000 + int(yr) if int(yr) < 70 else 1900 + int(yr)
        dmy, mdy = _valid(y, b, x), _valid(y, x, b)
        order = (
            [("mdy", x, b), ("dmy", b, x)]
            if c.mdy and g["s"] != "."
            else [("dmy", b, x), ("mdy", x, b)]
        )
        ok = [(y, mo, d) for _, mo, d in order if _valid(y, mo, d)]
        if not ok:
            return None
        if dmy and mdy and x != b and t is not None:
            # Both readings valid: the tense picks the side of the anchor ("your next visit is
            # 11/04/2025", written in October, is 4 November); both readings are kept.
            tense = _tense(c.text, m.start())
            side = [r for r in ok if (_dt.date(*r) >= t) == (tense != "past")]
            if tense and side:
                ok = side + [r for r in ok if r not in side]
        _fix(a, *ok[0])
        if dmy and mdy and x != b:
            a.alts = [(_dt.datetime(*r), _dt.datetime(*r) + DAY) for r in ok]
            a.conf = 0.6
        return a
    if (
        kind == "short"
    ):  # 3/12, no year: day/month by jurisdiction, always two readings when both are real
        x, b = int(g["a"]), int(g["b"])
        before = c.text[max(0, m.start() - 12) : m.start()].casefold()
        if not re.search(r"\b(?:on|by|from|until|till|due|date|dated|before|after"
                         r"|ends?|expires?|starts?|begins?)\s*$", before):
            return None
        y = t.year if t else 2000
        order = [(x, b), (b, x)] if c.mdy else [(b, x), (x, b)]
        ok = [(mo, d) for mo, d in order if _valid(y, mo, d)]
        if not ok:
            return None
        if not t:
            a.value = f"XXXX-{ok[0][0]:02d}-{ok[0][1]:02d}"
            a.ambiguous_note = True  # type: ignore[attr-defined]
            return a
        readings = [_future(c, m.start(), mo, d) for mo, d in ok]
        _fix(a, *readings[0])
        if len(ok) == 2 and ok[0] != ok[1]:
            a.alts = [(_dt.datetime(*r), _dt.datetime(*r) + DAY) for r in readings]
            a.conf = 0.6
        return a
    mon = (g.get("mon") or "").casefold().rstrip(".")
    if kind in ("dmy", "mdy"):
        mo, d = _MONTHS[mon], int(g["d"])
        if g.get("y"):
            return _fix(a, int(g["y"]), mo, d)
        if g.get("ry") and t:
            return _fix(a, t.year + {"next": 1, "this": 0, "last": -1}[g["ry"].casefold()], mo, d)
        if not t:
            a.value = f"XXXX-{mo:02d}-{d:02d}"
            return a if _valid(2000, mo, d) else None
        return _fix(a, *_future(c, m.start(), mo, d))
    if kind == "my":
        mo = _MONTHS[mon]
        if g.get("y2"):
            g["y"] = "20" + g["y2"]
        pre = (g.get("pre") or "").casefold()
        if mon in _MONTH_WORDS and not g.get("y") and not pre:
            return None
        if mon in _MONTH_WORDS and m.group(0)[m.start("mon") - m.start()].islower():
            return None
        a.grain, a.kind = "month", "period"
        if g.get("y"):
            y = int(g["y"])
        elif t:
            if pre == "next":
                y = t.year + (1 if mo <= t.month else 0)
            elif pre == "last":
                y = t.year - (1 if mo >= t.month else 0)
            else:
                y = t.year if (mo >= t.month or _past_tense(c.text, m.start())) else t.year + 1
        else:
            a.value = f"XXXX-{mo:02d}"
            return a
        a.lo, a.hi = _month_span(y, mo)
        a.value = f"{y}-{mo:02d}"
        if pre in ("early",):
            a.mod = "START"
        elif pre in ("late", "end of"):
            a.mod = "END"
        elif pre == "mid":
            a.mod = "MID"
        a.start = (
            m.start("mon") if pre in ("in", "by", "since", "until", "till", "from") else m.start()
        )
        return a
    if kind == "ord":
        d = int(g["d"])
        if not 1 <= d <= 31:
            return None
        before = c.text[max(0, m.start() - 14) : m.start()].casefold()
        named = _WD_LAST.search(before)
        if named and t:
            # "Saturday 22nd": the nearest month where the 22nd is a Saturday
            wd = _WD_FORMS[named["wd"]]
            tense = _tense(c.text, m.start())
            near = [mm.replace(day=d) for mm in (_add_months(t.replace(day=1), k)
                                                 for k in range(-12, 13))
                    if d <= calendar.monthrange(mm.year, mm.month)[1]]
            near = [x for x in near if x.weekday() == wd and (
                tense is None or (x <= t if tense == "past" else x >= t))]
            if near:
                best = min(near, key=lambda x: abs(x - t))
                return _fix(a, best.year, best.month, best.day)
        if not re.search(
            r"\b(?:on|by|from|until|till|to|before|after|the|due|of)\s*$", before
        ) and not m.group(0).casefold().startswith("the"):
            return None
        if not t:
            a.value = f"XXXX-XX-{d:02d}"
            return a
        past = _past_tense(c.text, m.start())
        cand = t.replace(day=1)
        for k in (0, -1, -2) if past else (0, 1, 2):
            mm = _add_months(cand, k)
            if d <= calendar.monthrange(mm.year, mm.month)[1] and (
                (mm.replace(day=d) >= t) != past or mm.replace(day=d) == t
            ):
                return _fix(a, mm.year, mm.month, d)
        return None
    return None


def _valid(y: int, mo: int, d: int) -> bool:
    return 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]


def _future(c: _Ctx, at: int, mo: int, d: int) -> tuple[int, int, int]:
    """A day and month with no year: this year's, or the next one when it has passed (the last
    one, when the clause is in the past)."""
    t = c.today
    y = t.year
    if mo == 2 and d == 29:
        while not calendar.isleap(y):
            y += 1
    tense = _tense(c.text, at)
    target = _dt.date(y, mo, d)
    if tense == "past":
        if target > t:
            y -= 1
    elif tense == "future":
        if target < t:
            y += 1
    elif target < t:
        # No tense either way: the nearer of this year's and next year's.
        nxt = y + 1
        while mo == 2 and d == 29 and not calendar.isleap(nxt):
            nxt += 1
        if (_dt.date(nxt, mo, d) - t) < (t - target):
            y = nxt
    elif target > t:
        prev = y - 1
        while mo == 2 and d == 29 and not calendar.isleap(prev):
            prev -= 1
        if (t - _dt.date(prev, mo, d)) < (target - t):
            y = prev
    if not _valid(y, mo, d):
        y += 1 if tense != "past" else -1
    return y, mo, d


def _fix(a: _Atom, y: int, mo: int, d: int) -> _Atom | None:
    if not _valid(y, mo, d):
        return None
    a.lo = _dt.datetime(y, mo, d)
    a.hi = a.lo + DAY
    a.value = _day_value(a.lo)
    return a


def _atom_clock(m: re.Match, c: _Ctx) -> _Atom | None:
    a = _Atom(m.start(), m.end(), "clock", grain="minute", cue=m.group(0).casefold())
    if m["h"] is not None:
        h, mi = int(m["h"]), int(m["mi"] or 0)
        if not 1 <= h <= 12 or mi > 59:
            return None
        pm = m["ap"].casefold().startswith("p")
        a.hour, a.minute = (h % 12) + (12 if pm else 0), mi
    elif m["h24"] is not None:
        a.hour, a.minute = int(m["h24"]), int(m["m24"])
        if (
            0 < a.hour < 12
            and not m.group(0).casefold().rstrip().endswith(("h", "hrs", "hr"))
            and not m["h24"].startswith("0")
        ):
            a.open_ampm = True
    elif m["hhmm"] is not None:
        a.hour, a.minute = int(m["hhmm"]), int(m["mm"])
    elif m["half"] is not None:
        hw = m["hw"].casefold()
        h = int(hw) if hw.isdigit() else _NUM_WORDS[hw]
        if not 1 <= h <= 12:
            return None
        ph = m["half"].casefold()
        before = c.text[max(0, m.start() - 16) : m.start()]
        if ph == "half" and not re.search(
                r"(?i)\b(?:at|by|around|about|from|till|until)\s+$", before):
            return None  # "half 3" is 3:30 only after a time cue
        if ph[0].isdigit() and ph.endswith("to") and "minute" not in ph and not re.search(
                r"(?i)\b(?:at|by|around|about|until|till|before|after)\s+$", before):
            return None  # "6 to 10 this morning", "9 to 5": two hours, not minutes to the hour
        if ph.startswith("half"):
            a.hour, a.minute = h, 30
        elif ph.startswith("quarter past"):
            a.hour, a.minute = h, 15
        elif ph.startswith("quarter to"):
            a.hour, a.minute = (h - 1) or 12, 45
        else:
            mins = m["mins"].casefold().replace("-", " ")
            n = (
                int(mins)
                if mins.isdigit()
                else {"five": 5, "ten": 10, "twenty": 20, "twenty five": 25}[mins]
            )
            if m["pt"].casefold() == "past":
                a.hour, a.minute = h, n
            else:
                a.hour, a.minute = (h - 1) or 12, 60 - n
        a.open_ampm = True
    elif m["oc"] is not None:
        w = m["oc"].casefold()
        h = int(w) if w.isdigit() else _NUM_WORDS[w]
        if not 1 <= h <= 12:
            return None
        a.hour, a.open_ampm = h, True
    else:
        n = m["named"].casefold()
        a.hour = 0 if n == "midnight" else 12
    return a


def _atom_bare(m: re.Match, c: _Ctx) -> _Atom | None:
    h, mi = int(m["h"]), int(m["mi"] or 0)
    listed = m["cue"].casefold() in ("and", "to")  # "between 8 and 12": the digit before is an hour
    if h > 23 or not listed and re.search(r"\d\s*$", c.text[max(0, m.start() - 8) : m.start()]):
        return None
    after = c.text[m.end() : m.end() + 14]
    if _NOT_TIME_AFTER.match(after) and not re.match(
        r"(?i)\s*(?:am|pm|a\.m|p\.m|o'?clock|hrs?)\b", after
    ):
        return None
    if m["cue"].casefold() in ("and", "to") and not re.search(
        r"(?i)\b(?:between|from)\b[^.;]{0,25}$", c.text[max(0, m.start() - 40) : m.start()]
    ):
        return None
    a = _Atom(m.start("h"), m.end(), "clock", grain="minute", cue=m["cue"].casefold(), conf=0.7)
    a.hour, a.minute = h, mi
    a.open_ampm = 1 <= h <= 12 and not (m["mi"] and h == 0)
    if m["ish"]:
        a.mod = "APPROX"
    return a


def _atom_part(m: re.Match, c: _Ctx) -> _Atom:
    p = m["p"].casefold()
    q = (m["q"] or "").casefold()
    a = _Atom(
        m.start(),
        m.end(),
        "part",
        grain="minute",
        part=_PARTS[p],
        cue=m.group(0).casefold(),
        lang="sw" if p in ("asubuhi", "mchana", "alasiri", "jioni", "usiku") else "en",
    )
    if q in ("tomorrow", "yesterday"):
        a.offset = {"days": 1 if q == "tomorrow" else -1}
    if q == "last":  # "last night" began yesterday
        a.offset = {"days": -1}
    if q in ("by",):
        a.mod = "ON_OR_BEFORE"
    if q.startswith("on "):
        return _Atom(m.start("p"), m.end(), "part", grain="minute", part=_PARTS[p], cue=p)
    return a


def _atom_sw_clock(m: re.Match, c: _Ctx) -> _Atom | None:
    w = re.sub(r"\s+", " ", m["h"].casefold())
    h = int(w) if w.isdigit() else _SW_HOURS.get(w)
    if not h or not 1 <= h <= 12:
        return None
    h12 = (h + 6 - 1) % 12 + 1  # saa moja -> 7, saa sita -> 12, saa saba -> 1
    frac = (m["frac"] or "").casefold()
    mi = 30 if "nusu" in frac else 15 if frac == "na robo" else 0
    if "kasoro" in frac:
        h12, mi = (h12 - 1) or 12, 45
    part = (m["p"] or "").casefold()
    a = _Atom(m.start(), m.end(), "clock", grain="minute", cue=m.group(0).casefold(), lang="sw")
    if part in ("asubuhi", "alfajiri"):
        a.hour = h12 % 12 if h12 != 12 or part == "alfajiri" else 12
        if part == "asubuhi" and h12 == 12:
            a.hour = 12
    elif part in ("mchana", "alasiri", "jioni"):
        a.hour = h12 % 12 + 12 if h12 != 12 else 12
    elif part == "usiku":
        a.hour = h12 % 12 + 12 if h12 >= 7 and h12 != 12 else h12 % 12
    else:
        a.hour, a.open_ampm = h12, True
    a.minute = mi
    return a


def _atom_duration(m: re.Match, c: _Ctx) -> _Atom | None:
    n = _num(m["n"] or m["n2"])
    u = (m["unit"] or m["unit2"]).casefold().rstrip("s")
    if re.match(r"(?:business|working|work|bank|clear)[\s-]*day|workday", u):
        u = "business day"
    code = {
        "business day": "BD",  # not TIMEX3: it has no working day; P5BD is five working days
        "min": "TM",
        "minute": "TM",
        "mins": "TM",
        "hour": "TH",
        "hr": "TH",
        "day": "D",
        "night": "D",
        "week": "W",
        "wk": "W",
        "fortnight": "W",
        "month": "M",
        "mth": "M",
        "year": "Y",
        "yr": "Y",
    }[u]
    if u == "fortnight":
        n *= 2
    start = m.start("n") if m["n"] else m.start()
    v = ("PT" + str(n) + code[1]) if code.startswith("T") else ("P" + str(n) + code)
    return _Atom(
        start,
        m.end(),
        "duration",
        value=v if code != "BD" else f"P{n}BD",
        cue=(m["cue"] or "long").casefold(),
        conf=0.85,
    )


def _atom_set(m: re.Match, c: _Ctx) -> _Atom:
    g = {k: (v or "").casefold() for k, v in m.groupdict().items()}
    if g["wd"]:
        v = f"XXXX-WXX-{_WD_FORMS[g['wd'].rstrip('.')] + 1}"
    elif g["mday"]:
        v = f"XXXX-XX-{int(g['md']):02d}"
    elif g["qt"]:
        v = "P3M"
    elif g["n"]:
        unit = g["nu"].rstrip("s")
        v = f"P{'T' if unit == 'hour' else ''}{_num(g['n'])}{unit[0].upper()}"
    elif g["u"]:
        v = {
            "day": "P1D",
            "morning": "TMO",
            "evening": "TEV",
            "night": "TNI",
            "week": "P1W",
            "month": "P1M",
            "year": "P1Y",
            "weekday": "XXXX-WXX-WD",
            "weekend": "XXXX-WXX-WE",
        }[g["u"]]
    elif g["adv"]:
        v = {
            "daily": "P1D",
            "nightly": "P1D",
            "weekly": "P1W",
            "fortnightly": "P2W",
            "monthly": "P1M",
            "yearly": "P1Y",
            "annually": "P1Y",
            "hourly": "PT1H",
        }[g["adv"]]
    else:
        v = {"day": "P1D", "week": "P1W", "month": "P1M", "year": "P1Y"}[g["ku"]]
    return _Atom(m.start(), m.end(), "set", value=v, cue=m.group(0).casefold(), conf=0.85)


_DUR_CODE = {"min": "TM", "minute": "TM", "hour": "TH", "hr": "TH", "day": "D", "week": "W",
             "wk": "W", "fortnight": "W", "month": "M", "mth": "M", "year": "Y", "yr": "Y"}


def _atom_day_range(m: re.Match, c: _Ctx) -> _Atom | None:
    d1, d2 = int(m["d1"]), int(m["d"])
    mo = _MONTHS[m["mon"].casefold().rstrip(".")]
    if not 1 <= d1 < d2 <= 31:
        return None
    if m["sep"].casefold() == "and" and (m["lead"] or "").casefold() != "between":
        return None  # "15th and 19th January" are two days
    if m["y"]:
        y = int(m["y"])
    elif c.today:
        y = _future(c, m.start(), mo, d1)[0]
    else:
        return _Atom(m.start(), m.end(), "day",
                     value=f"XXXX-{mo:02d}-{d1:02d}/XXXX-{mo:02d}-{d2:02d}",
                     cue="range")
    if not (_valid(y, mo, d1) and _valid(y, mo, d2)):
        return None
    a = _Atom(m.start(), m.end(), "day", cue="range", conf=0.85)
    a.lo, a.hi = _dt.datetime(y, mo, d1), _dt.datetime(y, mo, d2) + DAY
    a.value = f"{y}-{mo:02d}-{d1:02d}/{y}-{mo:02d}-{d2:02d}"
    a.is_range = True  # type: ignore[attr-defined]
    return a


def _atom_month_range(m: re.Match, c: _Ctx) -> _Atom | None:
    lead, sep = (m["lead"] or "").casefold(), m["sep"].casefold()
    if sep == "and" and lead != "between" or m["m1"].islower() or m["m2"].islower():
        return None
    m1, m2 = (_MONTHS[m[k].casefold().rstrip(".")] for k in ("m1", "m2"))
    if m1 == m2:
        return None
    a = _Atom(m.start(), m.end(), "day", cue="range", conf=0.8)
    a.is_range = True  # type: ignore[attr-defined]
    t = c.today
    if m["y"]:
        y2 = int(m["y"])
        y1 = y2 - (m1 > m2)
    elif t:
        y1 = t.year
        y2 = y1 + (m1 > m2)
        over = _month_span(y2, m2)[1].date() <= t
        if over and not _past_tense(c.text, m.start()):
            y1, y2 = y1 + 1, y2 + 1
    else:
        a.value = f"XXXX-{m1:02d}/XXXX-{m2:02d}"
        return a
    a.lo, a.hi = _month_span(y1, m1)[0], _month_span(y2, m2)[1]
    a.value = f"{y1}-{m1:02d}/{y2}-{m2:02d}"
    return a


def _atom_holiday(m: re.Match, c: _Ctx) -> _Atom | None:
    mo, d = _HOLIDAYS[m["h"].casefold().replace("’", "'")]
    a = _Atom(m.start(), m.end(), "day", cue=m["h"].casefold(), conf=0.8)
    if not c.today:
        a.value = f"XXXX-{mo:02d}-{d:02d}"
        return a
    return _fix(a, *_future(c, m.start(), mo, d))


def _atom_duration_bare(m: re.Match, c: _Ctx) -> _Atom | None:
    before = c.text[max(0, m.start() - 12) : m.start()].casefold()
    if re.search(r"\b(?:in|within|next|past|last|the|every|each|per)\s*$", before):
        return None  # "in 3 days" is a date, "the next 3 days" a period, "every 2 weeks" a set
    n = _num(m["n"])
    u = m["unit"].casefold()
    if re.fullmatch(r"(?i)2day", m.group(0)):
        return None  # "today", in a text message
    u = "min" if u.startswith("min") else u.rstrip("s")
    code = _DUR_CODE.get(u)
    if code is None:
        return None
    if u == "fortnight":
        n *= 2
    if code == "TH" and (m["half"] or m["n3"]):
        mins = 30 if m["half"] else int(m["n3"])
        v = f"PT{n}H{mins}M"
    elif m["half"]:
        return None  # "two and a half weeks": no exact TIMEX3 value worth guessing
    else:
        v = ("PT" + str(n) + code[1]) if code.startswith("T") else ("P" + str(n) + code)
    return _Atom(m.start(), m.end(), "duration", value=v, cue="", conf=0.75)


def _atom_sw_duration(m: re.Match, c: _Ctx) -> _Atom:
    n = _SW_NUM.get(m["n"].casefold()) or int(m["n"])
    code = {"siku": "D", "wiki": "W", "mwezi": "M", "miezi": "M", "mwaka": "Y", "miaka": "Y",
            "dakika": "TM"}[m["u"].casefold()]
    v = ("PT" + str(n) + "M") if code == "TM" else f"P{n}{code}"
    return _Atom(m.start(), m.end(), "duration", value=v, cue=m["u"].casefold(), conf=0.85,
                 lang="sw")


def _atom_extra_set(m: re.Match, c: _Ctx) -> _Atom:
    if "wd" in m.groupdict() and m["wd"]:
        v = f"XXXX-WXX-{_WD_FORMS[m['wd'].casefold()[:-1]] + 1}"
        lang = "en"
    else:
        v = {"siku": "P1D", "wiki": "P1W", "mwezi": "P1M", "mwaka": "P1Y"}[m["u"].casefold()]
        lang = "sw"
    return _Atom(m.start(), m.end(), "set", value=v, cue=m.group(0).casefold(), conf=0.85,
                 lang=lang)


# ── joining ──────────────────────────────────────────────────────────────────

_JOIN_DT = re.compile(
    r"(?i)^\s*(?:,\s*)?(?:at|by|around|about|from|on|@|-|,|before|after|in\s+the|this|from\s+about|between)?\s*(?:,\s*)?$"
)
# "moved from Saturday to next Saturday": two dates, not a span of days.
_MOVED = re.compile(
    r"(?i)\b(?:moved|changed|shifted|rescheduled|postponed|brought\s+forward)\s+from\s+$")
_JOIN_RANGE = re.compile(r"(?i)^\s*(?:to|till|til|until|-|–|—|through|thru|and)\s*$")
# A deadline word between a day and its time: "next tomorrow b4 5pm", "Friday no later than 4pm".
# Only from a day to a clock or part of day, so "9am until Friday" stays two mentions.
_JOIN_DEADLINE = re.compile(
    r"(?i)^\s*(?:,\s*)?(?:b4|until|till|til|latest(?:\s+by)?|no\s+later\s+than|"
    r"not\s+later\s+than|on\s+or\s+before)\s*(?:,\s*)?$"
)


def _place_time(a: _Atom, day: _dt.date | None, c: _Ctx) -> None:
    """Give a clock or part of day its date and interval."""
    if a.kind == "clock":
        if day is None:
            a.value = f"T{a.hour:02d}:{a.minute:02d}"
            return
        base = _midnight(day)
        same_day = c.anchor is not None and day == c.anchor.date()
        if a.hour == 0 and a.minute == 0 and "midnight" in (a.cue or "") and same_day:
            base += DAY  # "till midnight", said at 19:00: the coming one
        am = base + _D(hours=a.hour, minutes=a.minute)
        readings = [am]
        if a.open_ampm and a.hour < 12:
            readings.append(am + _D(hours=12))
        lo = readings[0]
        a.lo, a.hi = lo, lo + MIN
        a.value = lo.strftime("%Y-%m-%dT%H:%M")
        if len(readings) > 1:
            a.alts = [(r, r + MIN) for r in readings]
    elif a.kind == "part":
        s, e = a.part or (0, 24)
        if day is None:
            a.value = {(6, 12): "TMO", (12, 17): "TAF", (17, 21): "TEV", (21, 30): "TNI"}.get(
                (s, e), "T12:00"
            )
            return
        a.lo = _midnight(day) + _D(hours=s)
        a.hi = _midnight(day) + _D(hours=e)
        a.value = day.isoformat() + {
            (6, 12): "TMO",
            (12, 17): "TAF",
            (17, 21): "TEV",
            (21, 30): "TNI",
        }.get((s, e), "")


def _order_ampm(a: _Atom, c: _Ctx) -> None:
    """A clock time with no am or pm, standing alone: which reading comes first.

    On the day the text was written, the next one after the anchor ("ready at
    4:45", written at 16:00, is 16:45). On another day, 1 to 6 o'clock reads as
    the afternoon and 7 to 11 as the morning. Both readings are kept either way.
    """
    (am, _), (pm, _) = sorted(a.alts)
    if c.anchor is not None and am.date() == c.anchor.date():
        first = am if am >= c.anchor else pm
    else:
        first = pm if 1 <= am.hour <= 6 else am
    second = pm if first is am else am
    a.alts = [(first, first + MIN), (second, second + MIN)]
    a.lo, a.hi = first, first + MIN
    a.value = first.strftime("%Y-%m-%dT%H:%M")


def _resolve_part(clock: _Atom, part: tuple[int, int] | None) -> None:
    """An open am/pm settles by the part of day: "this evening around 7" is 19:00."""
    if part is None or not clock.open_ampm or clock.hour is None:
        return
    s, e = part
    if e > 24:
        s = 18  # people say "8 tonight", although the night itself starts later
    for h in (clock.hour, clock.hour + 12):
        if s <= h < e or s <= h + 24 < e:
            clock.hour, clock.open_ampm = h % 24, False
            return


def _mentions(text: str, c: _Ctx) -> list[_Atom]:
    atoms: list[_Atom] = []

    def take(rx: re.Pattern, fn) -> None:
        for m in rx.finditer(text):
            a = fn(m)
            if a is not None:
                atoms.append(a)

    take(_RE_SET, lambda m: _atom_set(m, c))
    take(_RE_DURATION, lambda m: _atom_duration(m, c))
    take(_RE_DURATION_BARE, lambda m: _atom_duration_bare(m, c))
    take(_RE_DAY_RANGE, lambda m: _atom_day_range(m, c))
    take(_RE_MONTH_RANGE, lambda m: _atom_month_range(m, c))
    take(_RE_WD_CHAIN, lambda m: _atom_wd_chain(m, c))
    take(_RE_HALF_HOUR, lambda m: _Atom(m.start(), m.end(), "duration", value="PT30M",
                                        cue=m.group(0).casefold(), conf=0.85))
    take(_RE_WD_RANGE, lambda m: _atom_wd_range(m, c))
    take(_RE_HOLIDAY, lambda m: _atom_holiday(m, c))
    take(_RE_SW_DURATION, lambda m: _atom_sw_duration(m, c))
    take(_RE_SW_SET, lambda m: _atom_extra_set(m, c))
    take(_RE_SET_PLURAL, lambda m: _atom_extra_set(m, c))
    take(_RE_PERIOD, lambda m: _atom_period(m, c))
    take(_RE_OFFSET, lambda m: _atom_offset(m, c))
    take(_RE_SW_OFFSET, lambda m: _atom_sw_offset(m, c))
    take(_RE_WEEK_ON, lambda m: _week_on(m, c))
    take(_RE_CHAIN, lambda m: _atom_chain(m, c))
    for kind, rx in _RE_ABS:
        take(rx, lambda m, k=kind: _atom_abs(k, m, c))
    take(
        _RE_WEEKDAY,
        lambda m: _atom_weekday(
            m,
            c,
            _WD_FORMS[m["wd"].casefold().rstrip(".")],
            re.sub(r"\s+", " ", (m["q"] or "").casefold()),
            (m["wk"] or m["wk2"] or "").casefold() or None,
        ),
    )
    take(_RE_SW_WEEKDAY, lambda m: _sw_weekday(m, c))
    take(_RE_SW_CLOCK, lambda m: _atom_sw_clock(m, c))
    take(_RE_CLOCK, lambda m: _atom_clock(m, c))
    for m in _RE_HHRANGE.finditer(text):
        atoms.extend(_atoms_hhrange(m, c))
    take(_RE_BARE, lambda m: _atom_bare(m, c))
    take(_RE_PART, lambda m: _atom_part(m, c))
    take(_RE_DAYWORD, lambda m: _atom_dayword(m, c))
    if not c.language and _looks_hausa(text):
        c.language = "ha"
    if c.language in _DAY_WORDS_PLAIN:
        rx = re.compile(
            r"(?i)(?<![\w])(?P<w>" + "|".join(_DAY_WORDS_PLAIN[c.language]) + r")(?![\w])"
        )
        take(rx, lambda m: _atom_dayword(m, c))
    if c.language == "ha":
        take(_RE_HA_PART, lambda m: _Atom(m.start(), m.end(), "part", grain="minute",
                                          part=_PARTS[m["p"].casefold()],
                                          cue=m.group(0).casefold(), lang="ha"))
    # longest first, earliest first; drop anything inside a kept atom
    atoms.sort(key=lambda a: (-(a.end - a.start), a.start))
    kept: list[_Atom] = []
    for a in atoms:
        if a.conf < 0.55 and a.kind == "day" and not a.cue:
            continue
        if any(a.start < k.end and k.start < a.end for k in kept):
            continue
        kept.append(a)
    kept.sort(key=lambda a: a.start)
    # "Wednesday 3 June": the date decides, the weekday only names it.
    out: list[_Atom] = []
    for a in kept:
        if (out and getattr(out[-1], "names_day", False) and a.kind == "day"
                and not getattr(a, "names_day", False) and a.lo is not None
                and re.fullmatch(r"\s*,?\s*(?:the\s+)?", text[out[-1].end : a.start])):
            a.start = out[-1].start
            out[-1] = a
            continue
        out.append(a)
    return _weekday_lists(text, out)


_LIST_GAP = re.compile(r"(?i)^\s*(?:,\s*)?(?:(?:and|&|or)\s+|&)?\s*$")


def _is_list_gap(text: str, prev: _Atom, nxt: _Atom) -> bool:
    gap = text[prev.end : nxt.start]
    return (
        bool(gap.strip())
        and bool(_LIST_GAP.match(gap))
        and _drop_stop(text, prev.start, prev.end) == prev.end
    )


def _weekday_lists(text: str, atoms: list[_Atom]) -> list[_Atom]:
    """"Every Tuesday and Thursday": the days listed after a repeated weekday repeat too."""
    out: list[_Atom] = []
    for a in atoms:
        prev = out[-1] if out else None
        k = len(out) - 1
        while k > 0 and out[k].kind in ("clock", "part") and _JOIN_DT.match(
            text[out[k - 1].end : out[k].start]
        ):
            k -= 1  # "every Monday at 9 and Thursday": the repeat before its time
        head = out[k] if out else None
        if (
            prev is not None
            and head is not None
            and head.kind == "set"
            and (head.value or "").startswith("XXXX-WXX-")
            and getattr(a, "is_weekday", False)
            and _is_list_gap(text, prev, a)
        ):
            wd = _WD_FORMS[text[a.start : a.end].casefold().rstrip(".")]
            a = _Atom(a.start, a.end, "set", value=f"XXXX-WXX-{wd + 1}",
                      cue=text[a.start : a.end].casefold(), conf=min(prev.conf, 0.8),
                      lang=a.lang)
        out.append(a)
    return out


def _share_times(text: str, merged: list[list[_Atom]]) -> None:
    """"Every Tuesday and Thursday at 3pm": the time after the last day holds for each."""
    k = len(merged) - 1
    while k > 0:
        last = merged[k]
        times = [x for x in last[1:] if x.kind in ("clock", "part")]
        j = k
        while (
            times
            and j > 0
            and last[0].kind == "set"
            and len(merged[j - 1]) == 1
            and merged[j - 1][0].kind == "set"
            and (merged[j - 1][0].value or "").startswith("XXXX-WXX-")
            and _is_list_gap(text, merged[j - 1][0], merged[j][0])
        ):
            j -= 1
            for x in times:
                shared = dataclasses.replace(x)
                shared.shared = True  # type: ignore[attr-defined]
                merged[j].append(shared)
        k = j - 1 if j < k else k - 1


def _week_on(m: re.Match, c: _Ctx) -> _Atom:
    wd = _WD_FORMS[m["wd"].casefold().rstrip(".")]
    a = _Atom(
        m.start(), m.end(), "day", cue="a week " + m["wd"].casefold(), value=f"XXXX-WXX-{wd + 1}"
    )
    if c.today:
        a.lo = _midnight(_next_weekday(c.today, wd, include_today=False) + _D(days=7))
        a.hi, a.value = a.lo + DAY, _day_value(a.lo)
    return a


def _sw_weekday(m: re.Match, c: _Ctx) -> _Atom:
    wd = _SW_WEEKDAYS[m["wd"].casefold()]
    q = {"ijayo": "next", "iliyopita": "last", "hii": "this", "": ""}[(m["q"] or "").casefold()]
    fake = re.match(r"(?P<wd>\w+)", m["wd"])
    a = _atom_weekday(m, c, wd, q, None, lang="sw")
    del fake
    return a


_PART_CODE = {(6, 12): "TMO", (12, 17): "TAF", (17, 21): "TEV", (21, 30): "TNI"}


def _set_base(value: str | None) -> str | None:
    """The TIMEX3 stem a repeat's time of day is written on, or None if it takes none."""
    if value and value.startswith("XXXX-WXX-"):
        return value  # every Saturday, every weekday
    if value in ("P1D", "TMO", "TAF", "TEV", "TNI"):
        return "XXXX-XX-XX"  # every day, daily, every morning
    return None


def _timed_set(s: _Atom, a: _Atom | None, b: _Atom | None, part: _Atom | None) -> _Atom:
    """A repeat with its time of day: "every Saturday morning" is ``XXXX-WXX-6TMO``.

    A clock time with no word for morning or evening reads as the afternoon from
    1 to 6 and the morning from 7 to 12, as on a day other than the anchor's, at
    a lower confidence: a repeat has no date to show both readings on.
    """
    base = _set_base(s.value) or ""
    span = part.part if part is not None else next(
        (k for k, v in _PART_CODE.items() if v == s.value), None
    )
    for x in (a, b):
        if x is not None:
            _resolve_part(x, span)
    if a is not None and b is not None:
        _settle_pair(a, b)
    for x in (a, b):
        if x is not None and x.open_ampm and x.hour is not None:
            x.hour += 12 if 1 <= x.hour <= 6 else 0
            x.open_ampm = False
            s.conf = min(s.conf, 0.6)
    if a is not None and b is not None:
        s.value = f"{base}T{a.hour:02d}:{a.minute:02d}/{base}T{b.hour:02d}:{b.minute:02d}"
    elif a is not None:
        s.value = f"{base}T{a.hour:02d}:{a.minute:02d}"
    elif span is not None:
        s.value = base + _PART_CODE.get(span, "")
    return s


def _settle_pair(a: _Atom, b: _Atom) -> None:
    """The half of the day for two clock times in a range, from each other."""
    if a.hour is None or b.hour is None:
        return
    if a.open_ampm and not b.open_ampm:
        if a.hour < 12 and a.hour + 12 <= b.hour:
            a.hour += 12  # "between 2 and 4pm"
        a.open_ampm = False
    elif b.open_ampm and not a.open_ampm:
        if b.hour < 12 and b.hour <= a.hour < b.hour + 12:
            b.hour += 12  # "2pm-4"
        b.open_ampm = False
    elif a.open_ampm and b.open_ampm and b.hour < a.hour:
        b.hour += 12  # "8-5": a working day
        a.open_ampm = b.open_ampm = False


def _day_hours(day: _Atom, a: _Atom, b: _Atom, part: tuple[int, int] | None) -> _Atom:
    """A day, or a span of days, with its hours: "Friday 8-5", "Mon-Fri 8am-5pm".

    One range: ``start`` is the first day at the opening time, ``end`` the last
    day at the closing time. Over several days the hours hold on each of them.
    """
    _resolve_part(a, part)
    _resolve_part(b, part)
    _settle_pair(a, b)
    a.kind_out = "range"
    a.is_range = True  # type: ignore[attr-defined]
    a.alts = []
    if day.lo is None or day.hi is None:
        first, _, last = (day.value or "").partition("/")
        last = last or first
        a.value = f"{first}T{a.hour:02d}:{a.minute:02d}/{last}T{b.hour:02d}:{b.minute:02d}"
        a.lo = a.hi = None
        return a
    first_day, last_day = day.lo, day.hi - DAY

    def bounds(h1: int, h2: int) -> tuple[_dt.datetime, _dt.datetime]:
        lo = first_day + _D(hours=h1, minutes=a.minute)
        hi = last_day + _D(hours=h2, minutes=b.minute)
        return lo, (hi + DAY if hi <= lo else hi)

    a.lo, a.hi = bounds(a.hour, b.hour)
    if a.open_ampm and b.open_ampm and b.hour < 12:
        # "Friday 9-11": morning or evening, both kept
        readings = [(a.lo, a.hi), bounds(a.hour + 12, b.hour + 12)]
        if 1 <= a.hour <= 6:
            readings.reverse()
        a.alts = readings
        a.lo, a.hi = readings[0]
    a.value = f"{a.lo:%Y-%m-%dT%H:%M}/{a.hi:%Y-%m-%dT%H:%M}"
    return a


# Words whose full stop is their own, not the sentence's: "Fri.", "Dec.", "hrs.", "p.m.".
_ABBREV = (
    {w for w in _WD_FORMS if w not in _WEEKDAYS}
    | {w for w in _MONTHS if len(w) < 5 and w not in ("may", "june", "july")}
    | {"hr", "hrs", "min", "mins", "wk", "wks", "mth", "mths", "yr", "yrs", "approx"}
)
_LAST_WORD = re.compile(r"(?:[A-Za-z]\.)*[A-Za-z]+$")


def _drop_stop(text: str, start: int, end: int) -> int:
    """``end`` without a sentence's full stop: "5pm." ends at "5pm", "5 p.m." keeps its dot."""
    if end - start < 2 or text[end - 1] != ".":
        return end
    word = _LAST_WORD.search(text, start, end - 1)
    if word and ("." in word.group() or word.group().lower() in _ABBREV):
        return end
    return end - 1


def _event_date(text: str, x: _Atom, before: list[_Atom]) -> _dt.datetime | None:
    """The date the text gave earlier for the event ``x`` counts from.

    "Invoice dated August 1; payment due 30 days after the invoice": August 1.
    """
    stem = (x.rel or "").removeprefix("event:")[:4]
    for d in reversed(before):
        if d.lo is not None and d.kind_out in ("date", "datetime") and re.search(
            rf"(?i)\b{re.escape(stem)}\w*(?:\s+(?:is|was|date|dated|on|of|placed|sent|received))*"
            r"[\s:,]+$", text[max(0, d.start - 40) : d.start]
        ):
            return _midnight(d.lo.date())
    return None


def _hour_range(text: str, a: _Atom, b: _Atom) -> bool:
    gap = text[a.end : b.start]
    return bool(_JOIN_RANGE.match(gap)) and (
        gap.strip().casefold() != "and"
        or bool(re.search(r"(?i)\bbetween\s*$", text[max(0, a.start - 12) : a.start]))
    )


def _finish(text: str, atoms: list[_Atom], c: _Ctx) -> list[TimeMention]:
    # 1. day + clock/part (either order), part + clock
    merged: list[list[_Atom]] = []
    for a in atoms:
        if merged:
            prev = merged[-1]
            gap = text[prev[-1].end : a.start]
            kinds = {x.kind for x in prev}
            fits = (
                a.kind in ("clock", "part")
                and kinds & {"day", "clock", "part"}
                and not (kinds & {"clock"} and a.kind == "clock")
            ) or (a.kind == "day" and kinds <= {"clock", "part"})
            clocks = [x for x in prev if x.kind == "clock"]
            if _drop_stop(text, prev[-1].start, prev[-1].end) != prev[-1].end:
                merged.append([a])  # "Every Saturday. Morning is busy.": a sentence ended
                continue
            if (
                prev[0].kind == "set"
                and _set_base(prev[0].value) is not None
                and a.kind not in kinds
                and a.kind in ("clock", "part")
                and _JOIN_DT.match(gap)
                and len(gap) <= 12
            ):
                prev.append(a)  # "every Saturday morning", "daily at 6pm"
                continue
            if (
                a.kind in ("clock", "part")
                and kinds == {"day"}
                and _JOIN_DEADLINE.match(gap)
            ):
                prev.append(a)  # "tomorrow b4 noon": the time is the day's deadline
                continue
            if (
                a.kind == "clock"
                and kinds & {"day", "set"}
                and len(clocks) == 1
                and prev[-1] is clocks[0]
                and _JOIN_RANGE.match(gap)
                and (
                    gap.strip().casefold() != "and"
                    or re.search(r"(?i)\bbetween\s*$", text[: clocks[0].start])
                )
            ):
                prev.append(a)  # "Friday 8-5", "Mon to Sat, 9am-6pm": the hours of those days
                continue
            if (
                (a.kind == "day" and not getattr(a, "is_range", False) or a.kind == "part")
                and len(merged) > 1
                and len(prev) == 1
                and prev[0].kind == "clock"
                and len(merged[-2]) == 1
                and merged[-2][0].kind == "clock"
                and _hour_range(text, merged[-2][0], prev[0])
                and re.fullmatch(r"\s+(?:on\s+|in\s+the\s+)?|\s*,\s*", gap)
            ):
                merged.pop()
                merged[-1] += [prev[0], a]  # "between 2 and 4pm today", "from 6 to 10 this morning"
                continue
            pair = getattr(a, "pair", False)
            if pair and kinds not in ({"day"}, {"set"}) or getattr(prev[-1], "pair", False):
                fits = False
            if fits and _JOIN_DT.match(gap) and len(gap) <= 12:
                prev.append(a)
                continue
        merged.append([a])
    _share_times(text, merged)
    out: list[_Atom] = []
    last_day: _dt.datetime | None = None
    following: dict[int, _dt.datetime] = {}
    for k, group in enumerate(merged):
        x = group[0]
        if (
            x.rel == "previous"
            and re.search(r"(?:before|after)$", x.cue or "")
            or (x.rel or "").startswith("event:")
        ) and k + 1 < len(merged):
            nxt = merged[k + 1][0]
            between = text[x.end : nxt.start]
            if (
                nxt.lo is not None
                and nxt.rel is None
                and len(between) <= 40
                and not re.search(r"[.;!?\n]", between)
            ):
                following[k] = _midnight(nxt.lo.date())
    for k, group in enumerate(merged):
        day = next((x for x in group if x.kind == "day"), None)
        clock = next((x for x in group if x.kind == "clock"), None)
        part = next((x for x in group if x.kind == "part"), None)
        lead = group[0]
        # chained: resolve against the previous date in the text
        for x in group:
            if (x.rel or "").startswith("event:") and k not in following:
                dated = _event_date(text, x, out)
                if dated is not None:
                    following[k] = dated
            if (x.rel or "").startswith("event:") and x.offset is not None and k in following:
                x.rel = (
                    "previous"  # "30 days after invoice dated 3 November": the date that follows
                )
            step = getattr(x, "wd_step", None)
            if step is not None:
                base = following.get(k) or last_day
                if base is not None:
                    wd, way = step
                    ahead = (way * (wd - base.weekday())) % 7 or 7
                    x.lo = base + _D(days=way * ahead)
                    x.hi, x.value = x.lo + DAY, _day_value(x.lo)
            if x.rel == "previous" and x.offset is not None:
                base = following.get(k) or last_day or (_midnight(c.today) if c.today else None)
                if base is not None:
                    unit, n = next(iter(x.offset.items()))
                    _shift(
                        x, base, unit.rstrip("s"), n, {"day": 1, "week": 7}.get(unit.rstrip("s")), c
                    )
                    _range_to(
                        x, base, unit.rstrip("s"), {"day": 1, "week": 7}.get(unit.rstrip("s")), c
                    )
                    x.lo = (
                        x.lo.replace(hour=0, minute=0) if unit not in ("hours", "minutes") else x.lo
                    )
                    if unit not in ("hours", "minutes") and not getattr(x, "is_range", False):
                        x.hi = x.lo + DAY
                        x.value = _day_value(x.lo)
                x.rel = (
                    "following"
                    if k in following
                    else "previous"
                    if last_day is not None
                    else "anchor"
                )
        if part is not None and part.offset and c.today:
            when = _midnight(c.today + _D(days=part.offset["days"]))
            if day is None:
                day = _Atom(part.start, part.start, "day", lo=when, hi=when + DAY)
        if day is not None and day.part and part is None:
            part = _Atom(day.start, day.start, "part", part=day.part)
        on_date = (
            day.lo.date()
            if day is not None and day.lo is not None
            else (c.today if c.today else None)
        )
        clock2 = next((x for x in group if x.kind == "clock" and x is not clock), None)
        if clock2 is not None and day is None and lead.kind != "set":  # "from 6 to 10 this morning"
            day = _Atom(clock.start, clock.start, "day")
            if c.today:
                day.lo = _midnight(c.today)
                day.hi = day.lo + DAY
        if lead.kind == "set" and len(group) > 1:
            result = _timed_set(lead, clock, clock2, part)
        elif clock is not None and clock2 is not None and day is not None:
            result = _day_hours(day, clock, clock2, part.part if part else None)
        elif clock is not None:
            _resolve_part(clock, part.part if part else None)
            _place_time(clock, on_date, c)
            result = clock
            if day is not None:
                result.offset, result.rel = day.offset, day.rel
                if day.alts and clock.lo is not None:
                    result.alts = [
                        (
                            lo + _D(hours=clock.hour, minutes=clock.minute),
                            lo + _D(hours=clock.hour, minutes=clock.minute) + MIN,
                        )
                        for lo, _ in day.alts
                    ]
        elif part is not None and (day is not None or c.today):
            _place_time(part, on_date, c)
            result = part
            if day is not None:
                result.offset, result.rel = day.offset, day.rel
        elif part is not None:
            _place_time(part, None, c)
            result = part
        else:
            result = group[0]
        gaps = [text[x.end : y.start] for x, y in zip(group, group[1:], strict=False)]
        own = [x for x in group if not getattr(x, "shared", False)]
        result.start, result.end = own[0].start, own[-1].end
        result.cue = " ".join(x.cue for x in group if x.cue) or result.cue
        result.mod = next((x.mod for x in group if x.mod), None)
        for gap in gaps if clock2 is None else ():  # "from 8am to 5pm" is the range, not a limit
            inner = re.search(
                r"(?i)\b(by|before|b4|after|around|about|until|till|til|from|latest(?:\s+by)?|"
                r"no\s+later\s+than|not\s+later\s+than|on\s+or\s+before)\s*,?\s*$",
                gap,
            )
            if inner and result.mod is None:
                result.mod = _MOD.get(re.sub(r"\s+", " ", inner[1].casefold()))
        result.lang = next((x.lang for x in group if x.lang != "en"), "en")
        result.conf = min(x.conf for x in group)
        result.kind_out = (
            "datetime"
            if clock is not None and (day is not None or part is not None and part.offset)
            else "time"
            if clock is not None or part is not None
            else "duration"
            if lead.kind == "duration"
            else "set"
            if lead.kind == "set"
            else "date"
        )
        if any(getattr(x, "is_range", False) for x in group):
            result.kind_out = "range"
        if lead.kind == "set":
            result.kind_out = "set"
        if result.lo is not None and result.kind_out == "date":
            last_day = result.lo
        elif result.lo is not None:
            last_day = _midnight(result.lo.date())
        out.append(result)
    # 2. ranges: X to Y of one kind
    joined: list[_Atom] = []
    for a in out:
        if joined:
            p = joined[-1]
            gap = text[p.end : a.start]
            if (
                _JOIN_RANGE.match(gap)
                and p.kind_out == a.kind_out
                and p.kind_out in ("date", "time", "datetime")
                and not _MOVED.search(text[max(0, p.start - 30) : p.start])
                and not (
                    gap.strip().casefold() == "and"
                    and not re.search(r"(?i)\bbetween\s*$", text[: p.start])
                )
            ):
                if (
                    p.kind == "clock"
                    and a.kind == "clock"
                    and p.open_ampm
                    and not a.open_ampm
                    and a.hour is not None
                ):
                    # "between 2 and 4pm": the first takes the second's half of the day
                    if (
                        a.hour >= 12
                        and p.hour is not None
                        and p.hour < 12
                        and p.hour + 12 <= a.hour
                    ):
                        p.hour += 12
                        p.open_ampm = False
                        if p.lo is not None:
                            p.lo += _D(hours=12)
                            p.hi = p.lo + MIN
                            p.value = p.lo.strftime("%Y-%m-%dT%H:%M")
                            p.alts = []
                elif (
                    p.kind == "clock"
                    and a.kind == "clock"
                    and p.open_ampm
                    and a.open_ampm
                    and p.hour
                    and a.hour
                    and a.hour < p.hour
                ):
                    # "8-5": a working day, 08:00 to 17:00
                    a.hour += 12
                    a.open_ampm = p.open_ampm = False
                    if a.lo is not None:
                        a.lo += _D(hours=12)
                        a.hi = a.lo + MIN
                        a.value = a.lo.strftime("%Y-%m-%dT%H:%M")
                    p.alts, a.alts = [], []
                if (
                    p.kind == "day"
                    and a.kind == "day"
                    and p.lo is not None
                    and a.lo is not None
                    and a.lo < p.lo
                    and re.match(r"(?:\w+\s)?(?:" + "|".join(_WD_FORMS) + r")", a.cue or "")
                ):
                    a.lo, a.hi = (
                        a.lo + _D(days=7),
                        a.hi + _D(days=7),
                    )  # "Friday to Monday" runs forward
                    a.value = _day_value(a.lo)
                # a span of clock times ends at the second time; of days, after the last day
                rng = _Atom(
                    p.start,
                    a.end,
                    p.kind,
                    lo=p.lo,
                    hi=a.lo if a.kind == "clock" else a.hi,
                    cue="range",
                )
                rng.kind_out = "range"
                rng.value = f"{p.value}/{a.value}" if p.value and a.value else None
                rng.alts = []
                rng.conf = min(p.conf, a.conf)
                rng.lang = p.lang if p.lang != "en" else a.lang
                lead_gap = text[max(0, p.start - 9) : p.start].casefold()
                rng.start = (
                    p.start - (len(lead_gap) - lead_gap.rfind("between"))
                    if "between" in lead_gap
                    else p.start
                )
                rng.start = (
                    p.start - (len(lead_gap) - lead_gap.rfind("from"))
                    if "from" in lead_gap
                    else rng.start
                )
                joined[-1] = rng
                continue
        joined.append(a)
    # 3. a cue before it: by, before, after, from, around
    final: list[TimeMention] = []
    for a in joined:
        if (a.kind == "clock" and a.kind_out != "range" and len(a.alts) == 2 and a.lo is not None
                and abs(a.alts[1][0] - a.alts[0][0]) == _D(hours=12)):
            _order_ampm(a, c)
        m = _CUE_BEFORE.search(text[max(0, a.start - 28) : a.start]) or _CUE_LEAD.match(
            text[a.start : a.end]
        )
        mod = a.mod
        if m and a.kind_out == "duration":
            cue = re.sub(r"\s+", " ", m["c"].casefold()).rstrip(".")
            mod = mod or {"up to": "ON_OR_BEFORE", "about": "APPROX", "around": "APPROX",
                          "approximately": "APPROX", "approx": "APPROX", "circa": "APPROX"}.get(cue)
        elif m and a.kind_out != "range" and a.kind_out not in ("duration", "set"):
            cue = re.sub(r"\s+", " ", m["c"].casefold()).rstrip(".")
            mod = mod or _MOD.get(cue)
            if a.cue == cue:
                a.conf = max(a.conf, 0.7)
        if mod is None and a.kind_out in ("date", "time", "datetime") and _LATEST_AFTER.match(
                text, a.end):
            mod = "ON_OR_BEFORE"  # "Thursday latest", "5pm at the latest"
        if a.kind == "clock" and a.cue in ("between", "from") and a.kind_out != "range":
            mod = None
        grain = (
            "minute"
            if a.kind_out in ("time", "datetime")
            or (a.kind_out == "range" and a.kind in ("clock", "part"))
            else "day"
        )
        if a.grain == "minute" and a.kind_out == "date":
            grain = "minute"
        alts = tuple((_iso(lo, grain), _iso(hi, grain)) for lo, hi in a.alts)
        stop = _drop_stop(text, a.start, a.end)
        final.append(
            TimeMention(
                text=text[a.start : stop],
                span=(a.start, stop),
                type=a.kind_out,
                value=a.value,
                start=_iso(a.lo, grain) if a.lo else None,
                end=_iso(a.hi, grain) if a.hi else None,
                mod=mod,
                ambiguous=len(alts) > 1,
                alternatives=alts if len(alts) > 1 else (),
                offset=a.offset,
                relative_to=a.rel,
                cue=a.cue,
                confidence=round(a.conf, 2),
                language=a.lang,
            )
        )
    return final


class TimeMentions(list):
    """The mentions :func:`extract_times` found: a list of :class:`TimeMention`.

    Attributes
    ----------
    proposal : LLMTimeExtraction or None
        What a model proposed and how verification treated it, when
        ``extract_times`` was given ``propose``; otherwise ``None``.

    Examples
    --------
    >>> from arche.time import extract_times
    >>> found = extract_times("tomorrow", anchor="2026-11-25")
    >>> isinstance(found, list), found.proposal
    (True, None)
    """

    proposal: Any = None


def extract_times(
    text: str,
    *,
    anchor: _dt.datetime | _dt.date | str | None = None,
    jurisdiction: str | None = None,
    language: str | None = None,
    weekend: tuple[int, ...] = (5, 6),
    holidays: Iterable[_dt.date | str] = (),
    propose: Any = None,
    read: Any = None,
) -> TimeMentions:
    """Find every time expression in a text and work out what it means.

    Parameters
    ----------
    text : str
        The text to read. Text longer than 20,000 characters is read in parts
        of at most that size, cut at a sentence end, so the time a call takes
        stays linear in the length.
    anchor : datetime, date or str, optional
        When the text was written (an ISO string is accepted). Relative
        expressions ("tomorrow", "in two weeks", "next Friday") are resolved
        against it. Without it they come back as an ``offset`` with no date:
        arche never assumes the text was written today.
    jurisdiction : str, optional
        Sets numeric date order: ``"US"`` reads 3/12 as March 12, every other
        value (and ``None``) as December 3. When both readings are real days,
        both are returned.
    language : str, optional
        ``"yo"`` or ``"ha"`` admits Yoruba or Hausa day words written without
        tone marks (``ola``, ``gobe``), which are otherwise read only when the
        text has enough Hausa function words to tell.
    weekend : tuple of int, default (5, 6)
        Weekday numbers (Monday is 0) skipped when counting business or
        working days.
    holidays : iterable of date or str, default ()
        Dates also skipped when counting business days. arche ships no holiday
        calendar: pass the one that applies, or the count skips weekends only.
    propose : callable or LLMConfig, optional
        Adds a language model for what the rules miss: any callable taking the
        chat messages and returning the model's text, or an
        :class:`arche.llm.LLMConfig`. The rules run first and the model is
        shown what they found. It never writes a date: it points at the span,
        the numbers in it and the words that set the part of day or a
        deadline, and the rules check each against the text and compute the
        date from ``anchor``. The rules' own mentions stand; a verified
        proposal is added where they found nothing, or completes one mention
        with a clock time it lacked, on the same day. See
        :mod:`arche.llm.temporal`.
    read : callable or LLMConfig, optional
        Experimental. Takes the same kinds of value and asks the model to read
        the whole text and say what each expression means, as steps from a
        closed list ("the coming Friday", "two days after item 1"); code
        computes every relative date from ``anchor``. It reads a clock time whose day
        stands earlier in the text, "before then", and languages the rules know
        little of. Words not in the text are dropped, and a clock time the rules
        can read is theirs. What an expression means is the model's judgment,
        not a check. The text goes to the model on every call. Not with
        ``propose``. Set ``jurisdiction`` to the writer's country when known.
        See :mod:`arche.llm.temporal_reader`.

    Returns
    -------
    TimeMentions
        A list of :class:`TimeMention`, in text order. Its ``proposal``
        attribute is ``None`` without a model, and otherwise an
        :class:`arche.llm.temporal.LLMTimeExtraction` holding the model, the
        prompt digest, and every dropped, downgraded or superseded proposal.

    Raises
    ------
    ValueError
        When the model's answer is not a JSON array, or ``read`` is given with
        ``propose``.

    See Also
    --------
    arche.extract_places : places in free text and the role each plays.

    Notes
    -----
    Three rules hold throughout. No anchor, no date. Ambiguity is said, not
    hidden: "by 6" (morning or evening), "3/12" and "next Friday" come back
    with ``ambiguous=True`` and every reading in ``alternatives``, the more
    common first. The words decide: each mention carries the ``cue`` that set
    it.

    A period counted from an event the text gives no date for ("30 days after
    invoice") keeps its offset and ``relative_to="event:invoice"``, and no
    date. A date counted from another date ("two days later") is resolved
    within its part of a long text.

    Swahili time counts from sunrise, so ``saa mbili asubuhi`` is 08:00.
    Nigerian ``next tomorrow`` is the day after tomorrow.

    ``arche.time`` is experimental. Scored once on 299 held-out texts in
    English, Nigerian Pidgin, Swahili, Yoruba and Hausa, it found 84% of the
    expressions and resolved 78% of those exactly, short of its pass marks
    (90% each). It does not read most Yoruba and Hausa, and a clock time whose
    day was given in an earlier sentence is placed on the anchor's day.

    Examples
    --------
    >>> from datetime import datetime
    >>> from arche.time import extract_times
    >>> anchor = datetime(2026, 11, 25, 9, 0)  # a Wednesday
    >>> for m in extract_times("Pay by Friday 5pm, please.", anchor=anchor):
    ...     print(m.text, m.type, m.value, m.mod)
    by Friday 5pm datetime 2026-11-27T17:00 ON_OR_BEFORE

    Without an anchor, a relative expression keeps its offset and no date:

    >>> [(m.text, m.value, m.offset) for m in extract_times("See you tomorrow.")]
    [('tomorrow', None, {'days': 1})]

    An hour with nothing to say morning or evening keeps both readings:

    >>> m = extract_times("Call me at 8.", anchor=anchor)[0]
    >>> m.ambiguous, [start for start, _ in m.alternatives]
    (True, ['2026-11-25T20:00', '2026-11-25T08:00'])

    Swahili clock time:

    >>> extract_times("Tutaonana saa mbili asubuhi kesho.", anchor=anchor)[0].value
    '2026-11-26T08:00'
    """
    if read is not None and propose is not None:
        raise ValueError("give read= or propose=, not both")
    if isinstance(anchor, str):
        anchor = _dt.datetime.fromisoformat(anchor)
    elif isinstance(anchor, _dt.date) and not isinstance(anchor, _dt.datetime):
        anchor = _midnight(anchor)
    days_off = frozenset(_dt.date.fromisoformat(h) if isinstance(h, str) else h for h in holidays)
    out: list[TimeMention] = []
    for at, part in _parts(text, _PART_CHARS):
        c = _Ctx(part, anchor, (jurisdiction or "").upper() == "US", language)
        c.weekend = tuple(weekend)
        c.holidays = days_off
        for m in _finish(c.text, _mentions(c.text, c), c):
            out.append(m if not at
                       else dataclasses.replace(m, span=(m.span[0] + at, m.span[1] + at)))
    found = TimeMentions(out)
    if read is not None and text.strip():
        from arche.llm.temporal_reader import _read_times

        found.proposal = _read_times(
            text, out, anchor, jurisdiction=jurisdiction,
            config=None if callable(read) else read,
            complete_fn=read if callable(read) else None)
        found[:] = found.proposal.mentions
    if propose is not None:
        from arche.llm.temporal import _propose_times

        found.proposal, merged = _propose_times(
            text, out, anchor,
            config=None if callable(propose) else propose,
            complete_fn=propose if callable(propose) else None)
        found[:] = merged
    return found


_PART_CHARS = 20000


def _parts(text: str, size: int) -> list[tuple[int, str]]:
    """``text`` in pieces of at most ``size`` characters, cut after a nearby sentence end."""
    out, at = [], 0
    while len(text) - at > size:
        window = text[at : at + size]
        cut = max(window.rfind(". "), window.rfind("\n"), window.rfind("? "), window.rfind("! "))
        cut = cut + 1 if cut > size // 2 else size
        out.append((at, text[at : at + cut]))
        at += cut
    out.append((at, text[at:]))
    return out
