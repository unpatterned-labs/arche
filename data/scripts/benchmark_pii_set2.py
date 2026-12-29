#!/usr/bin/env python
"""PII set 2 (public edition): what each masker hides, and what it masks by mistake.

    uv run python data/scripts/benchmark_pii_set2.py                     arche rules, and arche with GLiNER2-PII
    uv run python data/scripts/benchmark_pii_set2.py --presidio          also Presidio (needs presidio-analyzer and en_core_web_lg)
    uv run python data/scripts/benchmark_pii_set2.py --judge ollama/qwen2.5:7b-instruct    also arche with a local model as judge

The set: 200 invented texts from six countries, written from a brief, with every personal detail and its look-alikes marked.
See data/er_bench/pii_set2/README.md. Counts only; no text is printed.

* hidden: every letter and digit of a `mask` item is inside a span the text's statute pack acts on (mask, drop, tokenize, generalize).
* look-alike masked: a span touches a `not` item and no personal item. The dead and company accounts are reported apart.
"""
from __future__ import annotations

import argparse
import json
import random
import warnings
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "er_bench" / "pii_set2"
ACTS = {"mask", "drop", "tokenize", "generalize"}
warnings.simplefilter("ignore")


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()]


def place(text: str, words: str, n: int) -> tuple[int, int]:
    at = -1
    for _ in range(max(1, n)):
        at = text.index(words, at + 1)
    return at, at + len(words)


def arche_arm(backend: str, judge=None):
    from arche import deidentify

    def run(t: dict) -> list[tuple[int, int]]:
        r = deidentify(t["text"], jurisdiction=t["country"].upper(), backend=backend, judge=judge)
        return [tuple(o.span) for o in r.outcomes if str(o.action).lower() in ACTS]
    return run


def gliner_alone_arm():
    """GLiNER2-PII on its own: every span for arche's 18 labels at 0.5 is masked. See gliner_alone_setup.json."""
    from arche.detect._gliner2 import propose
    from arche.detect.model import LABELS_ASKED
    setup = json.loads((HERE / "gliner_alone_setup.json").read_text())
    return lambda t: [(s.start, s.end) for s in propose(t["text"], list(LABELS_ASKED), model=setup["model"],
                                                       threshold=setup["threshold"], runtime="torch")]


def presidio_arm():
    from presidio_analyzer import AnalyzerEngine
    engine = AnalyzerEngine()  # its default English model, en_core_web_lg
    return lambda t: [(r.start, r.end) for r in engine.analyze(t["text"], language="en")
                      if r.entity_type != "DATE_TIME" and r.score >= .35]


def measure(texts: list[dict], items: list[dict], run) -> dict:
    by = defaultdict(list)
    for a in items:
        by[a["id"]].append(a)
    c, per = Counter(), []
    for t in texts:
        spans = run(t)
        on = {i for s, e in spans for i in range(s, e)}
        its = [(place(t["text"], a["words"], int(a["n"])), a) for a in by[t["id"]]]
        personal = [p for p, a in its if a["group"] != "not"]
        mine = Counter()
        for (s, e), a in its:
            if a["group"] == "mask":
                chars = [i for i in range(s, e) if t["text"][i].isalnum()]
                got = sum(i in on for i in chars)
                mine["hidden" if got == len(chars) else "partly" if got else "leaked"] += 1
            elif a["group"] == "not":
                hit = any(s < y and x < e and not any(x < q and p < y for p, q in personal) for x, y in spans)
                k = "dead" if a.get("deceased") else "company account" if a["category"] == "company_account" else "look-alike"
                mine[f"{k} {'masked' if hit else 'left'}"] += 1
        c.update(mine)
        per.append(mine)
    n, m = c["hidden"] + c["partly"] + c["leaked"], c["look-alike masked"] + c["look-alike left"]

    def ci(f) -> list[float]:
        rnd, v = random.Random(0), []
        for _ in range(2000):
            z = Counter()
            for x in rnd.choices(per, k=len(per)):
                z.update(x)
            v.append(f(z))
        v.sort()
        return [round(v[49], 4), round(v[1949], 4)]
    return {"mask_items": n, "hidden": round(c["hidden"] / n, 4),
            "hidden_95": ci(lambda z: z["hidden"] / max(1, z["hidden"] + z["partly"] + z["leaked"])),
            "partly": c["partly"], "leaked": c["leaked"], "look_alikes": m, "false_alarms": round(c["look-alike masked"] / m, 4),
            "false_alarms_95": ci(lambda z: z["look-alike masked"] / max(1, z["look-alike masked"] + z["look-alike left"])),
            "dead": [c["dead masked"], c["dead masked"] + c["dead left"]],
            "company_account": [c["company account masked"], c["company account masked"] + c["company account left"]]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--presidio", action="store_true")
    ap.add_argument("--gliner-alone", action="store_true", help="GLiNER2-PII on its own, as gliner_alone_setup.json says")
    ap.add_argument("--texts", default=None, help="another copy of the set with the same layout (texts.jsonl, truth.jsonl)")
    ap.add_argument("--judge", default=None, help="a model as PROVIDER/MODEL; any provider but a local Ollama is sent the texts")
    args = ap.parse_args()
    src = Path(args.texts) if args.texts else HERE
    texts, items = jl(src / "texts.jsonl"), jl(src / "truth.jsonl")
    arms = {"arche, rules only": arche_arm("basic"), "arche, rules + GLiNER2-PII": arche_arm("gliner2-pii")}
    if args.judge:
        from arche.llm import as_config
        arms[f"arche + {args.judge} as judge"] = arche_arm("gliner2-pii", as_config(args.judge, timeout=300))
    if args.gliner_alone:
        arms["GLiNER2-PII alone"] = gliner_alone_arm()
    if args.presidio:
        arms["Presidio"] = presidio_arm()
    for name, run in arms.items():
        r = measure(texts, items, run)
        print(f"{name:38} hidden {r['hidden']:.1%} {r['hidden_95']}  look-alikes masked {r['false_alarms']:.1%} {r['false_alarms_95']}")


if __name__ == "__main__":
    main()
