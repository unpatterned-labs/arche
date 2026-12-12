# Copyright 2026 unpatterned.org
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Reconciliation metrics — measure the matcher against labelled pairs.

Given :func:`arche.resolve.reconcile`'s output and a set of gold (a_id, b_id)
true-match pairs, compute the numbers that decide whether a matcher is safe to
run a master facility list on:

* **precision / recall / F1** on the ``match`` decisions;
* **false-merge rate** — the fraction of hard-negative pairs (genuinely
  different things, e.g. a clinic and a mosque at one coordinate) that were
  auto-``match``ed. This is the SAFETY metric; a bad merge misroutes real-world
  resources. Target 0.
* **surfaced recall** — gold pairs that reached a human's attention (``match``
  *or* ``review``); the honest measure when the engine routes conservatively.
* **review-queue size** — the real human cost.

Pure Python, no dependencies. Feed it labelled slices (transliteration,
type-variant, near-duplicate negative, GPS-discordant positive) to get the
per-slice breakdown a partner like GRID3 will ask for.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def _pairs(items: Iterable) -> set[tuple]:
    return {tuple(p) for p in items}


def evaluate(
    matches: list[dict[str, Any]],
    gold: Iterable,
    *,
    hard_negatives: Iterable = (),
) -> dict[str, Any]:
    """Score reconcile output against gold pairs.

    Parameters
    ----------
    matches:
        The ``matches`` list from :func:`reconcile` — dicts carrying ``a_id``,
        ``b_id`` and ``decision`` (``"match"`` / ``"review"``).
    gold:
        Iterable of ``(a_id, b_id)`` pairs that are true matches.
    hard_negatives:
        Iterable of ``(a_id, b_id)`` pairs that must NOT be auto-matched
        (near-duplicate negatives). Drives ``false_merge_rate``.

    Returns
    -------
    dict
        precision / recall / f1 / true_positives / false_positives /
        false_negatives / matches / review_queue / surfaced_recall /
        false_merge_rate / false_merges.
    """
    gold_set = _pairs(gold)
    neg_set = _pairs(hard_negatives)

    matched = {(m["a_id"], m["b_id"]) for m in matches if m.get("decision") == "match"}
    surfaced = {
        (m["a_id"], m["b_id"]) for m in matches
        if m.get("decision") in ("match", "review")
    }
    review = sum(1 for m in matches if m.get("decision") == "review")

    tp = len(matched & gold_set)
    fp = len(matched - gold_set)
    fn = len(gold_set - matched)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    false_merges = matched & neg_set
    fmr = len(false_merges) / len(neg_set) if neg_set else 0.0
    surfaced_recall = len(surfaced & gold_set) / len(gold_set) if gold_set else 1.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "matches": len(matched),
        "review_queue": review,
        "surfaced_recall": round(surfaced_recall, 4),
        "false_merge_rate": round(fmr, 4),
        "false_merges": sorted(false_merges),
    }


def evaluate_slices(
    matches: list[dict[str, Any]],
    slices: dict[str, dict[str, Iterable]],
) -> dict[str, dict[str, Any]]:
    """Per-slice metrics. ``slices`` maps a slice name to ``{"gold": ..., "hard_negatives": ...}``.

    Lets a benchmark report where the matcher wins and loses (transliteration,
    type-variant, near-duplicate negative, ...), not just an average.
    """
    return {
        name: evaluate(
            matches, spec.get("gold", ()),
            hard_negatives=spec.get("hard_negatives", ()),
        )
        for name, spec in slices.items()
    }


def explain_misses(result: dict[str, Any], gold: Iterable) -> dict[str, Any]:
    """Where each true pair ended up, so a missed pair has a reason.

    A true pair that is not a ``match`` was lost at one of three steps, and each
    has a different fix:

    * ``never_proposed`` — blocking never put the two records side by side. No
      comparator, threshold or reviewer can find it; only another candidate
      route can (shared words, ``retrieve=``, an ID).
    * ``below_floor`` — proposed and compared, but scored under the review
      floor, so no edge was returned. The comparators or their weights.
    * ``review`` — surfaced to a person. Recall a reviewer can still win.

    ``result`` is :func:`reconcile`'s output from a run given
    ``truth_pairs=gold``: that run lists the pairs blocking never proposed
    (``result["blocking"]["missed"]``). Without it, the first two cannot be
    told apart and are counted together as ``not_surfaced``.

    Returns counts, shares of the gold pairs, and the pairs themselves (ids
    only) for each bucket.

    Examples
    --------
    >>> result = {"matches": [{"a_id": 1, "b_id": "x", "decision": "match"},
    ...                       {"a_id": 2, "b_id": "y", "decision": "review"}],
    ...           "blocking": {"missed": [(4, "w")]}}
    >>> out = explain_misses(result, [(1, "x"), (2, "y"), (3, "z"), (4, "w")])
    >>> out["counts"]
    {'match': 1, 'review': 1, 'below_floor': 1, 'never_proposed': 1}
    """
    gold_set = _pairs(gold)
    decided = {(m["a_id"], m["b_id"]): m.get("decision") for m in result.get("matches", ())}
    buckets: dict[str, set[tuple]] = {"match": set(), "review": set()}
    rest: set[tuple] = set()
    for pair in gold_set:
        d = decided.get(pair)
        if d in buckets:
            buckets[d].add(pair)
        else:
            rest.add(pair)
    missed = result.get("blocking", {}).get("missed")
    if missed is None:
        buckets["not_surfaced"] = rest
    else:
        never = _pairs(missed) & rest
        buckets["below_floor"] = rest - never
        buckets["never_proposed"] = never
    n = len(gold_set)

    def _sorted(ps: set[tuple]) -> list[tuple]:
        return sorted(ps, key=lambda p: (str(p[0]), str(p[1])))

    return {
        "gold": n,
        "counts": {k: len(v) for k, v in buckets.items()},
        "shares": {k: round(len(v) / n, 4) if n else 0.0 for k, v in buckets.items()},
        "pairs": {k: _sorted(v) for k, v in buckets.items() if k != "match"},
    }


def _route_pairs(list_a: list[dict], list_b: list[dict], route: Any, *,
                 field: str) -> set[tuple[int, int]]:
    """Candidate pairs, as row indices, for one route specification."""
    if route == "words":
        from arche.resolve._block import token_candidate_pairs
        return set(token_candidate_pairs(list_a, list_b, (field,)))
    if isinstance(route, tuple) and route and route[0] == "tfidf":
        from arche.retrieval import CharNgramIndex
        k = int(route[1])
        right = [(j, str(r.get(field) or "").strip()) for j, r in enumerate(list_b)]
        right = [(j, t) for j, t in right if t]
        if not right:
            return set()
        index = CharNgramIndex([t for _, t in right])
        out = set()
        for i, r in enumerate(list_a):
            text = str(r.get(field) or "").strip()
            if text:
                out.update((i, right[row][0]) for row, _ in index.search(text, k))
        return out
    if isinstance(route, tuple) and route and route[0] == "encoder":
        from arche.resolve.reconcile import _add_retrieved
        pairs: list[tuple[int, int]] = []
        _add_retrieved(list_a, list_b, pairs, {}, route[1], int(route[2]), field)
        return set(pairs)
    raise ValueError(
        f"unknown route {route!r}; use 'words', ('tfidf', k), ('encoder', encoder, k), "
        "or a list of (a_id, b_id) pairs")


def blocking_routes(
    list_a: list[dict],
    list_b: list[dict],
    gold: Iterable,
    routes: dict[str, Any],
    *,
    id_field: str = "id",
    field: str = "name",
) -> dict[str, Any]:
    """Recall against cost for each candidate route, and for their union.

    Recall alone says nothing about a blocker: comparing every pair has recall
    1.0. Each route is reported with what it costs, the pairs it proposes per
    left record, so routes can be chosen at a budget. Routes run alone, and
    then added one at a time in the order given, so the table shows what each
    adds on top of the ones before it.

    ``routes`` maps a name to one of:

    * ``"words"`` — records sharing a rare word in ``field`` (arche's word
      blocking, the token part of ``block="union"``);
    * ``("tfidf", k)`` — each left record's ``k`` nearest right records by
      character 3-gram TF-IDF on ``field``;
    * ``("encoder", encoder, k)`` — the same with a text encoder, as
      ``reconcile(retrieve=encoder, retrieve_k=k)`` adds them;
    * a list of ``(a_id, b_id)`` pairs from anywhere else (an ID join, another
      tool), in ``id_field`` values.

    Returns ``{"gold", "left_records", "routes": {name: {...}}, "cumulative":
    [{...}], "missed_by_all": [(a_id, b_id)]}``, where each entry has
    ``recall``, ``pairs``, ``pairs_per_record`` and ``found``; a route alone
    also has ``only_here``, the gold pairs no other route found.

    Examples
    --------
    >>> a = [{"id": "a1", "name": "Kano Water Board"},
    ...      {"id": "a2", "name": "NPHCDA"}]
    >>> b = [{"id": "b1", "name": "Kano State Water Board"},
    ...      {"id": "b2", "name": "National Primary Health Care Development Agency"}]
    >>> gold = [("a1", "b1"), ("a2", "b2")]
    >>> out = blocking_routes(a, b, gold, {"words": "words", "nphcda": [("a2", "b2")]})
    >>> out["routes"]["words"]["recall"], out["cumulative"][-1]["recall"]
    (0.5, 1.0)
    """
    gold_set = _pairs(gold)
    ids_a = [r.get(id_field, i) for i, r in enumerate(list_a)]
    ids_b = [r.get(id_field, j) for j, r in enumerate(list_b)]
    n_left = len(list_a)

    found_by: dict[str, set[tuple]] = {}
    size: dict[str, int] = {}
    for name, route in routes.items():
        if isinstance(route, list):
            pairs = _pairs(route)
        else:
            pairs = {(ids_a[i], ids_b[j])
                     for i, j in _route_pairs(list_a, list_b, route, field=field)}
        size[name] = len(pairs)
        found_by[name] = pairs

    def _row(pairs: set[tuple], n_pairs: int) -> dict[str, Any]:
        hit = len(pairs & gold_set)
        return {"recall": round(hit / len(gold_set), 4) if gold_set else 1.0,
                "found": hit, "pairs": n_pairs,
                "pairs_per_record": round(n_pairs / n_left, 2) if n_left else 0.0}

    alone = {}
    for name, pairs in found_by.items():
        others = set().union(*(p for k, p in found_by.items() if k != name))
        alone[name] = {**_row(pairs, size[name]),
                       "only_here": len((pairs & gold_set) - others)}
    cumulative, so_far, names = [], set(), []
    for name, pairs in found_by.items():
        so_far |= pairs
        names.append(name)
        cumulative.append({"routes": list(names), **_row(so_far, len(so_far))})
    return {
        "gold": len(gold_set),
        "left_records": n_left,
        "routes": alone,
        "cumulative": cumulative,
        "missed_by_all": sorted(gold_set - so_far, key=lambda p: (str(p[0]), str(p[1]))),
    }
