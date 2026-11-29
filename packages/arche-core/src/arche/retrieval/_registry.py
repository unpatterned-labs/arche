# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""The models arche knows by name, and where to find their files.

``arche/_data/models.json`` lists each model arche publishes: its Hugging Face
repo and the exact revision, the digest of the files that decide its output
(:func:`~arche.retrieval.weights_digest`), and how it must be called (prefix,
pooling, max length). A model is loaded by name, and refused when its files do
not digest to the listed value, so a receipt that names a model names the
weights that ran.

Files are looked for, in order:

1. ``ARCHE_MODEL_DIR/<name>`` (air-gapped machines),
2. ``~/.cache/arche/models/<name>``,
3. the Hugging Face Hub, at the listed revision, only when one is listed.
"""

from __future__ import annotations

import json
import os
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

#: Where :func:`model_path` looks after ``ARCHE_MODEL_DIR``.
CACHE = Path.home() / ".cache" / "arche" / "models"


@cache
def _registry() -> dict[str, dict[str, Any]]:
    text = resources.files("arche").joinpath("_data/models.json").read_text(encoding="utf-8")
    data = json.loads(text)
    if data.get("schema") != "arche.models.v1":
        raise ValueError(f"unknown model registry schema {data.get('schema')!r}")
    return data["models"]


def models() -> dict[str, dict[str, Any]]:
    """Every model arche knows by name, with its card summary and pins."""
    return {name: dict(info) for name, info in _registry().items()}


def model_info(name: str) -> dict[str, Any]:
    """One model's registry entry. ``KeyError`` lists the names that exist."""
    try:
        return dict(_registry()[name])
    except KeyError:
        known = ", ".join(sorted(_registry())) or "none"
        raise KeyError(f"no model named {name!r}; arche knows: {known}") from None


def _local(name: str) -> Path | None:
    roots = [Path(os.environ["ARCHE_MODEL_DIR"])] if os.environ.get("ARCHE_MODEL_DIR") else []
    for root in [*roots, CACHE]:
        candidate = root / name
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    return None


def model_path(name: str, *, download: bool = True) -> Path:
    """A local folder holding ``name``'s files, checked against the registry.

    Downloads from the Hub only when the registry lists a repo and revision and
    ``download`` is true. Raises ``ValueError`` when the files found do not
    digest to the listed weights: a different model under the same name.
    """
    from arche.retrieval._encoder import _WEIGHT_GLOBS, weights_digest

    info = model_info(name)
    path = _local(name)
    if path is None:
        if not (info.get("repo") and info.get("revision")):
            raise FileNotFoundError(
                f"{name} is not published yet. Put its files in "
                f"{CACHE / name} or in ARCHE_MODEL_DIR/{name}.")
        if not download:
            raise FileNotFoundError(f"{name} is not on this machine; "
                                    f"run `arche models pull {name}`")
        from huggingface_hub import snapshot_download

        path = Path(snapshot_download(info["repo"], revision=info["revision"],
                                      allow_patterns=[*_WEIGHT_GLOBS, "modules.json",
                                                      "sentence_bert_config.json", "1_Pooling/*",
                                                      "README.md", "arche_training.json"]))
    found = weights_digest(path)
    if found != info["weights"]:
        raise ValueError(
            f"{path} does not hold {name}: its files digest to {found}, "
            f"the registry lists {info['weights']}")
    return path
