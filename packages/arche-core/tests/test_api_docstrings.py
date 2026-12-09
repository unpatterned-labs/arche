# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Every public name is documented to one standard, and its examples run.

The standard is the NumPy docstring format (numpydoc), the one NumPy, SciPy,
pandas and NetworkX use, so the reference reads like theirs:

* a one-line summary that ends with a full stop;
* ``Parameters``: every parameter by name, with its type and meaning (a
  dataclass may list its fields under ``Attributes`` instead);
* ``Returns`` (or ``Yields``) for a function that returns something;
* ``Examples`` with at least one ``>>>`` line. The examples are run here, as
  doctests, so a documented output is a tested output.

``Raises``, ``See Also`` and ``Notes`` are encouraged and not checked.

Names written before the standard are listed in ``api_docs_todo.json`` with
what each still lacks. The list only shrinks: a new public name must meet the
standard, and a listed name that now meets it must come off the list. 1.0
ships with the list empty.

    uv run python packages/arche-core/tests/test_api_docstrings.py   # rewrite the list
"""

from __future__ import annotations

import doctest
import importlib
import inspect
import json
import re
from pathlib import Path

import pytest

TODO = Path(__file__).with_name("api_docs_todo.json")

# The public surface: each module's ``__all__``.
MODULES = (
    "arche",
    "arche.time",
    "arche.retrieval",
    "arche.addr",
    "arche.resolve",
    "arche.sign",
    "arche.attest",
    "arche.llm",
    "arche.llm.spatial",
    "arche.llm.temporal",
)

_SECTION = re.compile(r"^(?P<name>[A-Z][A-Za-z ]+)\n-{3,}\n", re.M)


def _public() -> dict[str, object]:
    """``{"module.name": object}`` for every public function and class, each object once."""
    out: dict[str, object] = {}
    seen: set[int] = set()
    for modname in MODULES:
        mod = importlib.import_module(modname)
        for name in getattr(mod, "__all__", ()):
            obj = getattr(mod, name, None)
            if not (inspect.isfunction(obj) or inspect.isclass(obj)):
                continue
            if not getattr(obj, "__module__", "").startswith("arche") or id(obj) in seen:
                continue
            seen.add(id(obj))
            out[f"{modname}.{name}"] = obj
    return out


def _sections(doc: str) -> dict[str, str]:
    marks = list(_SECTION.finditer(doc))
    return {
        m.group("name"): doc[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(doc)]
        for i, m in enumerate(marks)
    }


def _entries(section: str) -> set[str]:
    """Names in a numpydoc section: ``name : type`` lines, ``a, b : type``, ``**kwargs``."""
    names: set[str] = set()
    for line in section.splitlines():
        if not line or line[0].isspace():
            continue
        head = line.split(" : ")[0]
        names.update(n.strip().lstrip("*") for n in head.split(","))
    return names


def _parameters(obj: object) -> list[str]:
    target = obj
    if inspect.isclass(obj):
        if hasattr(obj, "__dataclass_fields__"):
            return [n for n in obj.__dataclass_fields__ if not n.startswith("_")]
        if "__init__" not in obj.__dict__:
            return []
        target = obj.__init__
    try:
        sig = inspect.signature(target)
    except (TypeError, ValueError):
        return []
    return [p.name for p in sig.parameters.values() if p.name not in ("self", "cls")]


def _returns_something(obj: object) -> bool:
    if inspect.isclass(obj):
        return False
    ann = inspect.signature(obj).return_annotation
    return ann not in (None, "None", inspect.Signature.empty)


def missing(obj: object) -> list[str]:
    """What ``obj``'s docstring lacks against the standard, as short labels."""
    doc = inspect.getdoc(obj) or ""
    if not doc:
        return ["docstring"]
    gaps = []
    summary = doc.split("\n\n", 1)[0].strip()
    if "\n" in summary or not summary.endswith("."):
        gaps.append("one-line summary")
    secs = _sections(doc)
    params = _parameters(obj)
    if params:
        listed = _entries(secs.get("Parameters", "")) | _entries(secs.get("Attributes", ""))
        absent = [p for p in params if p not in listed]
        if absent:
            gaps.append("parameters: " + ", ".join(absent))
    if _returns_something(obj) and not ({"Returns", "Yields"} & set(secs)):
        gaps.append("Returns")
    if ">>>" not in secs.get("Examples", ""):
        gaps.append("Examples")
    return gaps


def current() -> dict[str, list[str]]:
    return {name: gaps for name, obj in sorted(_public().items()) if (gaps := missing(obj))}


def test_no_new_public_name_is_undocumented() -> None:
    todo = json.loads(TODO.read_text(encoding="utf-8"))
    new = {n: g for n, g in current().items() if n not in todo}
    assert not new, (
        "These public names do not meet the docstring standard (see this file's "
        f"docstring), and are not on the list of older names:\n{json.dumps(new, indent=1)}"
    )


def test_the_list_only_shrinks() -> None:
    todo = json.loads(TODO.read_text(encoding="utf-8"))
    now = current()
    done = sorted(n for n in todo if n not in now)
    gone = sorted(n for n in todo if n not in _public())
    worse = {n: now[n] for n in todo if n in now and set(now[n]) - set(todo[n])}
    assert not done, f"Documented now: take these off api_docs_todo.json: {done}"
    assert not gone, f"No longer public: take these off api_docs_todo.json: {gone}"
    assert not worse, f"These lost documentation they had: {json.dumps(worse, indent=1)}"


def _examples() -> list[tuple[str, object]]:
    return [(n, o) for n, o in sorted(_public().items()) if ">>>" in (inspect.getdoc(o) or "")]


@pytest.mark.parametrize(("name", "obj"), _examples(), ids=[n for n, _ in _examples()])
def test_documented_examples_run(name: str, obj: object) -> None:
    finder = doctest.DocTestFinder(recurse=False)
    runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE)
    for test in finder.find(obj, name, globs={}):
        runner.run(test, out=lambda s: None)
    result = runner.summarize(verbose=False)
    if result.failed:
        report = []
        runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE)
        for test in finder.find(obj, name, globs={}):
            runner.run(test, out=report.append)
        failed = f"{name}: {result.failed} of {result.attempted} examples failed\n"
        pytest.fail(failed + "".join(report))


if __name__ == "__main__":
    TODO.write_text(json.dumps(current(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(current())} names written to {TODO}")
