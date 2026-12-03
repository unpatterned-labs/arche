# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""A griffe extension: the API reference sees arche's lazy exports.

``arche/__init__.py`` and ``arche/llm/__init__.py`` load their names on first
use (PEP 562 ``__getattr__`` over a ``_LAZY`` table), so ``import arche``
stays fast. Reading the source, as the reference does, would see none of
them. This adds each name in a package's ``__all__`` that its ``_LAZY`` maps
as an alias on that package, so the reference documents ``arche.compare``
from the docstring where it is defined, under the name a caller uses.

One name needs more: ``arche.resolve.reconcile`` is both a function in
``arche/resolve/__init__.py`` and a submodule (``arche/resolve/reconcile.py``).
At runtime the function wins, as the package defines it after importing the
submodule; reading the package, the submodule wins. For such a name the parent
file is read on its own, where only the function exists.
"""

from __future__ import annotations

import ast
from typing import Any

import griffe


def _literal(tree: ast.Module, name: str) -> Any:
    for node in tree.body:
        target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
        if isinstance(target, ast.Name) and target.id == name and node.value is not None:
            return ast.literal_eval(node.value)
    return None


def _modules(module: griffe.Module):
    yield module
    for sub in module.modules.values():
        if not sub.is_alias:
            yield from _modules(sub)


def _target(package: str, entry: Any, name: str) -> tuple[str, str]:
    """``_LAZY`` maps a name to ``(".module", "attr")`` or to a submodule name."""
    if isinstance(entry, tuple):
        module, attr = entry
        return (package + module if module.startswith(".") else module), attr
    return f"{package}.{entry}", name


class LazyExports(griffe.Extension):
    """Add lazily loaded public names, as each package's ``_LAZY`` maps them, as aliases."""

    def on_package(self, *, pkg: griffe.Module, loader: griffe.GriffeLoader, **kwargs: Any) -> None:
        if pkg.name != "arche":
            return
        for module in _modules(pkg):
            if module.filepath is None or module.filepath.name != "__init__.py":
                continue
            tree = ast.parse(module.filepath.read_text(encoding="utf-8"))
            lazy = _literal(tree, "_LAZY") or {}
            if not lazy:
                continue
            for name in _literal(tree, "__all__") or []:
                if name in module.members or name not in lazy:
                    continue
                module_path, attr = _target(module.path, lazy[name], name)
                parent = loader.modules_collection.get_member(module_path)
                member = parent.members.get(attr)
                if member is not None and member.is_module:
                    # The name is also a submodule: read the parent file alone.
                    alone = griffe.visit(
                        module_path, parent.filepath, parent.filepath.read_text(encoding="utf-8")
                    )
                    member = alone.members[attr]
                    module.set_member(name, griffe.Alias(name, member, parent=module))
                else:
                    module.set_member(
                        name, griffe.Alias(name, f"{module_path}.{attr}", parent=module)
                    )
