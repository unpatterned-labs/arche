# arche

The verbs and what they return. Every name here is importable as `arche.<name>`, and each entry is generated from its docstring.

```python
import arche

receipt = arche.compare({"name": "Brindle Foods Ltd"}, {"name": "BRINDLE FOODS LIMITED"},
                        entity="organisation")
print(receipt.identity, receipt.decision_id[:4])
```

```text
same_entity xwd:
```

## Compare and resolve

::: arche
    options:
      show_root_heading: false
      show_root_toc_entry: false
      heading_level: 3
      members:
        - compare
        - reconcile
        - dedupe
        - find
        - describe
        - Receipt
        - match

## Find and mask personal data

::: arche
    options:
      show_root_heading: false
      show_root_toc_entry: false
      heading_level: 3
      members:
        - detect_pii
        - deidentify
        - Pipeline
        - Result
        - Detection

## Places

::: arche
    options:
      show_root_heading: false
      show_root_toc_entry: false
      heading_level: 3
      members:
        - extract_places
        - resolve_place_request
        - SpatialMention

## Documents

::: arche
    options:
      show_root_heading: false
      show_root_toc_entry: false
      heading_level: 3
      members:
        - resolve_documents
        - DocumentReport
        - read_metadata

## Schema and the ledger

::: arche
    options:
      show_root_heading: false
      show_root_toc_entry: false
      heading_level: 3
      members:
        - schema
        - attach
