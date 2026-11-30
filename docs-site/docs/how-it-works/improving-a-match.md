# How arche improves a match

A match passes through four steps. Each step can lose a true pair or let a false one through, and no later step can
recover a pair an earlier step lost. For each step this page shows what arche does today, what it is compared
against, and where it stands. Every number here was written down as a test before it was run, and the tests that
failed are listed with the ones that passed.

```text
prepare the fields  ->  find candidates  ->  decide  ->  settle the review band
   (rules)               (blocking, and        (rules,       (a person, or a
                          an encoder)           weights)      cross-encoder decider)
```

## 1. Prepare the fields

The comparators can only compare what was read into the right field. Two of the readers are new and still early:
place roles, which read a landmark address and the origin and destination of a move, and time, which reads what a
time expression means.

```python
from datetime import datetime

from arche.addr.request import spatial_mentions
from arche.time import extract_times

for m in spatial_mentions("Send it from the depot on Awolowo Way "
                          "to the blue gate behind Elim Pharmacy, Kanyiri."):
    print(m.action_role, "|", m.target_text, "|", m.relation_kind, m.reference_text,
          m.reference_qualifier, m.access_hint)

anchor = datetime(2026, 11, 27, 10, 0)    # the day the text was written, a Friday
for text in ["The clinic reopens next Monday and closes for good on 31 March.",
             "Tutaonana saa mbili asubuhi kesho."]:
    for m in extract_times(text, anchor=anchor):
        print(m.text, "|", m.type, m.value)
```

```text
origin | the depot on Awolowo Way | None None None None
destination | the blue gate behind Elim Pharmacy, Kanyiri | behind Elim Pharmacy Kanyiri blue gate
next Monday | date 2026-11-30
31 March. | date 2027-03-31
saa mbili asubuhi kesho | datetime 2026-11-28T08:00
```

The destination is a relation (`behind`), a landmark, an area and an access hint: an address a matcher can compare
even though it has no street number. `saa mbili asubuhi` is Swahili clock time, 08:00. A relative expression is never
resolved without the anchor.

| Part | Baseline | Where it stands |
|---|---|---|
| Name standardisation (`&` and AND, P.L.C. and PLC; [Preparing values](preparing-values.md)) | the raw text | on in every organisation, site and legal-entity pack since 0.12.0 |
| Address parsing, Nigeria, Kenya and Ghana ([Places and roles](places.md)) | libpostal, pelias | every field right on 52% of 250 hand-labelled addresses, against 16% and 15%; ahead in each country. The labels are not published |
| Place roles | none | **not yet scored** on held-out text. Pass marks set: at least 90% of origins and destinations with the right role, at most 2% given the opposite role, and a cancelled or habitual move ("we used to go to Temanu") never a confident destination. Today that last one fails: Temanu comes back as a destination |
| Time (`arche.time`, experimental; [Time in text](time.md)) | none | version 1, scored once on a sealed set of 200 texts: 86% of expressions found and 75% resolved exactly, against pass marks of 90%; Swahili clock time 9 of 9; some evening times read as morning ("tonight at 8"). The next version's rules, on the separate development set only: 96% found, 91% resolved exactly, deadlines 86% against a mark of 95%, no evening read as morning. **Not yet scored on held-out text, so not yet ready to rely on** |

## 2. Find candidates

A pair that is never proposed is never compared. arche's own blocking proposes pairs that share a name word, an id
or a location. The comparison below is a supplier list against a register; the names are invented.

```python
from arche.resolve import reconcile

suppliers = [{"id": "s1", "name": "Brindle Foods Ltd", "address": "4 Mill Lane, Leeds LS1 4AB"},
             {"id": "s2", "name": "Kettle Lane Dairy", "address": "2 Kettle Lane, York YO1 6AB"}]
register = [{"id": "c1", "name": "BRINDLE FOODS LIMITED", "address": "4 Mill Lane, Leeds LS1 4AB"},
            {"id": "c2", "name": "KETTLE LANE CREAMERY LIMITED", "address": "2 Kettle Lane, York YO1 6AB"},
            {"id": "c3", "name": "HARROW PARK BAKERY LTD", "address": "9 High St, York YO1 7AA"}]

result = reconcile(suppliers, register, entity="legal_entity")
for e in result["matches"]:
    print(e["a_id"], e["b_id"], e["decision"], e["score"])
```

```text
s1 c1 match 1.0
s2 c2 review 0.7724
```

When the same company is written with no word in common (a previous name, a name in another language), blocking
cannot propose the pair. The organisation encoder adds its nearest names to what blocking found:

<!-- docs-test: skip -->
```python
from arche.retrieval import TextEncoder

encoder = TextEncoder.from_pretrained("arche-embed-org-118m-v1")   # downloads once, weights checked
result = reconcile(suppliers, register, entity="legal_entity", retrieve=encoder, retrieve_k=10)
```

| Retriever | Recall@10 outside Africa | Recall@10, African names | When the names share no word, outside Africa |
|---|---|---|---|
| Character TF-IDF (`CharNgramIndex`), the classical baseline | 0.675 | 0.631 | 0.139 |
| The base model, not tuned | 0.699 | 0.622 | 0.299 |
| `arche-embed-org-118m-v1` | **0.775** | **0.702** | **0.467** |

Other names of one legal entity from the GLEIF LEI register, names the model never saw; recall@10 is the share whose
organisation is among the first 10 candidates. The African test names had been used by two earlier models, so that
column is optimistic. On UK companies' previous and trading names that an exact lookup cannot link, recall@10 is
0.420 with the encoder against 0.395 with TF-IDF and 0.386 with word blocking (+2.6 points [+1.7, +3.5], the pass mark
set beforehand was +2). See [Find organisations by another name](../guides/find-by-another-name.md).

## 3. Decide

The engine reads every proposed pair and calls it match, review or different. In the example above, `Kettle Lane
Dairy` and `KETTLE LANE CREAMERY LIMITED` share an address and two words, and differ in the word that tells two
businesses apart, so the pair is held for a person rather than merged.

| Engine | Baseline | Where it stands |
|---|---|---|
| arche's own: comparators, Fellegi-Sunter weights fixed per pack, refutations, a distinctiveness gate | Splink, with weights estimated by EM ([Backends](backends.md)) | UK care providers against Companies House: 98.2% linked at 99.70% precision (exact names first, then the engine) |

**Where it is weak:** a company that has changed its name. The engine decides on how alike the names are, and a
changed name is not alike, so an encoder's extra candidates rarely become matches. On UK companies' previous and
trading names, the engine correctly linked 6% of what an exact lookup of previous names missed, and 57% of the links
it made on its own were wrong. Those pairs belong in review. What would decide them is evidence a name cannot carry:
the registered address, the name history, and relationships such as one company owning another.

## 4. Settle the review band

| Decider | Baseline | Where it stands |
|---|---|---|
| A person in arche Studio | the person reviews every held pair | planted wrong pairs and seconds per pair are reported with every export, so a hurried review shows |
| A cross-encoder decider (`PairDecider`) | the person | for Nigerian health facilities only, not yet published: passes in seven states. Larger backbones (e5-base, mDeBERTa, AfroXLMR, e5-large) did no better than e5-small; the limit was the inputs |
| A cross-encoder decider for organisations | the person | **not built yet**. It would read the address, the name history and ownership, not two names alone |

## What a gain at one step does to the whole

Gains at one step are capped by the next. On UK care providers, the encoder lifts the engine's own recall by 1.35
points, but an exact pass already links 97.3% of them, so end to end the gain is +0.10 points: real, at unchanged
precision, and below the +0.3 set for it. The encoder earns its place on lists where names really differ, and its
candidates become matches only as far as steps 3 and 4 can confirm them.
