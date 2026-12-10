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
    """Every model arche publishes, by name, with its summary and pins.

    Returns
    -------
    dict of str to dict
        One entry per model. Each holds ``task``, ``summary``, ``base``,
        ``repo`` and ``revision`` (where it is published, pinned), ``weights``
        (the digest the files must match), ``prefix``, ``pooling``,
        ``max_length``, ``dimensions``, ``size_mb``, ``licence``,
        ``training_data`` and ``results``. The dicts are copies; changing
        them changes nothing.

    See Also
    --------
    model_info : one entry.
    TextEncoder.from_pretrained : load a model by name.

    Examples
    --------
    >>> from arche.retrieval import models
    >>> list(models())
    ['arche-embed-org-118m-v1', 'arche-embed-org-118m-v2']
    >>> models()["arche-embed-org-118m-v1"]["licence"]
    'Apache-2.0'
    """
    return {name: dict(info) for name, info in _registry().items()}


def model_info(name: str) -> dict[str, Any]:
    """One model's registry entry.

    Parameters
    ----------
    name : str
        The model's name, as :func:`models` lists it.

    Returns
    -------
    dict
        A copy of the entry; see :func:`models` for its keys.

    Raises
    ------
    KeyError
        No model has that name. The message lists the names that exist.

    Examples
    --------
    >>> from arche.retrieval import model_info
    >>> info = model_info("arche-embed-org-118m-v1")
    >>> info["repo"], info["revision"][:7], info["dimensions"]
    ('unpatterned-labs/arche-embed-org-118m-v1', 'bc760ae', 384)
    """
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
    """A local folder holding a model's files, checked against the registry.

    Parameters
    ----------
    name : str
        The model's name, as :func:`models` lists it.
    download : bool, default True
        Fetch the files from the Hugging Face Hub at the pinned revision when
        they are not on this machine. Needs ``huggingface_hub``.

    Returns
    -------
    pathlib.Path
        The folder. Its weights digest to the value the registry lists.

    Raises
    ------
    KeyError
        No model has that name.
    FileNotFoundError
        The files are not on this machine and ``download`` is false, or the
        model has no published repo and revision yet.
    ValueError
        The files found do not digest to the listed weights: a different
        model under the same name.

    See Also
    --------
    TextEncoder.from_pretrained : load the model from this folder.

    Notes
    -----
    Looked for, in order: ``ARCHE_MODEL_DIR/<name>``,
    ``~/.cache/arche/models/<name>``, then the Hub. ``arche models pull
    <name>`` does the same from the shell.

    Examples
    --------
    >>> from arche.retrieval import model_path
    >>> model_path("arche-embed-org-118m-v1")  # doctest: +SKIP
    PosixPath('.../models--unpatterned-labs--arche-embed-org-118m-v1/snapshots/bc760ae...')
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
