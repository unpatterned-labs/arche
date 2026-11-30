# arche.resolve

The pieces a comparator is made of, for writing your own or reading why one scored what it did. The verbs themselves are on [arche](arche.md).

```python
from arche.resolve import compare_geo

print(round(compare_geo(6.4550, 3.3841, 6.4560, 3.3850), 3))
```

```text
0.905
```

::: arche.resolve
    options:
      show_root_heading: false
      members:
        - compare_geo
        - split_place_name
        - compare_place_qualifiers
        - normalize_type_token
        - load_type_vocab
        - to_match_record

::: arche.resolve.reconcile.sign_edges
