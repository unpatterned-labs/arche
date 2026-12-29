# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""LLM-proposed spatial role labeling — the model proposes, the cue engine
verifies.

The deterministic :func:`arche.addr.extract_places` abstains where cues run
out. This module is the seam for callers who want a model to read the messy
tail — with one non-negotiable constraint carried over from the design:

    **A model-proposed role is only accepted when its cue can be located in
    the source text, adjacent to the span, and matched against the shipped
    cue pack for that role.** A proposal whose cue is missing, fabricated,
    non-adjacent, or inconsistent with the pack is downgraded to
    ``role="unknown"`` — kept as a mention, stripped of the guess.

That keeps the ``cue`` field meaning what it says (the linguistic evidence
that decided the role) rather than a post-hoc rationalization the model
wrote. Grade any of it — this proposer, your own prompt, a raw model —
against the shipped gold set with :func:`arche.addr.grade_places`.

``extract_places(text, read=...)`` is a second, experimental mode without the
cue pack: the model reads the whole text and decides, and the code checks only
that the places and the deciding words are in the text.

Offline by design: ``complete_fn`` is any callable; no network in tests.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from arche.addr.parse import infer_jurisdiction, parse_address
from arche.addr.roles import (
    _BOUNDARY_RE,
    _CONFIDENCE,
    _ROLES,
    _STATUS_RE,
    PlaceMention,
    RolePack,
    _clause_of,
    _gazetteer_index,
    load_role_pack,
)
from arche.llm.providers import _unwrap_list

_FENCE = re.compile(r"^```[a-zA-Z]*\n|\n```$")


def build_places_messages(pack: RolePack, text: str) -> list[dict[str, str]]:
    """The proposal prompt, generated from the cue pack alone."""
    by_role: dict[str, list[str]] = {}
    for r in pack.rules:
        if r.kind == "pair":
            continue
        by_role.setdefault(r.roles[0], []).extend(r.cues[:4])
    cue_lines = "\n".join(
        f"- {role}: e.g. {', '.join(repr(c) for c in cues[:6])}"
        for role, cues in sorted(by_role.items())
    )
    system = (
        "You label place/address mentions in text with their spatial role.\n"
        "Roles (use ONLY these): origin | destination | location | via | "
        "unknown.\n\n"
        "For EVERY place mention, emit one object:\n"
        '  {"text": "<verbatim substring>", "role": "<role>", '
        '"cue": "<the verbatim word(s) that decided the role, or null>"}\n\n'
        "Rules:\n"
        "- text and cue MUST be verbatim substrings of the input. Never "
        "invent an address.\n"
        "- If no cue in the text supports a role, use role \"unknown\" and "
        "cue null. Do not guess.\n"
        f"Example cues per role (pack {pack.pin}):\n{cue_lines}\n\n"
        "Respond with a JSON array only."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": text},
    ]


@dataclass
class LLMPlaceExtraction:
    """Model-proposed place mentions after deterministic cue verification."""

    mentions: list[PlaceMention]
    violations: list[str] = field(default_factory=list)
    downgrades: list[str] = field(default_factory=list)
    model: str = ""
    prompt_sha256: str = ""
    pack: str = ""

    def pins(self) -> dict[str, Any]:
        """Provenance pins: which model proposed, under which prompt and cue
        pack, and that the proposal step is not reproducible (the
        verification step is)."""
        return {
            "place_extraction": {
                "model": self.model or "unknown",
                "prompt_sha256": self.prompt_sha256,
                "pack": self.pack,
                "reproducible": False,
            }
        }


def _role_map(pack: RolePack) -> dict[str, set[str]]:
    """``{cue phrase (lower): {roles it may license}}`` from the pack."""
    out: dict[str, set[str]] = {}
    for r in pack.rules:
        if r.kind == "pair":
            for c in r.cues:
                out.setdefault(c, set()).add(r.roles[0])
            for j in r.join:
                out.setdefault(j, set()).add(r.roles[1])
        else:
            for c in r.cues:
                out.setdefault(c, set()).add(r.roles[0])
    return out


def _locate(text: str, fragment: str, near: int | None = None) -> tuple[int, int] | None:
    """Span of ``fragment`` in ``text`` — the occurrence nearest ``near``."""
    low, frag = text.lower(), fragment.lower()
    best: tuple[int, int] | None = None
    at = low.find(frag)
    while at != -1:
        cand = (at, at + len(fragment))
        if near is None:
            return cand
        if best is None or abs(near - cand[0]) < abs(near - best[0]):
            best = cand
        at = low.find(frag, at + 1)
    return best


def _span_tier(span_text: str) -> int:
    addr = parse_address(span_text)
    if addr is not None and (addr.components.street or addr.components.plot
                             or addr.components.po_box
                             or addr.components.postal_code):
        return 2
    if span_text.lower() in _gazetteer_index():
        return 1
    return 0


def extract_places_llm(
    text: str,
    *,
    config=None,
    complete_fn: Callable[[list[dict[str, str]]], str] | None = None,
    model: str = "",
    rules: RolePack | None = None,
) -> LLMPlaceExtraction:
    """Deprecated: use ``arche.extract_places(text, propose=...)``.

    Returns the model's verified proposals alone, without the rules' own
    mentions. ``extract_places(text, propose=fn).proposal`` is the same object.
    """
    import warnings

    warnings.warn("extract_places_llm is deprecated; use extract_places(text, propose=...), "
                  "which also keeps the rules' own mentions", DeprecationWarning, stacklevel=2)
    return _propose_places(text, config=config, complete_fn=complete_fn, model=model, rules=rules)


def _merge_proposals(ruled: list[PlaceMention], proposed: list[PlaceMention]) -> list[PlaceMention]:
    """The rules' mentions, plus what a verified proposal adds.

    A rule mention with a committed role stands, and a proposal overlapping it
    is dropped. A proposal with a verified role replaces an overlapping rule
    mention the rules left ``unknown``. A proposal overlapping nothing is added.
    """
    def overlaps(a: PlaceMention, b: PlaceMention) -> bool:
        return a.span[0] < b.span[1] and b.span[0] < a.span[1]

    out = list(ruled)
    for p in proposed:
        hit = [m for m in out if overlaps(m, p)]
        if not hit:
            out.append(p)
        elif p.role != "unknown" and all(m.role == "unknown" for m in hit):
            out = [m for m in out if m not in hit] + [p]
    out.sort(key=lambda m: m.span[0])
    return out


def _digest(messages: list[dict[str, str]]) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True).encode("utf-8")).hexdigest()


def _ask(messages: list[dict[str, str]], config, complete_fn, model: str) -> tuple[list, str]:
    """The model's JSON array, and the model's name."""
    if (config is None) == (complete_fn is None):
        raise ValueError("supply exactly one of config= or complete_fn=")
    if complete_fn is None:
        from arche.llm.providers import complete as _provider_complete

        # `providers.complete(config, messages)` — config first. This read
        # `(messages, config)`, so every `config=` call reached the provider
        # with a list where the config belonged and died on the first attribute
        # access. It survived a release because the tests only ever exercise
        # `complete_fn=`, which does not go through here at all.
        raw = _provider_complete(config, messages, array=True)
        model = model or getattr(config, "model", "")
    else:
        raw = complete_fn(messages)

    cleaned = _FENCE.sub("", raw.strip()).strip()
    try:
        proposals = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"model did not return valid JSON: {exc}") from exc
    proposals = _unwrap_list(proposals)
    if not isinstance(proposals, list):
        raise ValueError(
            f"model returned {type(proposals).__name__}, expected a JSON array"
        )
    return proposals, model


def _mention(role, frag, span, confidence, evidence,
             cue_text, cue_span, cue_phrase) -> PlaceMention:
    address = parse_address(frag)
    if address is not None:
        juris = address.country_inferred or "XX"
        juris_conf = address.country_confidence
    else:
        juris, juris_conf, _trigger = infer_jurisdiction(frag)
    return PlaceMention(
        role=role, text=frag, span=span, cue=cue_text, cue_span=cue_span, cue_rule=None,
        cue_phrase=cue_phrase, confidence=confidence, evidence=tuple(evidence), address=address,
        jurisdiction=juris, jurisdiction_confidence=juris_conf,
    )


def _propose_places(
    text: str,
    *,
    config=None,
    complete_fn: Callable[[list[dict[str, str]]], str] | None = None,
    model: str = "",
    rules: RolePack | None = None,
) -> LLMPlaceExtraction:
    """Have the caller's model propose place mentions; verify every role.

    Exactly one of ``config`` (an :class:`arche.llm.LLMConfig`) or
    ``complete_fn`` (any callable taking the messages and returning the
    model's text) must be supplied.

    Verification, per proposal: the span must be a verbatim substring of the
    source (else it is a **violation**, dropped — a hallucinated address never
    becomes a value); the role must be in the closed vocabulary (else a
    violation); and a committed role must carry a cue that (a) exists in the
    source adjacent to the span and (b) the pack maps to that role — else the
    mention is kept but **downgraded** to ``unknown``.
    """
    pack = rules or load_role_pack()
    messages = build_places_messages(pack, text)
    prompt_sha = _digest(messages)

    proposals, model = _ask(messages, config, complete_fn, model)

    role_map = _role_map(pack)
    mentions: list[PlaceMention] = []
    violations: list[str] = []
    downgrades: list[str] = []

    for i, prop in enumerate(proposals):
        if not isinstance(prop, dict) or "text" not in prop:
            violations.append(f"proposal[{i}]: not an object with 'text'")
            continue
        frag = str(prop["text"])
        role = str(prop.get("role", "unknown"))
        cue = prop.get("cue")

        if role not in _ROLES:
            violations.append(
                f"proposal[{i}]: role {role!r} is not in the closed "
                f"vocabulary {sorted(_ROLES)}"
            )
            continue
        span = _locate(text, frag)
        if span is None or text[span[0]:span[1]] != frag:
            violations.append(
                f"proposal[{i}]: span is not a verbatim substring of the "
                "source — a hallucinated address never becomes a value"
            )
            continue

        cue_span = None
        cue_text = None
        cue_phrase = None
        evidence: list[str] = [
            {2: "span:parsed", 1: "span:gazetteer",
             0: "span:model_proposed"}[_span_tier(frag)]
        ]
        verified = False
        if role != "unknown":
            reason = None
            if not cue:
                reason = "no cue offered"
            else:
                located = _locate(text, str(cue), near=span[0])
                if located is None:
                    reason = f"cue {cue!r} not found in source"
                else:
                    gap = text[located[1]:span[0]]
                    inside = span[0] <= located[0] < span[1]
                    adjacent = (
                        located[1] <= span[0] and len(gap) <= pack.max_gap
                        and not _BOUNDARY_RE.search(gap)
                    )
                    allowed = role_map.get(str(cue).lower().strip(), set())
                    if not (adjacent or inside):
                        reason = f"cue {cue!r} is not adjacent to the span"
                    elif role not in allowed:
                        reason = (
                            f"pack maps cue {cue!r} to {sorted(allowed) or 'nothing'}, "
                            f"not {role!r}"
                        )
                    elif role in ("origin", "destination", "via") and _STATUS_RE.search(
                            _clause_of(text, min(located[0], span[0]), span[1])):
                        reason = "the trip is not going ahead (status word in its clause)"
                    else:
                        cue_span, cue_text = located, text[located[0]:located[1]]
                        cue_phrase = str(cue).lower().strip()
                        verified = True
            if not verified:
                downgrades.append(
                    f"proposal[{i}] ({frag[:32]!r}): role {role!r} downgraded "
                    f"to unknown — {reason}"
                )
                role = "unknown"
                evidence.append("cue:unverified")
            else:
                evidence.append("cue:model_proposed_verified")

        tier = _span_tier(frag)
        confidence = _CONFIDENCE[(2 if verified else 0, tier)]
        mentions.append(_mention(role, frag, span, confidence, evidence,
                                 cue_text, cue_span, cue_phrase))

    mentions.sort(key=lambda m: m.span[0])
    return LLMPlaceExtraction(
        mentions=mentions, violations=violations, downgrades=downgrades,
        model=model, prompt_sha256=prompt_sha, pack=pack.pin,
    )


# ---------------------------------------------------------------------------
# The reader: the model decides, the code checks that its words are in the text
# ---------------------------------------------------------------------------

_READER_PROMPT = """You read one short text and say what part each place in it plays in a movement of people or things.

List every place: towns, areas, addresses, named sites, and a described spot when it is all that is given ("the blue
gate after the market"). One address is one place: take the whole phrase, without "to", "from" or "the".
Leave out a landmark that only helps to find another place in the text ("opposite the mosque"), and leave out the
thing being located (in "the clinic is at Obodo Road", only "Obodo Road" is a place).

role, one of:
- origin: where it comes from, starts, or is picked up. A vehicle sent to collect someone or something: the pickup point
  is the origin, even in "send a taxi to ...".
- destination: where it goes: a delivery, a drop, a meeting point, where it returns to. There may be several.
- via: passed through, changed at, or a short stop on the way.
- location: where something is or happens, and nothing moves to or from there.
- none: only named: a road name, team name, price, or someone's background.

status, one of:
- going: the move happened, is happening, is arranged, or is asked for, however politely
  ("can you bring it to ...", "we would be glad if the van could come to ...").
- not_going: cancelled, refused, forbidden, only possible or being thought about ("might", "if",
  "nothing booked yet"), a past habit ("used to"), a question for
  information ("do you deliver to ...?"), or a place that was set out for and never reached.
Use going for location and none.

Read the whole text before deciding. A delivery note, a list of drops, or directions to a rider imply a move even when
no verb says so. If you were the driver: where do you collect, where do you go, what do you ignore?

because: the few words in the text that decided it, copied exactly. They may be the place's own words.

Answer with a JSON array only, one object per place, in text order:
[{"text": "<copied exactly>", "role": "...", "status": "...", "because": "<copied exactly>"}]
No places: []

Example. Text: "Collect 4 drums at Temanu depot, change truck in Obodo, Kanyiri by 5. Ashgrove run is off."
[{"text": "Temanu depot", "role": "origin", "status": "going", "because": "Collect"},
 {"text": "Obodo", "role": "via", "status": "going", "because": "change truck in"},
 {"text": "Kanyiri", "role": "destination", "status": "going", "because": "by 5"},
 {"text": "Ashgrove", "role": "destination", "status": "not_going", "because": "is off"}]"""  # noqa: E501

_READER_ROLES = frozenset({"origin", "destination", "via", "location", "none"})
_MOVEMENT = frozenset({"origin", "destination", "via"})


def build_reader_messages(text: str) -> list[dict[str, str]]:
    """The messages ``extract_places(text, read=...)`` sends.

    Parameters
    ----------
    text : str
        The text to read. It goes in the user message, unchanged.

    Returns
    -------
    list of dict
        A system message with the instructions, then the user message.

    Examples
    --------
    >>> from arche.llm import build_reader_messages
    >>> [m["role"] for m in build_reader_messages("Collect at Temanu depot.")]
    ['system', 'user']
    """
    return [{"role": "system", "content": _READER_PROMPT},
            {"role": "user", "content": f"Text:\n{text}"}]


def _stands(text: str, words: str) -> list[tuple[int, int]]:
    """Every span where ``words`` stands in ``text`` as whole words, exactly as written."""
    if not words.strip():
        return []
    left = r"(?<!\w)" if words[0].isalnum() else ""
    right = r"(?!\w)" if words[-1].isalnum() else ""
    return [m.span() for m in re.finditer(left + re.escape(words) + right, text)]


def _read_places(
    text: str,
    *,
    config=None,
    complete_fn: Callable[[list[dict[str, str]]], str] | None = None,
    model: str = "",
) -> LLMPlaceExtraction:
    """Have the caller's model read the whole text and decide each place's role.

    The cue pack is not consulted. What is checked: a place that is not in the
    text word for word, or that overlaps one already taken, is dropped (a
    **violation**); a role whose deciding words are not in the text, and an
    origin, destination or via on a trip the model does not call ``going``, are
    **downgraded** to ``unknown``. No check adds a role.
    """
    messages = build_reader_messages(text)
    answers, model = _ask(messages, config, complete_fn, model)
    mentions: list[PlaceMention] = []
    violations: list[str] = []
    downgrades: list[str] = []
    at = 0
    for i, ans in enumerate(answers):
        if not isinstance(ans, dict) or not isinstance(ans.get("text"), str):
            violations.append(f"answer[{i}]: not an object with 'text'")
            continue
        frag, role = ans["text"], ans.get("role")
        if not isinstance(role, str) or role not in _READER_ROLES:
            violations.append(f"answer[{i}]: role {role!r} is not one of {sorted(_READER_ROLES)}")
            continue
        stands = _stands(text, frag)
        if not stands:
            violations.append(f"answer[{i}]: the place is not in the text word for word")
            continue
        span = next((x for x in stands if x[0] >= at), stands[0])
        if any(span[0] < m.span[1] and m.span[0] < span[1] for m in mentions):
            violations.append(f"answer[{i}]: overlaps a place already read")
            continue
        at = span[1]

        tier = _span_tier(frag)
        evidence = [{2: "span:parsed", 1: "span:gazetteer", 0: "span:model_proposed"}[tier]]
        because = ans.get("because")
        cues = _stands(text, because) if isinstance(because, str) else []
        cue_span = None
        reason = None
        if role == "none":
            evidence.append("role:named_only")
        elif not cues:
            reason, mark = "its deciding words are not in the text", "cue:unverified"
        elif role in _MOVEMENT and ans.get("status") != "going":
            reason, mark = "the trip is not going ahead", "status:not_going"
        else:
            cue_span = min(cues, key=lambda c: abs(c[0] - span[0]))
            evidence.append("cue:model_read")
        if reason:
            downgrades.append(f"answer[{i}] ({frag[:32]!r}): role {role!r} downgraded "
                              f"to unknown — {reason}")
            evidence.append(mark)
        # cue_phrase stays None: the deciding words are free text and may be the
        # address itself, and to_dict() prints cue_phrase without reveal=True.
        mentions.append(_mention(
            role if cue_span else "unknown", frag, span,
            _CONFIDENCE[(1 if cue_span else 0, tier)], evidence,
            text[cue_span[0]:cue_span[1]] if cue_span else None, cue_span, None))

    mentions.sort(key=lambda m: m.span[0])
    return LLMPlaceExtraction(mentions=mentions, violations=violations, downgrades=downgrades,
                              model=model, prompt_sha256=_digest(messages))


__all__ = ["LLMPlaceExtraction", "build_places_messages", "build_reader_messages",
           "extract_places_llm"]
