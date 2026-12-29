# arche and other tools

By the end of this page you know what arche does that other open tools do not, where another tool is the better choice, and which of
these comparisons were measured. Every number links to its result on [Benchmarks](benchmarks.md), where the set-up and limits are.

```sh
uv run python data/scripts/benchmark_pii_set2.py --gliner-alone --presidio   # arche, GLiNER2-PII alone and Presidio, on the published set
```

## What each tool is for

| Tool | What it does | Use it when | Where arche differs |
|---|---|---|---|
| [GLiNER2-PII](https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi) | A small model that finds personal data in text | You want spans and will apply your own rules | arche runs it as one proposer among checked rules, decides whose each detail is, and applies a country's policy pack |
| [Presidio](https://microsoft.github.io/presidio/) | Finds and masks personal data with recognisers and spaCy | Mostly English text, a mature plug-in ecosystem | arche covers African identifiers, names and languages, and cites the section of the law behind each mask |
| [libpostal](https://github.com/openvenues/libpostal) | Parses addresses into parts, trained on OpenStreetMap | Addresses in countries well covered by OpenStreetMap | arche reads landmarks and directions ("the blue gate after the church") and African addresses |
| [Pelias](https://pelias.io) | A geocoder: turns an address into coordinates, using its own parser and libpostal | You need coordinates from a global map | arche does not geocode; it parses and resolves a place against your own list of places |
| [Splink](https://moj-analytical-services.github.io/splink/) | Probabilistic record linkage at scale, weights estimated from the data | Large batches where estimating weights pays | arche gives a decision with "review", a record and evidence; it can use Splink underneath |
| [Zingg](https://www.zingg.ai), [dedupe](https://github.com/dedupeio/dedupe) | Record linkage that learns from labelled pairs | You can label pairs and want a model trained on them | arche works without training pairs and keeps a record of each decision; not measured against these |
| A language model with search | Finds candidates by search and asks a model which one | Quick results on a few records | arche adds masking first, a record of each decision, review, and the identity graph's checks |

## Measured side by side

**Personal data.** On 200 invented texts, arche with GLiNER2-PII hid
[92.5% of personal details and masked 7.7% of look-alikes](benchmarks.md#pii-set-2). GLiNER2-PII alone, on the same texts:
[81.9% and 29.8%](benchmarks.md#pii-set-2). Presidio with its default English model:
[58.4% and 19.5%](benchmarks.md#pii-set-2). A cloud model, Claude Haiku 5.5, did best:
[96.7% and 2.9%](benchmarks.md#pii-set-2), with the text sent to its provider.

**What arche adds to GLiNER.** Each alone finds about four in five personal details, and they miss different ones. Together they find
more than either, and arche's checks and its whose-is-it rules cut wrong masking by three quarters.

**Addresses.** On Nigerian, Kenyan and Ghanaian addresses, every field right:
[arche 52%, libpostal 16%, the Pelias parser 15%](benchmarks.md#addresses). On UK, US, Australian and South African addresses:
[arche 72%, libpostal 73%, the Pelias parser 40%](benchmarks.md#addresses).

**Matching.** Against exact matching, then search, then a language model, arche with the same model
[won none of three lists](benchmarks.md#head-to-head). Against Splink, it loses four of the five datasets on the Benchmarks page. What
arche brings to matching is the record, review and the graph: shown to a model, graph facts cut wrong matches
[from 88 to 43](benchmarks.md#graph-facts).

## Not measured

Zingg and dedupe, Pelias as a geocoder, and any commercial tool. If you run one of them on a set here, we will add the result.
