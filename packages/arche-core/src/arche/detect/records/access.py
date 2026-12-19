# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Number plates, logins and passwords.

* **Plate** (``PII-8-VEHICLE_ID``): the national shapes of Nigeria, Kenya and
  Great Britain stand on their own in a text under that jurisdiction; Ghana's
  and South Africa's need a vehicle word nearby, and any other plate needs
  "plate" or "registration" in front of it. A vehicle the text calls a
  company's or the public's (a fleet van, a bus, a truck) is nobody's personal
  data and is left alone, unless the text also says whose it is.
* **Password** (``PII-8-PASSWORD``): the word after "password is", "passcode:"
  and the like, also when the text says "the old one was".
* **Login** (``PII-8-LOGIN``): the word after "username", "login is", "user id".
"""

from __future__ import annotations

import re

from arche.detect._base import csv_column
from arche.workflow._primitive import Detection

_NG = r"[A-Z]{3}[ -]?\d{2,3}[ -]?[A-Z]{2}"
_KE = r"K[A-Z]{2}\s?\d{3}[A-Z]|KM[A-Z]{2}\s?\d{3}[A-Z]"
_GB = r"[A-Z]{2}\d{2}\s?[A-Z]{3}"
_GH = r"[A-Z]{2}[ -]\d{1,4}[ -]\d{2}"
_ZA = (
    r"[A-Z]{2}\s?\d{2}\s?[A-Z]{2}\s?GP|[A-Z]{3}\s?\d{3}\s?(?:GP|NC|MP|L|FS|NW|EC|WP)"
    r"|C[A-Z]{1,2}\s\d{3}[ -]?\d{3}|N[A-Z]{1,3}\s\d{3}[ -]?\d{0,3}|[A-Z]{2}\s\d{2}\s[A-Z]{2}\sZN"
)
_ALONE = {"NG": _NG, "KE": _KE, "GB": _GB}
_US = r"\d[A-Z]{3}\d{3}|[A-Z]{3}[ -]?\d{3,4}"
_NEAR = {"GH": _GH, "ZA": _ZA, "US": _US}

_PLATE_CUE = re.compile(
    r"(?i)\b(?:(?:number|licen[cs]e|car|vehicle)\s+)?(?:plates?|tags?|reg(?:istration|\.)?)"
    r"(?:\s+(?:no|number|num|is"
    r"|was))*\.?\s*[:#]?\s*\(?((?=[A-Z0-9 -]*\d)[A-Z0-9]{1,4}(?:[ -]?[A-Z0-9]{1,4}){0,3})\b"
)
_VEHICLE = re.compile(
    r"(?i)\b(?:car|vehicle|plate|reg|registration|bakkie|taxi|saloon|sedan|suv|hatchback|pick-?up|motor(?:bike|cycle)"
    r"|okada|boda|keke|gari|imoto|moto|driv(?:e|es|er|ing|en)|park(?:ed|ing)|toyota|honda|nissan|hyundai|kia|ford|vw|volkswagen|polo"
    r"|golf|corolla|camry|hilux|vitz|mazda|bmw|mercedes|benz|audi|suzuki|mitsubishi|isuzu|peugeot|renault|opel"
    r"|chevrolet|chevy|civic|accord|jeep|dodge|explorer|altima|highlander|fiesta|subaru|lexus|tesla)\b"
)
_ORG_VEHICLE = re.compile(
    r"(?i)\b(?:company|fleet|(?:our|ons|yetu)\s+(?:car|van|bakkie|truck|vehicle|rider|driver)|motors|pool|municipal|council|government|official|delivery|depot|haulage|logistics|truck|lorry"
    r"|trailer|tanker|bus|mathree|matatu|danfo|trotro|coach|van|ambulance|shuttle|forklift|gari\s+ya\s+kampuni|ya\s+kampuni|next_service)\b"
)
_OWN_VEHICLE = re.compile(
    r"(?i)\b(?:private|owner|own\s+\w+|his|her|my|their|tenant|visitor|stolen|parked|neighbour|neighbor|personal)\b"
)

_PASSWORD = re.compile(
    r"(?i)\b(?:pass\s?(?:word|code|phrase)|pwd|wi-?fi(?:\s+(?:key|password|code))?)\b"
    r"(?:(?!\n)[^:=]){0,28}?(?:\b(?:is|was|to|now|na|ni)\b|[:=])\s*[\"'“]?(\S{4,64})"
)
#: "Temporary password G6gFXY5KtF": no "is", so the value itself must look made up.
_BARE = re.compile(
    r"(?i)\bpass\s?(?:word|code)\s+(?=[^\s]*\d)(?=[^\s]*[A-Za-z])([A-Za-z0-9!@#$%^&*_+=~-]{6,64})"
)
_OLD_ONE = re.compile(
    r"(?i)\bpass\s?(?:word|code)\b[^\n]{0,60}?\b(?:old|new|current|previous|temporary)\s+(?:one|password)?\s*"
    r"(?:is|was|:)\s*[\"'“]?(\S{4,64})"
)
_LOGIN = re.compile(
    r"(?i)\b(?:user\s?-?name|user(?=\s+(?:is|na|ni)\b)|user\s?-?id|log\s?-?in(?:\s+(?:id|name))?|logged\s+in\s+as|signed\s+in\s+as)\b"
    r"\s*(?:is|was|na|ni|[:=])?\s*[\"'“]?([A-Za-z0-9][A-Za-z0-9._-]{2,39})"
)
_TOKEN = re.compile(
    r"(?<![\w-])(?:(?:sess|session|tok|token|sk|pk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{8,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]{10,})"
)
_SESSION = re.compile(
    r"(?i)\bsession(?:\s+(?:id|token"
    r"|key))?\s*[:=]?\s+((?=[a-z-]*\d)[a-z0-9]{3,}(?:-[a-z0-9]{3,}){1,6}"
    r"|(?=[a-z]*\d)[a-z0-9]{12,})\b"
)
_ENTRY = re.compile(
    r"(?i)\b(?:gate|door|alarm|entry|access|lock\s?box|key\s?safe"
    r"|buzzer)\s+(?:code|pin)\s*(?:is|na|ni|[:=])?\s*([*#]?\d[\d*#]{2,9})"
)
_LINK = re.compile(
    r"(?i)(?<![\w/.])(?:https?://)?(?:t\.me|wa\.me|m\.me|instagram\.com|facebook\.com|tiktok\.com)/@?[A-Za-z0-9_.]{4,}"
)
_PASSPORT = re.compile(
    r"(?i)\bpass?port(?:\s+(?:no|number|num"
    r"|is))*\.?\s*[:#]?\s*((?-i:[A-Z]{0,2})\d(?:[ ]?\d){6,8})\b"
)
#: "mwende_k on telegram": a handle with no @ has a digit, dot or underscore in it.
_HANDLE_ON = re.compile(
    r"(?i)(?<![\w@.])((?=[a-z0-9.]*[_\d])[a-z][a-z0-9._]{3,29})\s+(?:on|kwa|for)\s+"
    r"(?:telegram|whatsapp|ig|insta(?:gram)?|twitter|tiktok|snap(?:chat)?|facebook|signal)\b"
)
_VOTER = re.compile(
    r"(?i)\b(?:voter'?s?\s+(?:card|id)|pvc|vin)\b[^\n\d]{0,25}"
    r"((?-i:[0-9A-Z]{2,4})(?:[ ](?-i:[0-9A-Z]{2,4})){4,7})\b"
)
_SOCIAL = re.compile(
    r"(?i)\b(?:venmo|cash\s?app|insta(?:gram)?|ig|twitter|tik\s?tok|telegram|snap(?:chat)?|facebook|threads|handle)\b"
    r"[^\n@]{0,20}(@[A-Za-z0-9_][A-Za-z0-9_.-]{2,29})"
)
#: A business-name number (Nigeria, Ghana, Kenya): the holder is a person in trade, not a company.
_BN = re.compile(
    r"\b(?:BN|[Bb]usiness\s+[Nn]ame(?:\s+(?:[Rr]eg\w*|[Nn]o|[Nn]umber))*)[\s.:#/-]*(\d{5,9}|(?=[A-Z]*\d)[A-Z0-9]{6,10})\b"
)


def _det(kind: str, category: str, text: str, s: int, e: int, conf: float) -> Detection:
    return Detection(
        id=f"det:{kind}:{s}:{e}",
        category=category,
        text=text[s:e],
        start=s,
        end=e,
        confidence=conf,
        detector=f"rule:{kind}",
        identity_class="inferred",
        metadata={"kind": kind},
    )


def _near(text: str, s: int, e: int, before: int = 60, after: int = 30) -> str:
    """The same line around a span, the span itself left out."""
    a = max(text.rfind("\n", 0, s) + 1, s - before)
    stop = text.find("\n", e)
    return text[a:s] + " | " + text[e : min(stop if stop >= 0 else len(text), e + after)]


def _organisations(around: str) -> bool:
    """Whether the vehicle word nearest the plate is an organisation's.

    ``around`` is ``before | after``.
    """
    before, after = around.split(" | ", 1)
    after = re.split(r"[.;]\s", after)[0]

    def gap(pattern: re.Pattern[str]) -> int:
        left = [len(before) - m.end() for m in pattern.finditer(before)]
        right = [m.start() + 8 for m in pattern.finditer(after)]
        return min([*left, *right], default=999)

    return gap(_ORG_VEHICLE) < gap(_OWN_VEHICLE)


def detect_plates(text: str, jurisdiction: str | None = None) -> list[Detection]:
    """Number plates of vehicles that are, or may be, a person's."""
    j = (jurisdiction or "").upper()
    spans: list[tuple[int, int, float]] = []
    for pattern, alone in ((_ALONE.get(j), True), (_NEAR.get(j), False)):
        for m in re.finditer(rf"(?<![\w-])(?:{pattern})(?![\w-])", text) if pattern else ():
            if alone or _VEHICLE.search(_near(text, *m.span())):
                spans.append((*m.span(), 0.85))
    for m in _PLATE_CUE.finditer(text):
        label = text[m.start() : m.start(1)].lower()
        # "reg" also introduces a company's number: only "plate" or a vehicle word settles it
        if "plate" in label or "tag" in label or _VEHICLE.search(_near(text, m.start(), m.end())):
            spans.append((*m.span(1), 0.85))
    column = _plate_column(text)
    spans = [x for x in spans if not any(a <= x[0] and x[1] <= b for a, b, _ in column)]
    spans += [(s, e, 0.85) for s, e, own in column if own]
    headed = {(s, e) for s, e, _ in column}
    out: list[Detection] = []
    for s, e, conf in sorted(spans):
        around = _near(text, s, e)
        if (s, e) not in headed and _organisations(around):
            continue
        if not any(d.start < e and s < d.end for d in out):
            out.append(_det("plate", "PII-8-VEHICLE_ID", text, s, e, conf))
    return out


def _plate_column(text: str) -> list[tuple[int, int, bool]]:
    """``(start, end, may be a person's)`` for values under a plate heading in pasted CSV.

    The other headings say what the table is: one with ``depot`` or ``fleet`` lists an
        organisation's vehicles.
    """
    out = []
    for head, s, e in csv_column(text, re.compile(r"(?i)plate|^reg(?:istration)?(?:[ _]?no)?$")):
        table = [x for x in text[:s].split("\n") if head in x][:1]
        words = re.sub(r"[_,]", " ", table[0] if table else head)
        out.append(
            (
                s,
                e,
                bool(_OWN_VEHICLE.search(words))
                or not re.search(
                    r"(?i)\b(?:depot|fleet|route|service|km|mileage|odometer|company|driver\s+id|asset)\b",
                    words,
                ),
            )
        )
    return out


def detect_credentials(text: str) -> list[Detection]:
    """Passwords and logins that the text labels as such."""
    out: list[Detection] = []
    for pattern, kind, category in (
        (_OLD_ONE, "password", "PII-8-PASSWORD"),
        (_BARE, "password", "PII-8-PASSWORD"),
        (_PASSWORD, "password", "PII-8-PASSWORD"),
        (_LOGIN, "login", "PII-8-LOGIN"),
    ):
        for m in pattern.finditer(text):
            value = m.group(1).rstrip(".,;:)\"'”")
            # "password is wrong", "login is not working": a value has a digit or a symbol in it
            if (
                len(value) < 3
                or not re.search(r"[\d_!#$%&*@^~+=]|[a-z]\.[a-z]", value)
                or "://" in value
            ):
                continue
            s = m.start(1)
            if category == "PII-8-LOGIN" and text[s + len(value) : s + len(value) + 1] == "@":
                continue  # an email address, which has its own category
            if not any(d.start < s + len(value) and s < d.end for d in out):
                out.append(_det(kind, category, text, s, s + len(value), 0.85))
    for pattern, kind, category in (
        (_TOKEN, "session_token", "PII-8-SESSION_TOKEN"),
        (_SESSION, "session_token", "PII-8-SESSION_TOKEN"),
        (_SOCIAL, "social_handle", "PII-3-SOCIAL_HANDLE"),
        (_HANDLE_ON, "messaging_handle", "PII-3-MESSAGING_HANDLE"),
        (_VOTER, "voter_card", "PII-2-PVC"),
        (_LINK, "messaging_handle", "PII-3-MESSAGING_HANDLE"),
        (_ENTRY, "entry_code", "PII-8-PASSWORD"),
        (_PASSPORT, "passport_labelled", "PII-2-PASSPORT"),
        (_BN, "business_name", "PII-2-BUSINESS_NAME"),
    ):
        for m in pattern.finditer(text):
            s, e = m.span(1) if pattern.groups and kind != "business_name" else m.span()
            if not any(d.start < e and s < d.end for d in out):
                out.append(_det(kind, category, text, s, e, 0.85))
    for _, s, e in csv_column(
        text,
        re.compile(
            r"(?i)^(?:user[ _]?name|login|user|user[ _]?id"
            r"|handle)$"
        ),
    ):
        if re.match(r"(?i)(?:svc|service|system|root|cron|admin)\b", text[s:e]):
            continue  # an account no person holds
        if (
            re.search(r"[A-Za-z]{3}", text[s:e])
            and "@" not in text[s:e]
            and not any(d.start < e and s < d.end for d in out)
        ):
            out.append(_det("login", "PII-8-LOGIN", text, s, e, 0.8))
    return sorted(out, key=lambda d: d.start)


__all__ = ["detect_credentials", "detect_plates"]
