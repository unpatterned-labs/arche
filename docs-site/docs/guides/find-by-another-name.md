# Find organisations by another name

At the end of this page you can load arche's organisation encoder by name, add its candidates to a reconciliation, and read which model proposed each pair from the receipt.

A company on your list may appear on a register under a different name: a previous name, a trading name, a transliteration, or its name in another language. When the two names share no word, arche's own blocking never puts them side by side, so no comparator ever sees the pair. The encoder fixes that one step. It proposes candidates. It does not decide.

```sh
pip install "arche-core[detect2]"     # torch and transformers
```

## Load the model

<!-- docs-test: skip -->
```python
from arche.retrieval import TextEncoder

encoder = TextEncoder.from_pretrained("arche-embed-org-118m-v1")
```

`from_pretrained` looks for the files in `ARCHE_MODEL_DIR/arche-embed-org-118m-v1`, then in `~/.cache/arche/models/arche-embed-org-118m-v1`, then on the Hugging Face Hub at the revision arche lists. It refuses files whose digest is not the one arche lists, and it sets the prefix and length the model was trained with, so you cannot call it in a way that changes its vectors.

On the command line:

```sh
arche models list
arche models pull arche-embed-org-118m-v1
```

## Add its candidates to a reconciliation

<!-- docs-test: skip -->
```python
from arche.resolve import reconcile

suppliers = [{"id": "s1", "name": "Brindle Foods Ltd", "address": "4 Mill Lane, Leeds LS1 4AB"},
             {"id": "s2", "name": "Societe Brindle Alimentation", "address": ""}]
register = [{"id": "c1", "name": "BRINDLE FOODS LIMITED", "address": "4 Mill Lane, Leeds LS1 4AB"},
            {"id": "c2", "name": "HARROW PARK BAKERY LTD", "address": "9 High St, York YO1 7AA"}]

result = reconcile(suppliers, register, entity="legal_entity", retrieve=encoder, retrieve_k=10)
```

The names here are invented. For each left record, the encoder's `retrieve_k` nearest right records by name are added to the pairs arche's blocking already found. Then the comparators and the gate decide every pair, exactly as before:

- `result["blocking"]["strategies"]["retrieved"]` is how many pairs only the encoder found;
- an edge for such a pair carries `candidate`, with `route: "encoder"` and the cosine. The cosine never enters the score;
- `result["pins"]["retriever"]` names the model and its weights digest, and is part of every `decision_id`. A receipt says which weights proposed its pair.

## What it does and does not do

Measured on names the model never saw, split by entity, and written down before the test was run:

| Test | Character TF-IDF | This model |
|---|---|---|
| Recall@10, names from outside Africa | 0.675 | **0.775** |
| Recall@10, African names (a test split scored twice before, so optimistic) | 0.631 | **0.702** |
| Recall@10 when the two names share no word, outside Africa | 0.139 | **0.467** |

What it does not do:

- **It does not make arche accept a name change.** It brings the right company into the candidates; the matcher still decides on how alike the names are. A renamed company is usually found for review, not linked on its own. In the example above, `s2` reaches `c1` as a candidate and is not linked.
- **On UK care providers matched to Companies House it added little:** +0.10 points of recall at unchanged precision. Those names are almost all written as the register writes them, and an exact pass finds 97% first.
- It is a model of organisation names. It is not a place, facility or person model.

The model card on the Hub lists every test, the ones it failed as well as the ones it passed.

Where this step sits among the others, and the baseline for each: [How arche improves a match](../how-it-works/improving-a-match.md).
