# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Every chapter of the example book in ``examples/arche-book`` runs.

A chapter is a session: its ``{python}`` cells run concatenated, in order, in a
fresh interpreter whose working directory is the book, as Quarto would run them.
A cell marked ``#| eval: false`` is shown in the book and not run (it downloads
a model); nothing else is exempt.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
BOOK = REPO / "examples" / "arche-book"

_CELL = re.compile(r"```\{python\}\n(.*?)```", re.S)
_NO_EVAL = re.compile(r"^#\|\s*eval:\s*false\s*$", re.M)


def _chapters() -> list[Path]:
    if not BOOK.is_dir():
        return []
    return sorted(p for p in BOOK.glob("*.qmd") if _CELL.search(p.read_text(encoding="utf-8")))


def _session(chapter: Path) -> tuple[str, int]:
    text = chapter.read_text(encoding="utf-8")
    parts = []
    for m in _CELL.finditer(text):
        if _NO_EVAL.search(m.group(1)):
            continue
        line = text[: m.start()].count("\n") + 1
        parts.append(f"# --- {chapter.name}:{line}\n{m.group(1)}")
    return "\n".join(parts), len(parts)


CHAPTERS = _chapters()


@pytest.mark.skipif(not CHAPTERS, reason="examples/arche-book not present in this checkout")
@pytest.mark.parametrize("chapter", CHAPTERS, ids=lambda p: p.name)
def test_book_chapter_runs(chapter: Path, tmp_path: Path) -> None:
    source, count = _session(chapter)
    script = tmp_path / f"{chapter.stem}.py"
    script.write_text(source, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=600,
        cwd=BOOK,
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-12:])
        pytest.fail(
            f"{chapter.name}: {count} cell(s) run as one session, exited {proc.returncode}.\n"
            f"The '# --- chapter.qmd:N' comments in the traceback give the cell.\n\n{tail}"
        )


def test_the_book_does_not_skip_its_way_to_green() -> None:
    """Only a download may be marked not to run."""
    for chapter in CHAPTERS:
        for m in _CELL.finditer(chapter.read_text(encoding="utf-8")):
            if _NO_EVAL.search(m.group(1)):
                assert "from_pretrained" in m.group(1), (
                    f"{chapter.name}: a cell marked eval: false that downloads nothing"
                )
