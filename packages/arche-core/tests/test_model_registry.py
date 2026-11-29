# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Models by name: found where they should be, refused when they are not the listed weights,
and an encoder's candidates added to arche's own blocking with its weights in every decision id."""

from __future__ import annotations

import numpy as np
import pytest
from arche.resolve import reconcile
from arche.retrieval import _registry as registry
from arche.retrieval import model_info, model_path, models, weights_digest

NAME = "arche-embed-org-118m-v1"


class FakeEncoder:
    """Vectors by first letter: the plumbing, not a model."""

    def encode(self, texts):
        vecs = np.array([[1.0 if t and t[0].lower() == c else 0.0 for c in "bhkw"] + [0.1]
                         for t in texts], dtype="float32")
        return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)

    def pins(self):
        return {"encoder": "fake", "weights": "sha256:" + "0" * 64}


def test_the_registry_lists_the_organisation_model():
    info = model_info(NAME)
    assert NAME in models()
    assert info["prefix"] == "query: " and info["pooling"] == "mean" and info["max_length"] == 64
    assert info["weights"].startswith("sha256:") and len(info["weights"]) == 71


def test_an_unknown_name_says_what_exists():
    with pytest.raises(KeyError, match=NAME):
        model_info("arche-embed-nothing")


@pytest.fixture
def model_dir(tmp_path, monkeypatch):
    """A folder under ARCHE_MODEL_DIR, and a registry entry listing its digest."""
    folder = tmp_path / NAME
    folder.mkdir()
    (folder / "config.json").write_text("{}")
    (folder / "model.safetensors").write_bytes(b"\x00" * 16)
    monkeypatch.setenv("ARCHE_MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(registry, "CACHE", tmp_path / "empty-cache")
    entry = {**model_info(NAME), "weights": weights_digest(folder)}
    monkeypatch.setattr(registry, "_registry", lambda: {NAME: entry})
    return folder


def test_files_under_arche_model_dir_are_found_and_checked(model_dir):
    assert model_path(NAME) == model_dir


def test_files_that_are_not_the_listed_weights_are_refused(model_dir):
    (model_dir / "model.safetensors").write_bytes(b"\x00" * 15 + b"\x01")
    with pytest.raises(ValueError, match="does not hold"):
        model_path(NAME)


def test_an_unpublished_model_says_where_to_put_it(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCHE_MODEL_DIR", raising=False)
    monkeypatch.setattr(registry, "CACHE", tmp_path)
    entry = {**model_info(NAME), "repo": None, "revision": None}
    monkeypatch.setattr(registry, "_registry", lambda: {NAME: entry})
    with pytest.raises(FileNotFoundError, match="not published yet"):
        model_path(NAME)


def test_from_pretrained_will_not_change_what_the_model_computes(model_dir):
    from arche.retrieval import TextEncoder

    with pytest.raises(ValueError, match="fixes"):
        TextEncoder.from_pretrained(NAME, prefix="")


SITES = [{"id": "a1", "name": "Brindle Foods Ltd"},
         {"id": "a2", "name": "Walters Pet Foods"}]
REGISTER = [{"id": "c1", "name": "Brindle Foods Limited"},
            {"id": "c2", "name": "Waverley Animal Nutrition Limited"},
            {"id": "c3", "name": "Harrow Park Bakery Ltd"}]


def test_retrieve_adds_pairs_blocking_missed_and_pins_the_encoder():
    plain = reconcile(SITES, REGISTER, entity="legal_entity")
    found = reconcile(SITES, REGISTER, entity="legal_entity", retrieve=FakeEncoder(), retrieve_k=1)
    assert found["blocking"]["strategies"]["retrieved"] >= 1
    assert found["pins"]["retriever"]["weights"] == "sha256:" + "0" * 64
    assert found["pins"]["retriever"]["k"] == 1
    assert "retriever" not in plain["pins"]
    same = {e["b_id"]: e for e in plain["matches"] if e["a_id"] == "a1"}["c1"]
    moved = {e["b_id"]: e for e in found["matches"] if e["a_id"] == "a1"}["c1"]
    assert moved["score"] == same["score"] and moved["decision_id"] != same["decision_id"]
    added = [e for e in found["matches"] if e.get("candidate", {}).get("route") == "encoder"]
    assert all(0.0 <= e["candidate"]["retrieval_score"] <= 1.0 for e in added)


def test_retrieve_is_refused_where_it_cannot_add_anything():
    with pytest.raises(ValueError, match="already compares every pair"):
        reconcile(SITES, REGISTER, entity="legal_entity", retrieve=FakeEncoder(), block=None)
    with pytest.raises(ValueError, match="candidate_pairs"):
        reconcile(SITES, REGISTER, entity="legal_entity", retrieve=FakeEncoder(),
                  candidate_pairs=[{"a_id": "a1", "b_id": "c1"}], candidate_pins={"r": "x"})
    with pytest.raises(ValueError, match="retrieve_k"):
        reconcile(SITES, REGISTER, entity="legal_entity", retrieve=FakeEncoder(), retrieve_k=0)
