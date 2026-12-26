# PII set 2 (public edition)

200 short texts of the kind organisations hold or receive, from Nigeria, Kenya, Ghana, South Africa, the UK and the US: KYC notes,
clinic notes, HR records, chats, support tickets, delivery notes, police and court notes, school records, pasted CSV rows and filled
forms. Mostly English, with Nigerian Pidgin, Swahili and Sheng, Afrikaans, isiZulu and mixed text. **Every person, number, address and
event is invented.**

Every personal detail and every look-alike is marked, in one of three groups:

| Group | Meaning | Items |
|---|---|---|
| `mask` | identifies or reaches a person: a name, a personal phone or email, a home address, an ID or account number | 519 |
| `context` | about a person but does not identify them alone: a town, an age, a job, a health fact | 372 |
| `not` | looks personal but is not: a company's number or shared mailbox, a place that is only a place, someone who has died | 463 |

`truth.jsonl` has one line per item: `id`, `words` (as written), `n` (which occurrence), `group`, `category`, `sensitive`, `deceased`
and `note`.

## How it was made

1. A writer (a language model) wrote the texts and marked the items from a brief that defines the three groups. It saw nothing of
   arche's code, tests or other data.
2. A second reader (a different model) marked the same texts blind. They differed on 85 items in 61 texts.
3. Three judges (three further models) settled each difference without seeing either answer.
4. The maintainer sorted 15 items drawn at random, blind. 14 of 15 agreed with the settled answer; the mark was 13.
5. The answer key was sealed, the pass marks were written down (`preregistration.json`), and every method was scored once
   (`result_sealed.json`).

## Why this is a public edition

The writer invented phone, ID, account and card numbers, and some of them could belong to real people. Before publishing, every
number that could reach or identify a person was replaced: UK and US phone numbers moved into the ranges reserved for fiction, IP
addresses into the ranges reserved for documentation, card numbers onto a test prefix, and other numbers drawn afresh in the same
format, with published check digits (card and IMEI checksums, the NHS check, the IBAN check, the South African ID rule) made valid
again. Where a country has no range reserved for fiction, phone numbers keep the operator prefix and a subscriber number of zeros and a
serial. Company numbers, amounts, dates and order numbers were kept. One item's occurrence number was corrected where the replacement
removed a duplicate.

Every method was scored again on this edition (`result_public.json`). The sealed run stands as the result; the public edition is what
you can rerun.

| Method | Sealed run: hidden / look-alikes masked | Public edition |
|---|---|---|
| arche, rules only | 81.7% / 4.8% | 80.2% / 4.8% |
| arche, rules + GLiNER2-PII | 92.5% / 7.7% | 92.5% / 7.4% |
| arche + Qwen2.5 7B as judge, local (decided the test) | 93.3% / 4.8% | 94.0% / 5.1% |
| Presidio, default English model | 58.4% / 19.5% | 58.2% / 19.5% |
| Claude Haiku 5.5 (text sent to the provider) | 96.7% / 2.9% | 95.6% / 2.6% |

"Hidden" counts a `mask` item only when every letter and digit of it is masked. "Look-alikes masked" counts `not` items touched by a
mask that touches no personal item; the dead and company accounts are reported apart.

## Run it

```sh
uv run python data/scripts/benchmark_pii_set2.py
uv run python data/scripts/benchmark_pii_set2.py --presidio
uv run python data/scripts/benchmark_pii_set2.py --judge ollama/qwen2.5:7b-instruct
```

## Limits

- Invented, short texts. Not evidence about real records or long documents.
- The texts were written by a language model; real messages are messier in ways a model may not imitate.
- The truth was settled by models and checked by one person on 15 items. It can be wrong.
- The set has now been scored and published; it is no longer a held-out test for arche. New results need new sets.

If a number in this set belongs to you or someone you know, open an issue and it will be replaced.
