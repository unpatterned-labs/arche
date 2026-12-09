# API reference

Every public function and class, generated from its docstring: the signature, each parameter, what comes back, what it raises, and examples that run as tests. For which name answers which question, start with the [Python API](../python-api.md) overview; this section is the detail behind it.

| Module | What it holds |
|---|---|
| [`arche`](arche.md) | the verbs: compare, reconcile, dedupe, find, deidentify, detect_pii, extract_places, attach, and what they return |
| [`arche.time`](time.md) | time expressions in text |
| [`arche.addr`](addr.md) | addresses, places and their roles |
| [`arche.retrieval`](retrieval.md) | the organisation encoder, the models arche publishes, candidate indexes |
| [`arche.resolve`](resolve.md) | the comparator helpers, for writing your own comparator |
| [`arche.llm`](llm.md) | language models as proposers: configuration, declared extraction, the place and time hooks |
| [`arche.sign`](sign.md) | keys, signatures and signed documents |
| [`arche.attest`](attest.md) | signed answers |

Names written before the docstring standard are being brought up to it; until then some entries are shorter than others. Anything importable but not listed here is internal.
