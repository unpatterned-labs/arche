# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""MkDocs hooks for the generated API reference.

The docstrings cross-reference each other with Sphinx roles
(``:func:`extract_times```), which read well in ``help()`` and in an editor.
mkdocstrings renders Markdown, so a role would appear as the literal text
``:func:`` before the name. This drops the role and keeps the name as code;
``~a.b.c`` keeps only ``c``, as Sphinx does.
"""

from __future__ import annotations

import re

_ROLE = re.compile(r":(?:func|class|mod|meth|attr|data|exc|obj|const):<code>(~?)([^<]*)</code>")


def _code(m: re.Match) -> str:
    name = m.group(2).rsplit(".", 1)[-1] if m.group(1) else m.group(2)
    return f"<code>{name}</code>"


def on_page_content(html: str, **_: object) -> str:
    return _ROLE.sub(_code, html)
