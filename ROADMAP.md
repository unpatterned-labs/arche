# Roadmap

Where arche is going, in order. Each step ships only when its result, scored once on data it was not built on, meets the mark set
beforehand. A step that misses is recorded on the [benchmarks page](https://unpatterned-labs.github.io/arche/reference/benchmarks/) and
not shipped.

## Now: 0.15

Read, find, protect, link and record, on your own machine. A language model can judge whose a detail is (`judge=`) and settle unclear
matches (`ask=`), and an identity graph can check a match after it is made (`graph=`). All three are off by default.

## Next

1. **arche's own models.** A personal-data model and an address model, fine-tuned on invented texts labelled by a local model and
   checked by people. Each must beat arche 0.15 on a new held-out set to ship.
2. **Is a masked text safe to release?** Find the clues that remain (job, town, age, health), estimate whether they still point to
   one person, make the most specific vaguer, and report the share of texts still at risk.
3. **Realistic replacement.** Natural fake names and numbers instead of `[NAME]`, so a masked text stays readable.
4. **The graph learns.** A person's "same" or "not the same" in a review becomes a fact in the identity graph; groups of three or more
   records that disagree go to a person; a vector index proposes candidates at scale.
5. **Linking between organisations.** A standard way for one organisation to ask another "is this person yours?" and get back a signed
   decision, never the record.
6. **One review screen** for masking and matching, and an offline bundle (container and models) for a laptop or a ministry server.

## 1.0

A stable core of five verbs (read, find, protect, link, record) that does not break between 1.x releases, and a published benchmark
suite anyone can rerun on their own data. Not in 1.0's promise: images, audio and video.
