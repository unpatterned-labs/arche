# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""KRA PIN, NHIF, passport with per-identifier validators.

Public API::

    from arche.detect.ke.ids import detect_kenyan_ids, KE_PATTERNS
"""

from __future__ import annotations

import re

from arche.detect._base import NationalID, _always_valid


def _validate_kra_pin(text: str) -> tuple[bool, dict]:
    """Kenyan KRA PIN - tax identification number.

    Format: 11 characters - single letter prefix (typically A or P) + 9
    digits + single letter suffix. Examples: A000123456P, P051234567Z.
    Format-only validation.
    """
    cleaned = text.upper().replace(" ", "")
    match = re.match(r"^([AP])(\d{9})([A-Z])$", cleaned)
    if not match:
        return False, {}
    return True, {"taxpayer_type": "individual" if match.group(1) == "A" else "company"}


def _validate_nhif(text: str) -> tuple[bool, dict]:
    """Kenyan NHIF (National Hospital Insurance Fund) - 6 to 9 digits; older cards are shorter.

    Format-only validation.
    """
    digits = re.sub(r"\s+", "", text)
    if not digits.isdigit() or not 6 <= len(digits) <= 9:
        return False, {}
    return True, {}

def _validate_huduma(text: str) -> tuple[bool, dict]:
    """Structural check for a Huduma Namba (NIIMS).

    Mirrors :func:`arche.jurisdictions.kenya.validate_huduma_namba`: 8-12
    characters, alphanumeric once separators are stripped. NIIMS publishes no
    check digit, so this is format validation and nothing more — the metadata
    says so rather than implying a checksum ran.
    """
    cleaned = re.sub(r"[\s\-]+", "", text).upper()
    if not 8 <= len(cleaned) <= 12 or not cleaned.isalnum():
        return False, {}
    return True, {
        "issuer": "NIIMS",
        "format": "alphanumeric 8-12",
        "note": "Huduma Namba format is evolving; structural validation only",
    }


KE_PATTERNS: dict[str, dict] = {
    "KE_ID": {
        "country": "KE",
        "id_type": "NATIONAL_ID",
        "description": "Kenya National ID: 7 or 8 digits, cue-anchored",
        # Cue-anchored like KE_HUDUMA. Seven or eight bare digits are an
        # order number, an invoice, a receipt as often as an id -- the
        # detection benchmark read 25 of them as Kenyan ids in 240 texts --
        # and the only evidence a reader has is the word "ID" beside them.
        "pattern": re.compile(
            r"\b(?:national\s+id(?:entity)?|kenyan\s+id|id(?:entity)?"
            r"(?:\s*(?:card|no\.?|number|#))?)(?![a-z])"
            r"[^0-9\n]{0,20}?"
            r"(?<![0-9])(\d{7,8})(?![0-9])",
            re.IGNORECASE,
        ),
        "validator": _always_valid,
        "base_confidence": 0.85,  # the cue word is doing the work
    },
    "KE_HUDUMA": {
        "country": "KE",
        "id_type": "HUDUMA",
        "description": "Kenya Huduma Namba (NIIMS): cue-anchored",
        # DELIBERATELY cue-anchored. A Huduma Namba is an 8-12 character
        # string with no check digit and no distinguishing shape, so a bare
        # number cannot be told apart from an NHIF number or a National ID —
        # they occupy overlapping length ranges of pure digits. Matching bare
        # digits as HUDUMA would not fix the old bug, it would invert it and
        # start mislabelling NHIF numbers instead.
        #
        # So this only fires when the document says "Huduma". That is the same
        # evidence a human uses, it is the only evidence actually present, and
        # it is why the confidence can be high where the bare-digit patterns
        # sit at 0.40-0.45.
        "pattern": re.compile(
            r"\bhuduma\s*(?:namba|number|no\.?|#)?\s*[:\-]?\s*"
            r"(?<![A-Za-z0-9])([0-9](?: ?[0-9]){7,11})(?![A-Za-z0-9])",
            re.IGNORECASE,
        ),
        "validator": _validate_huduma,
        "base_confidence": 0.88,  # the cue word is doing the work
    },
    "KE_KRA_PIN": {
        "country": "KE",
        "id_type": "KRA_PIN",
        "description": "Kenya KRA PIN: A/P + 9 digits + letter (KRA tax ID)",
        "pattern": re.compile(
            r"(?<![A-Za-z0-9])([AP]\d{9}[A-Z])(?![A-Za-z0-9])",
            re.IGNORECASE,
        ),
        "validator": _validate_kra_pin,
        "base_confidence": 0.92,  # very specific format
    },
    "KE_NHIF": {
        "country": "KE",
        "id_type": "NHIF",
        "description": "Kenya NHIF number: 6 to 9 digits, cue-anchored",
        "pattern": re.compile(
            r"\bnhif(?:\s*(?:card|no\.?|number|#|member(?:ship)?))?(?![a-z])"
            r"[^0-9\n]{0,20}?"
            r"(?<![0-9])(\d{6,9})(?![0-9])",
            re.IGNORECASE,
        ),
        "validator": _validate_nhif,
        "base_confidence": 0.85,  # the cue word is doing the work
    },
}


def detect_kenyan_ids(text: str) -> list[NationalID]:
    """Detect Kenyan identifiers: Huduma Namba, National ID, KRA PIN, NHIF."""
    results: list[NationalID] = []
    seen_spans: set[tuple[int, int]] = set()
    # Process more-specific patterns first so a KRA PIN isn't double-counted.
    for key in ("KE_HUDUMA", "KE_KRA_PIN", "KE_NHIF", "KE_ID"):
        spec = KE_PATTERNS[key]
        for m in spec["pattern"].finditer(text):
            span = (m.start(1), m.end(1))
            if any(_overlaps(span, s) for s in seen_spans):
                continue
            matched_text = m.group(1)
            is_valid, meta = spec["validator"](matched_text)
            if not is_valid and spec["validator"] is not _always_valid:
                continue
            confidence = spec["base_confidence"]
            if is_valid and spec["validator"] is not _always_valid:
                confidence = min(confidence + 0.05, 1.0)
            results.append(NationalID(
                text=matched_text,
                country="KE",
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
