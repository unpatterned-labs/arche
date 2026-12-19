# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Record identifiers: MRNs, health-plan ids, VINs, device ids and URLs.

:func:`detect_record_ids` is the one entry point. It runs
:func:`detect_record_numbers` (label-anchored MRNs, health-plan ids and device
serials; check-digit-validated VINs and IMEIs; MAC addresses) and
:func:`detect_urls` (every URL, flagged ``has_name_or_id_path``).
"""

from __future__ import annotations

from arche.detect.records.access import detect_credentials, detect_plates
from arche.detect.records.ids import detect_record_numbers, vin_check_digit_valid
from arche.detect.records.urls import detect_urls, person_signal
from arche.workflow._primitive import Detection


def detect_record_ids(text: str, jurisdiction: str | None = None) -> list[Detection]:
    """MRNs, health-plan ids, VINs, plates, device ids, logins, passwords and URLs, by offset.

    ``jurisdiction`` picks the plate shapes that stand without a label.

    A record number inside a URL (``/patients/MRN-00482913``) is dropped: the
    URL detection already covers it.
    """
    urls = detect_urls(text)
    ids = [d for d in detect_record_numbers(text)
           if not any(u.start < d.end and d.start < u.end for u in urls)]
    access = [*detect_credentials(text), *detect_plates(text, jurisdiction)]
    # "t.me/ada_obi" is how to reach someone, not a web page
    links = [d for d in access if d.category == "PII-3-MESSAGING_HANDLE"]
    urls = [u for u in urls if not any(u.start < d.end and d.start < u.end for d in links)]
    taken = [*ids, *urls]
    for d in access:
        if not any(t.start < d.end and d.start < t.end for t in taken):
            taken.append(d)
    return sorted(taken, key=lambda d: d.start)


__all__ = [
    "detect_credentials", "detect_plates", "detect_record_ids", "detect_record_numbers",
    "detect_urls", "person_signal",
    "vin_check_digit_valid",
]
