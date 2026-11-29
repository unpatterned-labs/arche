# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Pair review reports its pace and its planted controls, as Check mode does.

A run of quick agreements and a careful review look the same in a reviewed CSV.
On 28 Nov 2026 a 75-pair pack was marked at a median of 2 seconds a pair and only
timestamps showed it. Now each mark records the seconds its card was open, a pack
may carry planted pairs (`control` = 1) that the browser never sees, and the export
writes a summary saying how many were caught.
"""

from __future__ import annotations

import csv
import hashlib
import importlib
import json

import pytest


@pytest.fixture(scope="module")
def studio():
    return importlib.import_module("arche._studio")


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, studio, monkeypatch):
    # As in test_studio_loads: nothing here may write to a real reviewer's state.
    from arche._studio.state import Store
    monkeypatch.setattr(studio, "STATE", Store(tmp_path / "state.sqlite3"))
    monkeypatch.setattr(studio, "STUDIO_STATE", tmp_path)
    monkeypatch.setattr(studio, "KEY_PATH", tmp_path / "key.pem")
    monkeypatch.setattr(studio, "HASH_KEY_PATH", tmp_path / "hash.key")
    monkeypatch.setattr(studio, "PACKS", tmp_path)


@pytest.fixture
def pack(tmp_path):
    """Four pairs, one of them planted: a company that has nothing to do with the site."""
    from arche.review import read_pack

    d = tmp_path / "checks"
    d.mkdir()
    rows = []
    for i, (left, right, planted) in enumerate([
            ("Brindle Foods - Leeds", "BRINDLE FOODS LIMITED", ""),
            ("Harrow Park Bakery", "HARROW PARK BAKERY LTD", ""),
            ("Kettle Lane Dairy", "KETTLE LANE DAIRY LIMITED", ""),
            ("Walters Pet Foods", "KINGSLEY EDUCATION CONSULTANCY LIMITED", "1")]):
        rows.append({"decision_id": f"t:{i}", "decision": "review", "score": "",
                     "left_id": f"s{i}", "left_name": left,
                     "right_id": f"c{i}", "right_name": right,
                     "control": planted, "evidence": "{}", "review_outcome": "",
                     "reviewer": "", "reviewed_at": "", "reason": ""})
    with (d / "adjudication_pack.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ids = "\n".join(r["decision_id"] for r in rows).encode()
    (d / "manifest.json").write_text(json.dumps({
        "schema": "arche.review_pack.v1",
        "content_sha256": read_pack(d / "adjudication_pack.csv").content_digest,
        "rows": len(rows), "decisions": {"review": len(rows)},
        "decision_ids_sha256": hashlib.sha256(ids).hexdigest(),
        "review_fields": ["review_outcome", "reviewer", "reviewed_at", "reason"],
        "review_outcomes": ["same_entity", "different", "unresolved"]}), encoding="utf-8")
    return "checks/adjudication_pack.csv"


def _mark(studio, pack, i, outcome, seconds, reason=""):
    studio._mark({"pack": pack, "decision_id": f"t:{i}", "outcome": outcome,
                  "reviewer": "dee", "reason": reason, "seconds": seconds})


def test_the_browser_never_sees_which_pairs_are_planted(studio, pack):
    loaded = studio._load_pack(pack)
    assert "control" not in loaded["fields"]
    assert all("control" not in r for r in loaded["rows"])
    assert len(loaded["rows"]) == 4


def test_each_mark_keeps_the_seconds_its_card_was_open(studio, pack):
    _mark(studio, pack, 0, "same_entity", 12.34)
    _mark(studio, pack, 1, "same_entity", "not a number")
    _mark(studio, pack, 2, "same_entity", 99999)
    cur = studio.STATE.current(pack)
    assert cur["t:0"]["seconds"] == 12.3
    assert cur["t:1"]["seconds"] is None
    assert cur["t:2"]["seconds"] == 3600.0


def test_the_export_says_how_the_review_went(studio, pack, tmp_path):
    _mark(studio, pack, 0, "same_entity", 9.0)
    _mark(studio, pack, 1, "same_entity", 1.0)
    _mark(studio, pack, 2, "different", 14.0, reason="another dairy on the same lane")
    _mark(studio, pack, 3, "different", 6.0)
    result = studio._save_review({"pack": pack, "reviewer": "dee"})
    s = result["summary"]
    assert s["marked"] == 4 and s["median_seconds"] == 7.5 and s["under_3_seconds"] == 1
    assert s["controls"] == {"in_pack": 1, "marked": 1, "caught": 1, "passed_as_same": 0}
    assert s["reasons_given"] == 1
    written = json.loads((tmp_path / "checks" / "adjudication_pack_review_summary.json")
                         .read_text(encoding="utf-8"))
    assert written == s


def test_a_planted_pair_passed_as_same_is_reported(studio, pack):
    _mark(studio, pack, 3, "same_entity", 2.0)
    s = studio._save_review({"pack": pack, "reviewer": "dee"})["summary"]
    assert s["controls"]["passed_as_same"] == 1 and s["controls"]["caught"] == 0


def test_a_pack_without_controls_says_nothing_about_them(studio, tmp_path):
    from arche.report import review_pack
    from arche.resolve import reconcile

    a = [{"id": "1", "name": "Amara Patel", "birth_date": "2016-06-28"}]
    review_pack(reconcile(a, a, entity="person", id_field="id"), a, a,
                out_dir=tmp_path / "p", entity="person", sides=("left", "right"), reveal=True)
    s = studio._save_review({"pack": "p/pack.csv", "reviewer": "dee"})["summary"]
    assert "controls" not in s


def test_an_older_state_file_gains_the_seconds_column(tmp_path):
    import sqlite3

    from arche._studio.state import Store

    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as c:
        c.executescript("""CREATE TABLE mark (id INTEGER PRIMARY KEY AUTOINCREMENT,
            pack TEXT NOT NULL, pack_digest TEXT NOT NULL, decision_id TEXT NOT NULL,
            outcome TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', reviewer TEXT NOT NULL,
            marked_at TEXT NOT NULL);
            INSERT INTO mark (pack, pack_digest, decision_id, outcome, reviewer, marked_at)
            VALUES ('p', 'd', 'x', 'different', 'dee', '2026-11-01T00:00:00Z');""")
    store = Store(path)
    assert store.current("p")["x"]["seconds"] is None
    store.mark(pack="p", pack_digest="d", decision_id="y", outcome="same_entity",
               reviewer="dee", seconds=4.0)
    assert store.current("p")["y"]["seconds"] == 4.0
