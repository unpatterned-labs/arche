# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``reconcile(..., ask=model)``: a language model settles the records the engine left in review.

For each record on the left with no match and at least one ``review`` edge, the model sees the
record and up to ten candidates in an order fixed by a hash, and answers with one candidate,
``none`` or ``not sure``. With ``graph=`` it also sees what the graph knows about each
candidate (:func:`arche.identity.facts_about`). A chosen edge becomes ``match``; the record's
other edges become ``no_match``; ``none`` makes them all ``no_match``; ``not sure`` leaves them in
review. Every edge it touched carries ``asked``; the model and the instructions are pinned.

The records are sent to the model's provider unless it is an Ollama on this machine. In a list
of people that is personal data.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Any

_K = 10

_SAME = {
    "person": "Two records are the same when they are about one real person. Relatives, namesakes "
              "and people at the same address are not the same.",
    "legal_entity": "Two records are the same when they are one legal organisation. A parent, a "
                    "subsidiary, a trading arm or an unrelated organisation with a similar name is "
                    "not it. A registered address often differs from a trading address.",
    "place": "Two records are the same when they are one real place. Places with similar names "
             "elsewhere, and different places close together, are not the same.",
}
_SAME["organisation"] = _SAME["organization"] = _SAME["legal_entity"]

_PROMPT = """You match one record to a list of candidates from another database.

{same}

The right record may not be among the candidates: that is common. A wrong match does more harm than a missed one.
Answer with JSON only: {{"match": "c3"}} for the candidate that is the same, {{"match": "none"}} when none of them is, or
{{"match": "not sure"}} when the records do not let you tell."""  # noqa: E501

_FACTS = """

Some candidates carry facts from an identity graph: "former names" with the date each ended; "others at the same address", where a
large number means a shared office or agent's address and says little; and "owned by" and "owns", which are control links with dates."""  # noqa: E501


def system_prompt(entity: str | None, graph: bool) -> str:
    """The instructions the model is given."""
    same = _SAME.get(entity or "", "Two records are the same when they are about one real thing.")
    return _PROMPT.format(same=same) + (_FACTS if graph else "")


def _h(*parts: Any) -> str:
    return hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()


def _shown(record: dict[str, Any], id_field: str) -> dict[str, Any]:
    return {k: v for k, v in record.items()
            if k != id_field and not str(k).startswith("_") and v not in (None, "", [], {})}


def ask_review(matches: list[dict[str, Any]], list_a: Sequence[dict], list_b: Sequence[dict],
               call: Callable[[list[dict[str, str]]], str], *, entity: str | None, graph: Any,
               id_field: str, name_field: str) -> dict[str, int]:
    """Settle review edges by asking; edits ``matches`` in place and returns counts."""
    from arche.identity._facts import facts_about
    from arche.identity._use import _entity_for

    by_a = {repr(r.get(id_field, i)): r for i, r in enumerate(list_a)}
    by_b = {repr(r.get(id_field, j)): r for j, r in enumerate(list_b)}
    edges = defaultdict(list)
    for e in matches:
        edges[repr(e["a_id"])].append(e)
    system = system_prompt(entity, graph is not None)
    counts = {"records": 0, "matched": 0, "none": 0, "not_sure": 0, "unanswered": 0}
    for a, mine in edges.items():
        if any(e["decision"] == "match" for e in mine):
            continue
        review = sorted((e for e in mine if e["decision"] == "review"),
                        key=lambda e: (-(e.get("score") or 0), repr(e["b_id"])))[:_K]
        if not review or a not in by_a:
            continue
        review.sort(key=lambda e: _h("ask-order", a, repr(e["b_id"])))
        lines = []
        for n, e in enumerate(review, 1):
            rb = by_b.get(repr(e["b_id"]), {})
            shown = _shown(rb, id_field)
            if graph is not None:
                ent, _ = _entity_for(graph, rb, id_field, name_field)
                if ent is not None:
                    shown.update(facts_about(graph, ent))
            lines.append(f"c{n}: " + json.dumps(shown, ensure_ascii=False, default=str))
        text = (f"Record: {json.dumps(_shown(by_a[a], id_field), ensure_ascii=False, default=str)}"
                "\n\nCandidates:\n" + "\n".join(lines))
        counts["records"] += 1
        raw = call([{"role": "system", "content": system}, {"role": "user", "content": text}])
        m = re.search(r'"match"\s*:\s*"([^"]+)"', raw or "")
        answer = m[1].strip().lower() if m else ""
        if re.fullmatch(r"c\d+", answer) and 0 < int(answer[1:]) <= len(review):
            chosen = review[int(answer[1:]) - 1]
            for e in mine:
                e["decision"] = "match" if e is chosen else "no_match"
                e["asked"] = {"answer": "this one" if e is chosen else "another"}
            counts["matched"] += 1
        elif answer == "none":
            for e in mine:
                e["decision"] = "no_match"
                e["asked"] = {"answer": "none"}
            counts["none"] += 1
        else:
            key = "not_sure" if answer == "not sure" else "unanswered"
            for e in review:
                e["asked"] = {"answer": key.replace("_", " ")}
            counts[key] += 1
    return counts


def describe(model: Any, entity: str | None, graph: bool) -> dict[str, Any]:
    """What to pin about the model that was asked: never a key."""
    from arche.detect.judge import describe as judge_describe

    about = judge_describe(model)
    return {"provider": about["provider"], "model": about["model"], "local": about["local"],
            "graph_facts": graph,
            "prompt": _h(system_prompt(entity, graph))[:16]}
