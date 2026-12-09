# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""South African identifier detectors - SA ID with Luhn check + DOB/gender/citizenship decode.

Per PRD §4.2 FR-DETECT-5. The SA ID Number is a 13-digit identifier with
structural decoding (date of birth, gender, citizenship) and a Luhn check.
Also: the CIPC company number, the SARS tax reference (cue-anchored) and the
passport (cue-anchored).

Public API::

    from arche.detect.za.ids import detect_south_african_ids, ZA_PATTERNS
"""

from __future__ import annotations

import re

from arche.detect._base import NationalID, _luhn_check


def _validate_sa_id(text: str) -> tuple[bool, dict]:
    """Validate a South African ID Number (13 digits).

    Format: YYMMDD SSSS C A Z
    - YYMMDD: date of birth
    - SSSS:   gender (0000-4999 female, 5000-9999 male)
    - C:      citizenship (0 = SA citizen, 1 = permanent resident)
    - A:      historically race; now usually 8 or 9
    - Z:      Luhn check digit
    """
    digits = re.sub(r"\s+", "", text)
    if len(digits) != 13 or not digits.isdigit():
        return False, {}

    yy, mm, dd = int(digits[0:2]), int(digits[2:4]), int(digits[4:6])
    gender_code = int(digits[6:10])
    citizenship = int(digits[10])

    # A real calendar date in either century (30 February is not one), and a
    # citizenship digit SA issues: 0 citizen, 1 permanent resident, 2 refugee.
    # Both were unchecked: `9002305123082` (30 Feb) and `8804125123783`
    # (citizenship 7) passed (20 Nov 2026).
    import datetime as _dt

    def _real(y: int) -> bool:
        try:
            _dt.date(y, mm, dd)
            return True
        except ValueError:
            return False

    if not (_real(1900 + yy) or _real(2000 + yy)) or citizenship not in (0, 1, 2):
        return False, {}

    if not _luhn_check(digits):
        return False, {}

    # SA IDs issued since ~2000 use 00-xx for the century.
    year = 1900 + yy if yy >= 30 else 2000 + yy

    return True, {
        "date_of_birth": f"{year:04d}-{mm:02d}-{dd:02d}",
        "gender": "female" if gender_code < 5000 else "male",
        "citizenship": {0: "citizen", 1: "permanent_resident", 2: "refugee"}[citizenship],
    }


def _validate_za_tax_ref(text: str) -> tuple[bool, dict]:
    """South African Tax Reference Number - SARS-issued.

    Format: 10 digits, first digit typically 0, 1, 2, 3, or 9. Format-only
    validation; SARS does not publish a check-digit algorithm.
    """
    digits = re.sub(r"\s+", "", text)
    if not digits.isdigit() or len(digits) != 10:
        return False, {}
    if digits[0] not in "01239":
        return False, {}
    return True, {}


#: CIPC enterprise type codes, the last two digits of a registration number.
#: From memory, not a published CIPC table: used only as metadata, never to
#: reject a number (Z4, 8 Dec 2026).
_CIPC_TYPES = {
    "06": "public_company",
    "07": "private_company",
    "08": "non_profit_company",
    "21": "personal_liability_company",
    "23": "close_corporation",
    "30": "state_owned_company",
}


def _validate_za_cipc(text: str) -> tuple[bool, dict]:
    """South African company registration number (CIPC enterprise number).

    Format: ``YYYY/NNNNNN/NN``: the year of registration, a six-digit serial
    and a two-digit enterprise type (07 is a private company). A close
    corporation's number may carry a ``CK`` prefix. There is no check digit,
    so the validation is the shape and a plausible year.
    """
    m = re.fullmatch(r"(?:CK\s?)?(\d{4})/(\d{6})/(\d{2})", text.strip(), re.IGNORECASE)
    if not m or not 1900 <= int(m.group(1)) <= 2099:
        return False, {}
    meta = {"registered_year": int(m.group(1)), "enterprise_type_code": m.group(3)}
    if m.group(3) in _CIPC_TYPES:
        meta["entity_type"] = _CIPC_TYPES[m.group(3)]
    return True, meta


def _validate_za_passport(text: str) -> tuple[bool, dict]:
    """South African Passport - 1 letter + 8 digits.

    Issued by DHA. Format-only validation.
    """
    cleaned = text.upper().replace(" ", "")
    if not re.match(r"^[A-Z]\d{8}$", cleaned):
        return False, {}
    return True, {}


ZA_PATTERNS: dict[str, dict] = {
    "ZA_ID": {
        "country": "ZA",
        "id_type": "NATIONAL_ID",
        "description": "South Africa ID Number: 13 digits (YYMMDD SSSS C A Z) with Luhn check",
        # Bare, or written in its printed 6-4-3 groups (`900215 5123 083`
        # leaked, 20 Nov 2026 audit); the validator strips the spaces.
        "pattern": re.compile(
            r"(?<![0-9])(\d{13}|\d{6} \d{4} \d{3})(?![0-9])"
        ),
        "validator": _validate_sa_id,
        "checksum": "luhn",  # SA ID carries a Luhn check digit → checksum_valid
        "base_confidence": 0.90,
    },
    "ZA_TAX_REF": {
        "country": "ZA",
        "id_type": "TAX_REFERENCE",
        "description": "South Africa Tax Reference Number: 10 digits (SARS), cue-anchored",
        # DELIBERATELY cue-anchored, the way KE_HUDUMA is. A SARS tax reference
        # is ten digits starting 0/1/2/3/9 with no published check digit, which
        # is also the shape of an order number, an account number, a UK mobile
        # without its leading zero and the ISBN-10 that first exposed this
        # (`ISBN 1806342456` read as a tax reference at 0.50 and, through the
        # merge's trust in validated ids, displaced the checksummed ISBN). A
        # bare ten-digit run carries no evidence of being a tax number; the
        # word "tax" or "SARS" within forty characters before it does, and it
        # is the same evidence a human reader uses. So the pattern fires only
        # with the cue, and the confidence reflects that the cue is doing the
        # work rather than the digits.
        "pattern": re.compile(
            r"\b(?:sars|income\s+tax|tax(?:\s*(?:ref(?:erence)?|reg(?:istration)?|number|no|#))?)"
            r"(?![a-z])"
            # The gap may not cross an invoice or order word: `TAX INVOICE
            # INV-0012345678` read the invoice number as a tax reference.
            r"(?:(?!\b(?:invoice|inv|order|po)\b)[^0-9\n]){0,40}?"
            r"(?<![0-9])([01239]\d{9})(?![0-9])",
            re.IGNORECASE,
        ),
        "validator": _validate_za_tax_ref,
        "base_confidence": 0.80,  # the cue word is doing the work
    },
    "ZA_CIPC": {
        "country": "ZA",
        "id_type": "RC",
        "description": "South Africa company registration number: YYYY/NNNNNN/NN (CIPC)",
        # The slashes and the 4-6-2 grouping are the evidence: a date never has
        # a six-digit middle, and an order number is rarely written this way.
        # A company number is a juristic person's identifier, and POPIA
        # protects juristic persons, so it is detected; the statute pack says
        # what to do with it (PII-2-RC: retain).
        "pattern": re.compile(
            r"(?<![A-Za-z0-9/])((?:CK\s?)?\d{4}/\d{6}/\d{2})(?![0-9/])",
            re.IGNORECASE,
        ),
        "validator": _validate_za_cipc,
        "base_confidence": 0.85,
    },
    "ZA_PASSPORT": {
        "country": "ZA",
        "id_type": "PASSPORT",
        "description": "South Africa Passport: 1 letter + 8 digits (DHA), cue-anchored",
        # Cue-anchored (20 Nov 2026): one letter and eight digits is also a
        # model number or a SKU (`Model A12345678`, `SKU B87654321` were masked
        # as passports). The word "passport" before it is the evidence.
        "pattern": re.compile(
            r"(?i:\bpassport\b)(?:\s*(?i:no|number|num|#))?\.?\s*[:#-]?\s*"
            r"(?<![A-Za-z0-9])([A-Z]\d{8})(?![A-Za-z0-9])"
        ),
        "validator": _validate_za_passport,
        "base_confidence": 0.75,
    },
}


def detect_south_african_ids(text: str) -> list[NationalID]:
    """Detect South African identifiers: SA ID, company number, tax reference, passport."""
    results: list[NationalID] = []
    seen_spans: set[tuple[int, int]] = set()
    # SA ID (13 digits) is the most specific, so process it first.
    for key in ("ZA_ID", "ZA_CIPC", "ZA_PASSPORT", "ZA_TAX_REF"):
        spec = ZA_PATTERNS[key]
        for m in spec["pattern"].finditer(text):
            span = (m.start(1), m.end(1))
            if any(_overlaps(span, s) for s in seen_spans):
                continue
            matched_text = m.group(1)
            is_valid, meta = spec["validator"](matched_text)
            if not is_valid:
                continue
            confidence = min(spec["base_confidence"] + 0.05, 1.0)
            results.append(NationalID(
                text=matched_text,
                country="ZA",
                id_type=spec["id_type"],
                confidence=round(confidence, 4),
                start=span[0],
                end=span[1],
                metadata=meta,
            ))
            seen_spans.add(span)
    results.sort(key=lambda x: -x.confidence)
    return results


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]
