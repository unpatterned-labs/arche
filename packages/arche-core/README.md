# arche

[![PyPI](https://img.shields.io/pypi/v/arche-core)](https://pypi.org/project/arche-core/)
[![Python](https://img.shields.io/pypi/pyversions/arche-core)](https://pypi.org/project/arche-core/)
[![Licence](https://img.shields.io/badge/licence-Apache--2.0-blue)](https://github.com/unpatterned-labs/arche/blob/main/LICENSE)

**arche turns messy documents and records into data you can trust: linked, protected and explained.**

- **Linked.** Records about the same person, place or organisation sit in different systems, spelled differently. arche decides which
  are the same, and says *review* when it cannot tell.
- **Protected.** Those records are full of personal data. arche finds it, tells a person's details from an organisation's, and masks
  what the country's policy pack says to mask, citing the section of the law behind each one.
- **Explained.** Every decision has an id. Keep it in a ledger to look it up, explain it and replay it.

It runs on your own machine. A language model or an identity graph helps only if you switch it on.

![How arche works: documents and records are read, personal data is found and masked, records are linked and checked against your identity graph, unsure cases go to a person, and every decision is recorded.](https://raw.githubusercontent.com/unpatterned-labs/arche/main/docs-site/docs/assets/arche-how-it-works.png)

```bash
pip install arche-core
```

## Mask personal data

```python
from arche import deidentify

note = "Patient Amina Bello (NIN 12345678901) called from 0803 000 0412. Send the bill to accounts@lagosclinic.example."
safe = deidentify(note, jurisdiction="NG", backend="basic", method="mask")
print(safe.text)
```

```text
Patient [NAME] [NAME] (NIN [NIN]) called from [PHONE]. Send the bill to accounts@lagosclinic.example.
```

The clinic's shared mailbox stays: it is an organisation's, not a person's. On 200 invented texts from six countries, arche with its
small local model hid [92.5% of personal details](https://unpatterned-labs.github.io/arche/reference/benchmarks/#pii-set-2), against
[58.4% for Presidio](https://unpatterned-labs.github.io/arche/reference/benchmarks/#pii-set-2).

## Decide whether two records are the same

```python
from arche import compare

a = {"name": "Amina Bello Yusuf", "phone": "0803 000 0412", "date_of_birth": "1986-03-14"}
b = {"name": "Aminat Bello-Yusuf", "phone": "0803 000 0412", "date_of_birth": "1986-03-14"}
receipt = compare(a, b, entity="person")
print(receipt.identity, receipt.action)
print(receipt.explanation)
```

```text
same_entity merge
phone match; name similarity 97%; DOB match
```

Three answers, not two: `same_entity`, `review` or `different`. `reconcile` does the same for two lists, `dedupe` for one, `find` for one
record against many, and `resolve_documents` for a folder of PDFs.

## Link sensitive records without pooling them

Each organisation runs arche where its records are, and answers a request with a decision, never the record:

```python
from arche import find

register = [{"id": "hi-1042", "name": "Amina Bello Yusuf", "phone": "0803 000 0412"},
            {"id": "hi-2210", "name": "Amina Yusuf", "phone": "0805 000 0981"}]
found = find({"name": "Aminat Bello-Yusuf", "phone": "0803 000 0412"}, register, entity="person")
print(found["verdict"])
```

```text
found
```

See [linking sensitive records](https://unpatterned-labs.github.io/arche/how-it-works/linking-sensitive-records/) for signed answers,
what stays on your machines and what is not built yet.

## Optional help

- **A language model as judge** (`judge="ollama/qwen2.5:7b-instruct"`) decides whose a detail is. With a local model on the same machine,
  nothing leaves it; any other provider is sent the text.
- **A model for unclear matches** (`ask=`) settles what arche left in review, and **an identity graph** (`graph=`: Neo4j, Ladybug, RDF,
  DuckDB or a file) checks each match: a name another company used to have goes to a person. Shown to a model, graph facts cut wrong
  matches [from 88 to 43](https://unpatterned-labs.github.io/arche/reference/benchmarks/#graph-facts).

## What is measured

Every claim links to its result on the [benchmarks page](https://unpatterned-labs.github.io/arche/reference/benchmarks/), scored once on
data the method was not built on, against pass marks written down first; the results that went against arche are there too.
[arche and other tools](https://unpatterned-labs.github.io/arche/reference/compared/) puts it beside GLiNER, Presidio, libpostal, Pelias
and Splink.

## Install

```bash
pip install arche-core                  # rules only: no models, no network
pip install "arche-core[detect2]"       # adds the local personal-data model (GLiNER2-PII)
pip install "arche-core[doc]"           # PDF, Word and scanned documents
pip install "arche-core[ledger]"        # keep decisions in a DuckDB file to explain and replay them
pip install "arche-core[llm]"           # model providers for judge= and ask=
```

> [!WARNING]
> arche is before 1.0: its interface may change between minor releases. Its policy packs are written and checked by us, and some are
> early drafts. Do your own legal, privacy and security review before using it on real personal data.

## Learn more

| | |
|---|---|
| [Five minutes](https://unpatterned-labs.github.io/arche/get-started/five-minutes/) | three commands, no data of your own |
| [How it works](https://unpatterned-labs.github.io/arche/how-it-works/) | the decision, the evidence, the statutes, the graph |
| [Roadmap](https://github.com/unpatterned-labs/arche/blob/main/ROADMAP.md) | what comes next, and what 1.0 means |
| [For agents](https://unpatterned-labs.github.io/arche/llms.txt) | rules and examples for language models writing code against arche |

## Contributing

Corrections to names, identifiers, address habits and statute packs are the most valuable contributions. See
[CONTRIBUTING.md](https://github.com/unpatterned-labs/arche/blob/main/CONTRIBUTING.md).

## Licence

Apache-2.0. Datasets carry their own licences, recorded beside them. To cite arche, see
[CITATION.cff](https://github.com/unpatterned-labs/arche/blob/main/CITATION.cff).
