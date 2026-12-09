# arche in action

A short book that follows one invented medical-supply distributor, Tamu Cold Chain, through its
data: masking personal data, reading places and times in delivery messages, matching suppliers
to a register, collapsing a clinic list, the organisation encoder, and keeping decisions in a
ledger. All names, addresses, phones and emails in `data/` are invented.

Render it with [Quarto](https://quarto.org) and Jupyter:

```bash
pip install arche-core jupyter
quarto render examples/arche-book
```

The HTML lands in `examples/arche-book/_book/`. Every chapter except one download cell runs
offline, and `packages/arche-core/tests/test_book_examples.py` runs each chapter as part of the
test suite.
