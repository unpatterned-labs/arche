# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""The front pages' numbers are tied to their results, and PyPI shows the same README as GitHub.

Every percentage, and every "from N to M", on the README, the docs home page, the comparison
page and llms.txt must sit inside a link to one anchored result on the benchmarks page, and
every number in that link must appear in that result's section. A number changed in one place
and not the other, or pointing at the wrong result, fails here. Code blocks are left out: they
show program output.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
DOCS = REPO / "docs-site" / "docs"
BENCH = DOCS / "reference" / "benchmarks.md"
FRONT = [REPO / "README.md", DOCS / "index.md", DOCS / "reference" / "compared.md",
         DOCS / "llms.txt"]

_FENCE = re.compile(r"```.*?```", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)"
                   r"|<a [^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", re.S)
_CLAIM = re.compile(r"\d[\d,]*(?:\.\d+)?%|\bfrom [\d,]+ to [\d,]+\b")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _sections() -> dict[str, str]:
    text = BENCH.read_text(encoding="utf-8")
    heads = list(re.finditer(r"^(#+) .*\{#([\w-]+)\}\s*$", text, re.M))
    out = {}
    for h in heads:
        level, rest = len(h.group(1)), text[h.end():]
        nxt = re.search(rf"^#{{1,{level}}} ", rest, re.M)
        out[h.group(2)] = rest[: nxt.start()] if nxt else rest
    return out


def _numbers(s: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(s)}


def _anchor(target: str) -> str | None:
    m = re.search(r"benchmarks(?:\.md|/)#([\w-]+)$", target)
    return m.group(1) if m else None


@pytest.mark.parametrize("page", [p for p in FRONT if p.is_file()], ids=lambda p: p.name)
def test_every_headline_number_links_to_its_result(page: Path) -> None:
    text = _FENCE.sub("", page.read_text(encoding="utf-8"))
    sections = _sections()
    problems = []
    linked = []
    for m in _LINK.finditer(text):
        if m.group(1) is not None:
            label, target = m.group(1), m.group(2)
        else:
            label, target = m.group(4), m.group(3)
        anchor = _anchor(target)
        linked.append((m.start(), m.end()))
        if anchor is None or not _CLAIM.search(label):
            continue
        if anchor not in sections:
            problems.append(f"{label!r} links to #{anchor}, not on the benchmarks page")
            continue
        missing = _numbers(label) - _numbers(sections[anchor])
        if missing:
            problems.append(f"{label!r}: {sorted(missing)} not in the #{anchor} result")
    for m in _CLAIM.finditer(text):
        if not any(s <= m.start() < e for s, e in linked):
            line = text[: m.start()].count("\n") + 1
            problems.append(f"line {line}: {m.group(0)!r} is not in a link to a benchmarks result")
    assert not problems, "\n".join(problems)


def test_pypi_shows_the_same_readme_as_github() -> None:
    package = REPO / "packages" / "arche-core" / "README.md"
    assert package.read_bytes() == (REPO / "README.md").read_bytes(), (
        "packages/arche-core/README.md is the PyPI page and must be a copy of README.md: "
        "cp README.md packages/arche-core/README.md")
