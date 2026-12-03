# arche.retrieval

The models arche publishes, the organisation encoder, and the indexes that propose candidate pairs. The walkthrough is [Find organisations by another name](../../guides/find-by-another-name.md).

```python
from arche.retrieval import models

print(list(models()))
```

```text
['arche-embed-org-118m-v1']
```

::: arche.retrieval
    options:
      show_root_heading: false
      members:
        - models
        - model_info
        - model_path
        - TextEncoder
        - EncoderIndex
        - CharNgramIndex
        - IndexedReference
        - record_text
        - weights_digest
