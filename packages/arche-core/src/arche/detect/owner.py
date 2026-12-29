# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Whose is it? An organisation's details are not a person's.

A detector finds what has a shape: an email, a phone number, a tax number, a
street. The shape does not say whose it is, and the law turns on that.
``accounts@firm.example``, a switchboard, a company's VAT number and the road a
depot stands on are about an organisation; GDPR Recital 14 and its equivalents
leave them out. Masking them costs a reader the one contact they need and
protects no one.

:func:`settle_owners` runs after every detector and before the statute pack. It
changes the *category* of a detection when the words around it say it belongs
to an organisation, and the pack decides what happens next:

* a shared mailbox or a switchboard becomes ``PII-3-ORG_CONTACT``;
* a company's tax, VAT or registration number becomes ``PII-2-RC``;
* a court, a hospital or a road with no house number becomes ``PII-4-LOCATION``.

**When the words do not say, nothing changes**, so the detail stays personal
and is masked. A sole trader is a person: "trading as" on the line keeps the
number personal. A company's *bank account* also stays as it was, because
masking one is a sensible thing to do whatever the law requires.

It also completes addresses. A parser that stops at the suburb leaves the
postcode in clear beside the mask.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from arche.workflow._primitive import Detection

ORG_CONTACT = "PII-3-ORG_CONTACT"
ORG_NUMBER = "PII-2-RC"
PLACE = "PII-4-LOCATION"
#: A business-name or other registration number held by one person in trade. No pack maps it, so
#: each pack's
#: default (mask) applies.
TRADER_NUMBER = "PII-2-BUSINESS_NAME"

#: Local parts that name a function, not a person. Every part of the local part
#: (split at ``.``, ``-`` and ``_``) must be one, so ``grace.accounts@`` and
#: ``info.kemi@`` stay personal.
_ROLES: frozenset[str] = frozenset(
    re.findall(
        r"\w+",
        """
    account accounts admin administration admissions advice appointments ap ar billing
    booking bookings bursar business care careers claims clinic collections
    communications complaints compliance contact contactus corporate credit customer
    customercare customers customerservice data delivery deliveries desk dispatch dpo
    enquiries enquiry events feedback finance fleet foi fraud front frontdesk general
    head hello help helpdesk hq hr info information inquiries inquiry international
    investors invoices it jobs kyc lab legal listing listings logistics mail mailbox
    maintenance management marketing media membership news newsletter noreply no reply
    office onboarding online operations ops order orders pa parents payable payables
    payment payments payroll people post postmaster press privacy procurement purchasing
    quotes reception records recruitment refunds registrar registry reservations returns
    safeguarding sales school secretary secretariat security service services shipping
    shop social staff store studio submissions supplier suppliers supply support
    switchboard team tech technical tenders ticket tickets trade traffic benefits
    pensions transport warehouse stores parts bids estates accommodation library clerk
    cashier editor registration exams bookshop training treasury vendor vendors
    debtors creditors outreach remittances admissions occupational wellbeing hello
    webmaster welcome ofisi huduma msaada mauzo malipo navrae rekeninge kantoor verkope
    """,
    )
)

_LEGAL_FORM = (
    r"(?:Ltd|Limited|PLC|Plc|plc|LLC|LLP|Inc|Incorporated|Corp|Corporation|Pty|NPC|"
    r"CIC|GmbH|S\.?A\.?R\.?L|Co\.)"
)
_COMPANY = re.compile(rf"\b{_LEGAL_FORM}(?![a-z])")
#: A person in business. The line's numbers are theirs.
_SOLE_TRADER = re.compile(
    r"(?i)(?:\bt/a\b|\btrad(?:ing|es)\s+as\b|\bsole\s+(?:trader|prop)|\bd/?b/?a\b"
    r"|\bself[- ]employed\b"
    r"|\bbusiness\s+name\s+reg|\bBN\b)"
)
_OWN_FIRM = re.compile(
    r"(?i:\bt/a|\btrad(?:ing|es)\s+(?:as|name)|\bbusiness\s+name|\bd/?b/?a)\b[ \t]*:?[ \t]*"
    r"([A-Z][\w'’.-]*(?:[ \t]+(?:&|and|of|[A-Z][\w'’-]*))*)"
)

_ORG_LINE = re.compile(
    r"(?i)\b(?:switchboard|reception(?:ist)?|front\s+desk|main\s+(?:desk|line|number|office|switchboard)"
    r"|general\s+(?:line|number|enquir\w+|inquir\w+)|office\s+(?:line|number)|help\s*-?\s*(?:desk|line)"
    r"|hot\s*-?\s*line|toll[- ]free|call\s+cent(?:re|er)|contact\s+cent(?:re|er)"
    r"|customer\s+(?:care|services?|support)|(?:general|head)\s+office|fault\s+line|\w*hhovisi|enquiries|inquiries|dispatch(?:\s+desk)?"
    r"|(?:school|station|registry|branch|clinic|court|head|our|admissions|records|accounts)\s+(?:office|line|desk|number)"
    r"|huduma\s+kwa\s+wateja|skakelbord|ontvangs)\b"
)
#: Weaker: "the clinic on 0803..." may be one nurse's phone. Enough for a landline, not a mobile.
_ORG_PLACE = re.compile(
    r"(?i)\b(?:the\s+(?:station|office|clinic|school|branch)|[a-z]+\s+(?:desk|counter)|triage|registry|ofisi(?:\s+ya\s+\w+)?"
    r"|kantoor)\b"
)
#: Mobile prefixes in national form. A mobile is one person's unless the words are plain.
_MOBILE = {
    "NG": r"0[789][01]",
    "KE": r"0(?:7|1[01])",
    "GH": r"0(?:2[03-8]|5[03-9])",
    "ZA": r"0[678]",
    "GB": r"07",
}
#: Said after the organisation cue, these hand the number back to a person.
_PERSONAL_LINE = re.compile(
    r"(?i)\b(?:direct|mobile|cell|personal|private|my|his|her|their|whatsapp|yake|yangu|wake|wangu|sy|haar|ya\s+kibinafsi|ext(?:ension)?)\b"
)
_ORG_MAIL = re.compile(
    r"(?i)\b(?:registry|office|general|company|school|clinic|court|team|department|dept|shop|store"
    r"|branch|station)\s+(?:e-?mail|mailbox|inbox)(?:\s+address)?\s*(?:is|:)?\s*$"
)
#: Freephone numbers: no individual holds one.
_FREEPHONE = re.compile(
    r"^(?:\+?1[\s.-]?)?\(?(?:800|833|844|855|866|877|888)\)?[\s.-]\d{3}[\s.-]?\d{4}$"
    r"|^0(?:80[08]|86[01])[\s-]?\d"
)

_TAX_CUE = re.compile(r"(?i)\bVAT\b[^0-9\n]{0,25}$")
_REG_CUE = re.compile(
    r"(?i)\b(?:reg(?:istration|istered|d)?\.?(?:\s+(?:no|number|num))?|RC|CRN|CIPC|CAC|company\s+(?:no|number)"
    r"|companies\s+house(?:\s+(?:no|number))?|employer(?:\s+(?:no|number))?|incorporation(?:\s+(?:no|number))?)\b\.?[^0-9\n]{0,12}$"
)
#: Registry formats that only a company has: Kenya's CPR/ and PVT-, Ghana's CS.
_REG_SHAPE = re.compile(r"^(?:CPR/\d{4}/\d+|PVT[-/]\w+|CS\d{6,})$", re.IGNORECASE)

_INSTITUTION = re.compile(
    r"(?i)\b(?:court|hospital|clinic|school|college|university|academy|police|station|church|mosque"
    r"|cathedral|bank|ministry|department|council|embassy|library|museum|airport|stadium|barracks"
    r"|prison|parliament|secretariat|surgery|infirmary|pharmacy|polyclinic|centre|center)\b"
)
_ORG_PREMISES = re.compile(
    r"(?i)\b(?:registered|head|regional|branch|main|trading|business|office|site|works)\s+(?:office|address)\b[^\n]{0,15}$"
)
_AT_HOME = re.compile(
    r"(?i)\b(?:liv(?:e|es|ed|ing)|stay(?:s|ed|ing)?|resid(?:e|es|ent|ence|ing)|home|house|address|addr"
    r"|deliver(?:y|ed)?|apeleke\w*|peleka|umlethe|drop|pick\s*-?\s*up|flat|apartment|gate|compound|tenant|landlord|enter|reach|come\s+to|njoo|peleka\w*|mpeleke\w*"
    r"|anaishi|naishi|anakaa|nakaa|woon|bly|uhlala|ngihlala|dey\s+stay)\b"
)

#: A host inside someone's own network: no one outside it can be reached by it.
_PRIVATE_IP = re.compile(r"^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|127\.)")
_HOST_CUE = re.compile(
    r"(?i)\b(?:server|host|gateway|router|printer|switch|cluster|node|endpoint|subnet)\b[^\n]{0,15}$"
)

#: A parcel or a paper, not a person.
_PARCEL = re.compile(
    r"(?i)\b(?:track(?:ing)?|quoting|van|truck|bus|lorry|plate|way\s?bill|order|invoice|parcel|batch|docket|consignment|receipt)"
    r"(?:\s+(?:no|number|ref|id))?\.?\s*[:#]?\s*$"
)

_PAUSE = re.compile(r"[.;!?]\s+(?=[A-Z(])|\n")


def _clause(text: str, start: int, width: int = 70) -> str:
    """The words before ``start``, back to the last sentence or line break."""
    before = text[max(0, start - width) : start]
    cuts = [m.end() for m in _PAUSE.finditer(before)]
    return before[cuts[-1] :] if cuts else before


def _line(text: str, start: int, end: int) -> str:
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", end)
    return text[a : b if b >= 0 else len(text)]


def is_role_mailbox(address: str) -> bool:
    """``True`` for a mailbox named after a function: ``accounts@``, ``front-desk@``."""
    local = address.split("@", 1)[0].lower()
    parts = [p for p in re.split(r"[._-]+", local) if p]
    return bool(parts) and (
        all(p in _ROLES for p in parts) or parts[-1] in ("team", "desk", "dept", "office", "unit")
    )


def _as(d: Detection, category: str, why: str) -> Detection:
    return replace(
        d,
        category=category,
        metadata={**(d.metadata or {}), "owner": "organisation", "was": d.category, "why": why},
    )


def _names_between(dets: Sequence[Detection], a: int, b: int) -> bool:
    return any(d.category == "PII-1-NAME" and a <= d.start and d.end <= b for d in dets)


#: A form's line about a place: "Pharmacy: Valle Drug on 10th St, 956-555-0120".
_ORG_FIELD = re.compile(
    r"(?i)\s*(?:pharmacy|hospital|clinic|surgery|(?:gp\s+)?practice|school|bank|court|venue|branch|premises"
    r"|where|location|site|depot|warehouse|employer)\s*:"
)


def _is_mobile(d: Detection, jurisdiction: str | None) -> bool:
    """Whether a number is a mobile. One of unknown country is taken as if it were."""
    meta = d.metadata or {}
    digits = re.sub(r"\D", "", d.text)
    country = jurisdiction or meta.get("country")
    if country == "US":
        return False  # no prefix tells them apart
    codes = {"234": "NG", "254": "KE", "233": "GH", "27": "ZA", "44": "GB"}
    for code, c in codes.items():
        if d.text.strip().startswith("+") and digits.startswith(code):
            digits, country = "0" + digits[len(code) :], c
    if country in _MOBILE:
        return bool(re.match(_MOBILE[country], digits))
    return any(re.match(p, digits) for p in _MOBILE.values())


def _phone(
    text: str,
    d: Detection,
    dets: Sequence[Detection],
    mailboxes: list[tuple[int, int]],
    jurisdiction: str | None = None,
) -> str | None:
    if _FREEPHONE.match(d.text.strip()):
        return "freephone number"
    if _ORG_FIELD.match(_line(text, d.start, d.end)):
        return "on an organisation's line of a form"
    clause = _clause(text, d.start)
    cues = list(_ORG_LINE.finditer(clause))
    mobile = _is_mobile(d, jurisdiction)
    if not cues and not mobile:
        cues = list(_ORG_PLACE.finditer(clause))
    if cues:
        at = d.start - len(clause) + cues[-1].end()
        if not _PERSONAL_LINE.search(clause[cues[-1].end() :]) and not _names_between(
            dets, at, d.start
        ):
            return f"follows {cues[-1].group(0).lower()!r}"
        return None
    line = _line(text, d.start, d.end)
    if (
        not mobile
        and line.count(",") >= 3
        and _COMPANY.search(line)
        and not _PERSONAL_LINE.search(line)
        and not any(o.category == "PII-1-NAME" and o.text in line for o in dets)
    ):
        return "a company's row with no person in it"
    # "office@school.example or (307) 555-0150": one contact line, two ways in
    for s, e in mailboxes:
        gap = text[e : d.start] if e <= d.start else text[d.end : s]
        if (
            len(gap) <= 25
            and "\n" not in gap
            and re.fullmatch(
                r"[\s,;/|]*(?:(?:or|and|na|au|of|en)\b)?[\s,]*(?:(?:call|e-?mail|tel|phone|write\s+to|on|via|at)\b[\s:.]*)*",
                gap,
                re.IGNORECASE,
            )
            and not _PERSONAL_LINE.search(clause)
            and not _names_between(dets, d.start - len(clause), d.start)
        ):
            return "beside a shared mailbox"
    return None


_SOMEONE_ELSE = re.compile(
    r"\b(?:to|for|attn|c/o|customer|client|owner|director|employee)\b|[A-Z][a-z]+[ \t]+[A-Z][a-z]+"
)


_PREMISES_AFTER = re.compile(r"[ \t]+(?:warehouse|depot|branch|office|store|plant|yard)\b", re.I)


def _after_person(text: str, d: Detection, dets: Sequence[Detection]) -> bool:
    """Whether the sentence names a person before ``d`` and no company: then it is theirs."""
    clause = _clause(text, d.start, 160)
    return _names_between(dets, d.start - len(clause), d.start) and not _COMPANY.search(clause)


def _after_company(text: str, d: Detection, dets: Sequence[Detection]) -> bool:
    """Whether the last one named before ``d`` on its line is a company, not a person."""
    a = text.rfind("\n", 0, d.start) + 1
    if _SOLE_TRADER.search(_line(text, d.start, d.end)) or _AT_HOME.search(text[a : d.start]):
        return False
    firm = [a + m.end() for m in _COMPANY.finditer(text[a : d.start])]
    if firm and _SOMEONE_ELSE.search(text[firm[-1] : d.start]):
        return False  # "Steel Ltd to Zodwa Nkosi, 88 Foundry Road": no lexicon holds every name
    return bool(firm) and not any(
        n.category == "PII-1-NAME" and firm[-1] <= n.start < d.start for n in dets
    )


def _number(text: str, d: Detection, line: str, dets: Sequence[Detection]) -> str | None:
    if _SOLE_TRADER.search(line):
        return None
    value = re.sub(r"\s", "", d.text).upper()
    if d.category == "PII-2-KRA_PIN" or (
        d.category == "PII-2-TIN" and re.fullmatch(r"[AP]\d{9}[A-Z]", value)
    ):
        if not value.startswith("P") or _after_person(text, d, dets):
            return None
        return "a KRA PIN starting P is not an individual's"
    if re.fullmatch(r"[CGQV]\d{9}[\dX]", value):
        return "a Ghana TIN with this letter is not an individual's"
    if _REG_SHAPE.match(value):
        return "a company registry format"
    if d.category == "PII-2-EIN" and re.search(
        r"(?i)\b(?:our|company|employer|corporate)(?:'s)?\b[^\n]{0,15}$", _clause(text, d.start, 30)
    ):
        return "an employer's own number"
    clause = _clause(text, d.start, 45)
    if _TAX_CUE.search(clause):
        return "a VAT number"
    if _REG_CUE.search(clause) and _COMPANY.search(line):
        return "a registration number beside a company name"
    if d.category != "PII-2-NATIONAL_ID" and _after_company(text, d, dets):
        return "follows a company's name"
    return None


#: The rest of a company's name after a word that is also a surname: "Tana | Textiles EPZ Ltd".
_INTO_COMPANY = re.compile(
    rf"(?:[ \t]+(?:&|and|of"
    rf"|[A-Z][\w'’&.-]*)){{0,4}}[ \t]+\(?{_LEGAL_FORM}(?![a-z])"
)


def _address(text: str, d: Detection, dets: Sequence[Detection]) -> str | None:
    meta = d.metadata or {}
    if _ORG_FIELD.match(_line(text, d.start, d.start)):
        return "on an organisation's line of a form"
    if re.match(r"(?i)corner\s+of\b", d.text) and not _AT_HOME.search(_clause(text, d.start)):
        return "a street corner"
    if _after_company(text, d, dets):
        return "follows a company's name"
    if _ORG_PREMISES.search(_clause(text, d.start)):
        return "an organisation's premises"
    if (
        meta.get("street_number")
        or meta.get("plot")
        or meta.get("po_box")
        or re.search(r"\d(?!\d*(?:st|nd|rd|th)\b)", d.text)
        or meta.get("anchor")
    ):
        return None
    if _INSTITUTION.search(d.text) or re.match(
        r"\s+(?:clinic|hospital|school|court|church|bank)\b", text[d.end :], re.IGNORECASE
    ):
        return "an institution's name"
    if (
        d.detector == "rule:addr_parser"
        and not _AT_HOME.search(_clause(text, d.start))
        and (_PREMISES_AFTER.match(text, d.end) or not _after_person(text, d, dets))
    ):
        return "a road with no house number"
    return None


_UK_POSTCODE = r"[A-Za-z]{1,2}\d[A-Za-z\d]?\s?\d[A-Za-z]{2}"
#: One more part of an address: a comma, then capitalised words, a postcode or a unit.
_MORE = re.compile(
    rf"\s*,\s*(?:[A-Z][\w'’.-]*|\d{{4,5}}(?!\d))(?:[ \t]+(?:{_UK_POSTCODE}\b|[A-Z][\w'’-]*"
    rf"|\d{{4,5}}(?![\d-])|\d{{1,4}}[A-Z]?\b))"
    rf"{{0,4}}|[ \t]+{_UK_POSTCODE}\b|[ \t]+\d{{4,5}}(?![\d/:-]|\.\d)"
    rf"|-\d{{4,5}}(?!\d)(?:[ \t]+[A-Z][a-z]+)?"
    rf"|,?[ \t]+(?:house|hse|flat|room|rm|apt|unit|door|plot|block"
    rf"|no)\.?[ \t]+(?:no\.?[ \t]*)?[A-Z]?\d{{1,4}}[A-Z]?\b",
    re.ASCII,
)
#: The rest of the directions: ", second house from the filling station", ", house wey get green
#: tank".
_DIRECTIONS = re.compile(
    r"\s*,\s*(?:(?:the|a)\s+)?(?:[\w'’-]+\s+){0,3}(?:house|gate|door|floor|compound|nyumba|mlango|lango"
    r"|ghorofa|building|shop)\b[^.;:\n]{0,80}",
    re.IGNORECASE,
)
_NUMBER = re.compile(
    r",?[ \t]+(?:no|number"
    r"|num)\.?[ \t]*\d{1,4}[A-Za-z]?\b(?:/\d+)?",
    re.IGNORECASE,
)
_UNIT_OPEN = re.compile(
    r"(?i)\b(?:apt|unit|flat|suite|ste|house|hse|room|no|number|plot|block|door)\.?$"
)


#: A building or unit written before the street: "9B Protea Heights, " or "Flat 2, ".
_BEFORE = re.compile(
    r"(?:(?:Flat|Unit|Apt|House|Room|Block|Plot|Suite|Km|KM|No\.?)[ \t]*\w{1,5}|\b\d{1,4}[A-Za-z]?)"
    r"(?:,?[ \t]+[A-Z][\w'’.-]*){0,4},[ \t]*$"
)
_BESIDE = re.compile(
    r",?[ \t]+(?:beside|behind|opposite|opp\.?|near|next[ \t]+to|off|by|after|before"
    r"|mkabala[ \t]+na|karibu[ \t]+na"
    r"|nyuma[ \t]+ya|langs|teenoor)[ \t]+(?:the[ \t]+)?[A-Z][\w'’.-]*(?:[ \t]+[A-Z][\w'’.-]*){0,4}"
)


def _run_on(text: str, d: Detection, stops: list[int]) -> int:
    """Where an address that starts as ``d`` ends, not running over any of ``stops``."""
    end = d.end
    for _ in range(6):
        m = (
            (
                re.compile(r"[ \t]*\d{1,4}[A-Z]?\b").match(text, end)
                if _UNIT_OPEN.search(text[d.start : end])
                else None
            )
            or _MORE.match(text, end)
            or _BESIDE.match(text, end)
            or _NUMBER.match(text, end)
            or _DIRECTIONS.match(text, end)
        )
        if not m or any(end <= s < m.end() for s in stops):
            break
        end = m.end()
    return end


def _complete(text: str, d: Detection, others: Sequence[Detection]) -> Detection:
    """Run an address on to its end: suburb, town, postcode. Never over another finding."""
    stops = [
        o.start
        for o in others
        if o.start >= d.end
        and o.category not in (PLACE, "PII-4-ADDRESS", "PII-4-ZIP", "PII-1-NAME")
    ]
    surnames = [
        o.start
        for o in others
        if o.category == "PII-1-NAME"
        and o.start >= d.end
        and (o.detector or "").startswith("model:")
    ]
    end = _run_on(text, d, stops)
    short = _run_on(text, d, stops + surnames)
    if not re.search(rf"(?:\d{{4,5}}|{_UK_POSTCODE})$", text[d.start : end].rstrip(" .,")):
        end = short  # only a postcode at the end shows that a surname on the way was a place
    end = d.start + len(text[d.start : end].rstrip(" .,"))
    lead = _BEFORE.search(_clause(text, d.start))
    start = d.start - len(lead.group(0)) if lead else d.start
    if any(
        o is not d
        and o.start < d.start
        and start < o.end
        and o.category not in (PLACE, "PII-1-NAME", "PII-4-ADDRESS")
        for o in others
    ):
        start = d.start
    return (
        d
        if (start, end) == (d.start, d.end) or end < d.end
        else replace(d, start=start, end=end, text=text[start:end])
    )


_FULL_POSTCODE = re.compile(r"\b(?:GIR ?0AA|[A-Z]{1,2}\d[A-Z\d]? ?\d[ABD-HJLNP-UW-Z]{2})\b")


_LEAD = re.compile(
    r"\b\d{1,4}[A-Za-z]?,?[ \t]+(?=[A-Z])[\w'’.-]+(?:[ \t,]+[A-Z][\w'’.-]*){0,7}[ \t,]+$"
)


def _postcodes(text: str, dets: list[Detection]) -> list[Detection]:
    """A full UK postcode is a handful of doors: personal when it stands in a person's record."""
    out = []
    for m in _FULL_POSTCODE.finditer(text):
        over = [d for d in dets if d.start < m.end() and m.start() < d.end]
        if any(d.category != PLACE for d in over):
            continue
        line = _line(text, *m.span())
        if (
            _COMPANY.search(line)
            or _ORG_PREMISES.search(_clause(text, m.start()))
            or _INSTITUTION.search(_clause(text, m.start()))
            or re.search(
                r"(?i)\b(?:our|depot|warehouse|branch|shop|store|office)\b",
                _clause(text, m.start()),
            )
        ):
            continue
        # "7 Cobbler's Yard, Derby DE1 3FW": the door and the street before it
        lead = _LEAD.search(_clause(text, m.start()))
        start = m.start() - len(lead.group(0)) if lead else m.start()
        for d in [
            d
            for d in dets
            if start <= d.start and d.end <= m.end() and d.category in (PLACE, "PII-1-NAME")
        ]:
            dets.remove(d)
        out.append(
            Detection(
                id=f"det:uk_postcode:{start}:{m.end()}",
                category="PII-4-ADDRESS",
                text=text[start : m.end()],
                start=start,
                end=m.end(),
                confidence=0.8,
                detector="rule:uk_postcode",
                identity_class="inferred",
                metadata={"postal_code": m.group(0)},
            )
        )
    return out


def settle_owners(
    text: str, detections: Sequence[Detection], *, jurisdiction: str | None = None
) -> list[Detection]:
    """Give an organisation's details an organisation's category; finish addresses.

    Deterministic and local: the decision reads only the words around each
    detection. ``metadata`` on a changed one carries ``owner``, ``was`` (the
    category it had) and ``why``.
    """
    dets = list(detections)
    if jurisdiction == "GB":
        dets += _postcodes(text, dets)
    people = {p for d in dets if d.category == "PII-1-NAME" for p in re.split(r"[\s'’-]+", d.text)}
    people = {p for p in people if len(p) >= 4}
    for m in _OWN_FIRM.finditer(text):
        # "trading as Nadia Kowal Mobile Hair": the trader's own name is in it, so
        # all of it names them
        if people & set(re.split(r"[\s'’-]+", m.group(1))):
            dets.append(
                Detection(
                    id=f"det:own_firm:{m.start(1)}:{m.end(1)}",
                    category="PII-1-NAME",
                    text=m.group(1),
                    start=m.start(1),
                    end=m.end(1),
                    confidence=0.7,
                    detector="rule:own_firm",
                    identity_class="inferred",
                    metadata={},
                )
            )
    mailboxes = [
        (d.start, d.end) for d in dets if d.category == "PII-3-EMAIL" and is_role_mailbox(d.text)
    ]
    out: list[Detection] = []
    for d in dets:
        why, to = None, ORG_CONTACT
        if d.category == "PII-3-EMAIL":
            why = (
                "a mailbox named after a function"
                if (d.start, d.end) in mailboxes
                else "called the organisation's mailbox"
                if _ORG_MAIL.search(_clause(text, d.start))
                else None
            )
        elif d.category == "PII-2-RC" and _SOLE_TRADER.search(_line(text, d.start, d.end)):
            d = replace(
                d,
                category=TRADER_NUMBER,
                metadata={**(d.metadata or {}), "owner": "sole trader", "was": d.category},
            )
        elif d.category == "PII-1-NAME" and (
            _COMPANY.search(d.text)
            or (
                _INTO_COMPANY.match(text, d.end)
                and not _SOLE_TRADER.search(_line(text, d.start, d.end))
            )
        ):
            continue  # "Savannah Couriers Ltd" is no one's name
        elif d.category == "PII-2-HEALTH_PLAN_ID" and re.search(
            r"(?i)\bgroup\b[^\n]{0,20}$", _clause(text, d.start)
        ):
            continue  # the employer's policy, the same for every member
        elif d.category == "PII-3-PHONE":
            why = _phone(text, d, dets, mailboxes, jurisdiction)
        elif d.category in (
            "PII-2-KRA_PIN",
            "PII-2-TIN",
            "PII-2-TAX_REFERENCE",
            "PII-2-NATIONAL_ID",
            "PII-2-EIN",
        ):
            why, to = _number(text, d, _line(text, d.start, d.end), dets), ORG_NUMBER
        elif d.category == "PII-5-BANK_ACCOUNT" and _REG_SHAPE.match(d.text.strip()):
            why, to = "a company registry format", ORG_NUMBER
        elif d.category == "PII-8-IP_ADDRESS" and re.search(
            r"(?i)\b(?:firmware|version|release|build|v)\.?\s*$", _clause(text, d.start, 25)
        ):
            continue  # a version number has the same shape
        elif (
            (d.detector or "").startswith("model:")
            and d.category.startswith("PII-2-")
            and _PARCEL.search(_clause(text, d.start, 35))
        ):
            continue  # a parcel's or a paper's number
        elif (
            d.category == "PII-8-IP_ADDRESS"
            and _PRIVATE_IP.match(d.text)
            and (
                _HOST_CUE.search(_clause(text, d.start))
                or re.search(r"(?i)\b(?:svc|cron|daemon|job_\w+)\b", _line(text, d.start, d.end))
            )
        ):
            continue
        elif d.category == "PII-4-ADDRESS":
            d = _complete(text, d, dets)
            why, to = _address(text, d, dets), PLACE
        out.append(_as(d, to, why) if why else d)
    return sorted(out, key=lambda d: (d.start, d.end))


__all__ = ["ORG_CONTACT", "is_role_mailbox", "settle_owners"]
