# arche.addr

Addresses read field by field, and places in free text with the role each plays. The walkthrough is [Places and roles](../../how-it-works/places.md).

```python
from arche.addr import parse_address

print(parse_address("7B Allen Avenue, Ikeja, Lagos").components.street)
```

```text
Allen Avenue
```

::: arche.addr
    options:
      show_root_heading: false
      members:
        - extract_places
        - PlaceMention
        - RolePack
        - load_role_pack
        - grade_places
        - load_gold
        - GoldSentence
        - PlaceGrade
        - parse_address
        - parse_addresses
        - Address
        - AddressComponents
        - parse_locality
        - infer_jurisdiction
        - normalise_gb_postcode
        - normalize_landmark
        - extract_anchor
        - extract_unit
        - extract_document_address_roles
        - DocumentAddressMention
        - DocumentRolePack
        - load_document_role_pack
        - grade_document_addresses
        - load_document_gold

::: arche.addr.request
    options:
      show_root_heading: true
      members: [resolve_place_request, spatial_mentions, SpatialMention, MasterSheet, Nominatim, Policy]
