# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""Resolve -- the pairwise question, asked four ways.

``compare`` for two things, ``reconcile`` for two lists, ``dedupe`` for one
list, ``find`` for one record against a list. Every verb returns receipts
with a content-addressed ``decision_id``, takes ``entity=`` to pick a shipped
pack or ``comparators=`` to declare your own, and ``store=`` to record the
result in a ledger. ``describe()`` says the same in JSON for a caller that
cannot read prose.

The v0.2 mention-level resolver (``resolve_entities``,
``resolve_identity_records``, ``ResolvedEntity``) was removed in 0.8.0.
"""

from __future__ import annotations

import warnings as _warnings

# The keys that make a lookup a lookup. Public because a master list is
# asked about many times and its keys do not change between questions;
# computing them once is what lets `find` scale past a scan.
from arche.resolve._fingerprint import (  # noqa: E402,F401
    FingerprintIndex,
    fingerprint,
)
from arche.resolve._tokenfreq import TokenFrequencyTable  # noqa: E402,F401

# What would settle a pair the engine declined to settle. Imported here rather
# than left private because the caller who needs it most is an agent, and an
# agent reaches for the documented surface. It reads `ENTITY_PACKS` from this
# module, so it imports that lazily inside the call to keep the cycle broken.
from arche.resolve._unresolved import would_resolve  # noqa: E402,F401
from arche.resolve.artists import artist_aliases  # noqa: E402,F401

# A learned decider for the pairs the engine holds: a pinned cross-encoder and a
# logistic combiner, loaded from a bundle. Light to import; the model loads on
# first use.
from arche.resolve.decider import PairDecider, PairDecision  # noqa: E402,F401

# The engine, imported privately. The public `reconcile` below IS this
# function plus entity-pack lookup: handed the same comparators the two
# produce byte-identical output, `decision_id` included, which is why they
# are merged into one verb rather than kept as two names for one question.
from arche.resolve.reconcile import reconcile as _reconcile_engine  # noqa: E402,F401

# ---------------------------------------------------------------------------
#
# Two verbs, by the QUESTION being asked:
#   compare(a, b)               -> "are these two the same?"
#   reconcile(list_a, list_b)   -> "which of these are the same?"
#
# Both are named for the question, never for the algorithm that answers it or
# for one of the answers it can give. That rule is why `pairwise` (the shape of
# the algorithm) and `crosswalk` (the artifact handed back) are now the older
# spellings rather than the primary ones, and why `match` is not a verb here at
# all: a verb that promises its own happy path cannot also return `no_match`.
#
# The two scores are NOT comparable. `compare` on a person sums log-odds;
# `reconcile` takes a weighted mean over a comparator pack. 0.8 from one does
# not mean what 0.8 from the other means, which is why every receipt pins the
# engine that issued it. Read the verdict; read the score only against other
# scores from the same engine.
# ---------------------------------------------------------------------------

# Canned comparator specs per entity type — the "entity pack" axis. A pack is
# CONFIG over the same engine, never a fork. Records use these field names;
# bring your own comparators= for a different schema.
ENTITY_PACKS: dict[str, list[dict]] = {
    "person": [
        # A name never links two people on its own: another weighted field
        # (date of birth, an id, phone, email, address) must agree at 0.5 or
        # better, or the pair is held for review. Many people share a name;
        # the coreference engine behind `compare()` holds the same pair for
        # the same reason, and `Ledger.resolve()` decides through this pack.
        {"field": "name", "kind": "name", "weight": 2.0, "needs_support": 0.5},
        {"field": "name", "kind": "tftoken", "weight": 2.0, "needs_support": 0.5},
        # Date of birth. Weighted like a name rather than like `national_id`,
        # because a birthday is strongly identifying without being unique: in
        # any large population thousands share one.
        #
        # Measured on the Parrish linkage set (294 true pairs, 8 true
        # non-matches), against the same pack unable to see the date:
        #
        #     no date comparator       219 true, 14 false   precision 0.9399
        #     weight 2.0               265 true,  1 false   precision 0.9962
        #     weight 2.0 + refutation  259 true,  0 false   precision 1.0000
        #
        # All 14 of those false merges were two different children sharing a
        # name. Weight 3.0 scored higher again (274 true, recall 0.9320) and
        # was not taken: it is one synthetic benchmark, and tuning a shipped
        # default until it peaks there is how a number stops surviving contact
        # with real data.
        #
        # `refutes_below` is deliberately NOT declared here, though a date is
        # exactly the asymmetric signal it was built for. `test_discriminator_
        # veto.py` guards established packs against gaining refutation as a
        # side effect of some other change, and this is some other change. It
        # also measured slightly worse on the only set we have. Callers who
        # want it pass `comparators=` with `"refutes_below": 0.5`, which is
        # what `examples/notebooks/15_parrish_record_linkage.ipynb` does.
        {"field": "birth_date", "kind": "date", "weight": 2.0},
        {"field": "national_id", "kind": "id", "weight": 3.0},
        {"field": "phone", "kind": "phone", "weight": 1.5},
        {"field": "email", "kind": "email", "weight": 1.5},
        {"field": "address", "kind": "address", "weight": 1.0},
    ],
    # Places are calibrated as places, not people: `placename` never consults
    # the person equivalence lexicon (Fatima Hospital vs Fatouma Hospital are
    # plausibly two facilities named after two different people); `type` scores
    # the facility tier separately 
    "place": [
        {"field": "name", "kind": "placename", "weight": 2.0},
        {"field": "name", "kind": "tftoken", "weight": 2.0},
        {"field": "name", "kind": "type", "domain": "health_facility", "weight": 0.0},
        # `veto_km` is a hard constraint, not a weight. As a scored signal geo
        # was outvoted 4:1 by name+tftoken, so two facilities sharing a common
        # Hausa name merged 143 km apart with geo scoring 0.000.
        #
        # Benchmarked on GRID3 x OpenStreetMap (Kano, 685 x 1,723), scored
        # against LGA agreement — a label both sources carry independently:
        #
        #     no veto   497 same-LGA / 137 diff-LGA   78.4%   72 matches >10km
        #     50 km     497          / 113            81.5%   48
        #     25 km     497          /  80            86.1%   15
        #     10 km     495          /  67            88.1%    0
        #
        # These are the SHIPPED configuration (orthography off). An earlier
        # version of this comment carried the +hausa numbers (494/492), which
        # describe a configuration the pack does not ship.
        #
        # Re-measured when the pack moved from a table self-calibrated over the
        # two lists to the shipped `place` frequency table. The sweep's shape is
        # unchanged and 10 km is still the pick; the counts rose because the
        # population table changes which tokens are rare, and rare tokens are a
        # blocking key — so more true pairs reach the comparators at all.
        #
        # 10 km is the pick. Against 25 km it gives up 2 same-LGA matches to
        # remove 13 cross-LGA ones, and leaves nothing matched beyond 10 km.
        # The asymmetry is what justifies the tighter threshold: a veto demotes
        # to `review`, never `no_match`, so being too strict costs a human
        # glance while being too loose costs a clinic its allocation.
        #
        # Records with no coordinates are never vetoed — absent evidence
        # refutes nothing.
        {"kind": "geo", "lat": "lat", "lon": "lon", "weight": 1.0,
         "decay_km": 3.0, "veto_km": 10.0},
        {"kind": "containment", "field": "admin_path", "weight": 1.0},
        {"field": "address", "kind": "address", "weight": 1.0},
    ],
    # Artists: MBID/ISNI are the registry identifiers (a national-ID analogue);
    # alias-expand the catalog with resolve.artist_aliases() for recall.
    "artist": [
        {"field": "name", "kind": "name", "weight": 2.0},
        {"field": "name", "kind": "tftoken", "weight": 2.0},
        {"field": "mbid", "kind": "id", "weight": 3.0},
        {"field": "isni", "kind": "id", "weight": 2.0},
    ],
    # Products, electronics only and marked EXPERIMENTAL. There is no generic
    # `product` pack and shipping one would be an overclaim: what counts as a
    # code and which specifications carry identity are properties of a product
    # *category*. Levi's `501` is a model that a length threshold rejects,
    # `32x32` is not a model but looks like one, and reading `600mg` as a drug's
    # model code would be dangerous. Food, books and apparel register their own
    # rules via `resolve._productcode.register_category`; the machinery is
    # shared, the rules are not.
    #
    # Identity contract: a **purchasable variant (SKU)**. A 16GB player and a
    # 32GB player are different products however alike their titles, which is
    # why `spec` refutes rather than merely scoring.
    "product_electronics": [
        # A shared *rare* code is the identity signal. Weighted highest because
        # rarity-conditioned precision on Abt-Buy is 0.9973 with the rarity
        # filter (754 pairs) against 0.8865 without it (881).
        # Ordered so the evidence keys read plainly. The first comparator on a
        # field claims the bare field name, so `name` must be the name
        # comparator; otherwise a reviewer sees `name: 1.0` and has no way to
        # know it meant "these share a rare product code".
        {"field": "name", "kind": "name", "weight": 1.5},
        {"field": "name", "kind": "code", "weight": 3.0, "category": "electronics"},
        {"field": "name", "kind": "tftoken", "weight": 1.5},
        # Identity-bearing specifications under the SKU contract. Scored low and
        # refuting: on Abt-Buy 47 of 47 true pairs carrying a comparable unit
        # agree on every one, so the refutation is close to free there — though
        # 47 of 1,097 is a thin evidence base and the changelog says so.
        {"field": "name", "kind": "spec", "weight": 0.5,
         "category": "electronics", "refutes_below": 0.5},
    ],
    # Home goods: furniture, bedding, rugs, window treatments, decor.
    # EXPERIMENTAL. Exists because `product_electronics` pointed at this
    # catalogue silently loses both of its safety mechanisms -- `code` finds no
    # model numbers in a home-goods title and `spec` is looking for GB and GHz.
    # What is left is title similarity with a rarity gate, which merges variants
    # of one family.
    #
    # `code` keeps its weight because a rug still carries `AT312A` when the
    # retailer publishes it. The difference is `spec`, which reads the
    # `home_goods` category: lengths in feet and inches, plus the categorical
    # attributes that actually distinguish a purchasable item here -- size,
    # colour, material and shape -- and the variant-versus-family asymmetry.
    # Groceries: supermarket listings, own-label and branded.
    # EXPERIMENTAL. The `food` category has shipped since 0.5 with extraction
    # tests and no pack, because its docstring says plainly that its matching
    # accuracy is unmeasured -- "no open grocery corpus with complete ground
    # truth is available to this project". This pack exists because one became
    # available: five UK supermarkets with a barcode on every row, so a shared
    # GTIN is truth assigned by nobody with an interest in the answer.
    #
    # The corpus is client data and is not in this repository. Run
    # `datasets/bench_product_matching.py <dir> --suite grocery` against it.
    #
    # `quantities_are_specs` is the difference that matters. Under the
    # electronics rules `415g` is a code candidate; here net contents ARE the
    # identity of a SKU, so `Tesco Almonds 200G` and `Tesco Almonds 500G` are
    # two products and the weight refutes rather than identifies.
    "product_grocery": [
        {"field": "name", "kind": "name", "weight": 1.5},
        {"field": "name", "kind": "code", "weight": 3.0, "category": "food"},
        {"field": "name", "kind": "tftoken", "weight": 1.5},
        # Weight 0.0, unlike the other product packs, and the difference is not
        # cosmetic. At weight 0.5 a refuting 0.0 drags the score down as well as
        # refuting, and on `Tesco Almonds 200G` against `Tesco Almonds 500G`
        # that put the pair at 0.505 -- under the return floor, so the edge was
        # DROPPED rather than demoted and the reviewer never saw the size
        # conflict at all. `test_raising_the_weight_overcorrects_and_loses_the_
        # pair` names that outcome as strictly worse than `review`.
        #
        # A pure discriminator refutes and never confirms, which is what a pack
        # size is: two different sizes prove two products, two identical sizes
        # prove nothing.
        {"field": "name", "kind": "spec", "weight": 0.0,
         "category": "food", "refutes_below": 0.5},
        # Own-label is the false merge this lane has to survive. `Tesco Chopped
        # Tomatoes 400g` and `Sainsbury's Chopped Tomatoes 400g` are different
        # products with the same net contents, the same category words and a
        # name similarity of 0.85 -- and they matched. The retailer name is the
        # only thing separating them, and it is a distinctive token each side
        # carries and the other lacks, which is exactly what `rival` reads.
        {"field": "name", "kind": "rival", "weight": 0.0, "refutes_below": 0.5},
    ],
    "product_home_goods": [
        {"field": "name", "kind": "name", "weight": 1.5},
        {"field": "name", "kind": "code", "weight": 3.0, "category": "home_goods"},
        {"field": "name", "kind": "tftoken", "weight": 1.5},
        {"field": "name", "kind": "spec", "weight": 0.5,
         "category": "home_goods", "refutes_below": 0.5},
        # Each side carries a distinctive token the other lacks. Weight 0.0 and
        # refuting: it contributes nothing to the score and can only hold a pair
        # back, because "these are not the same" is the only thing it knows.
        #
        # The residual failure the vocabulary could not reach. One retailer
        # lists a rug by product code (`AT21E`), another by design name
        # (`Bethanie`), and everything else agrees. Measured on 600
        # cross-retailer pairs, that shape was 41 of 43 false merges.
        {"field": "name", "kind": "rival", "weight": 0.0, "refutes_below": 0.5},
    ],
    # Organisations: companies, cooperatives, unions, institutional bodies.
    # EXPERIMENTAL. Measured on ER_Magellan Fodors-Zagats (946 labelled pairs,
    # 110 positives) against criteria declared before the run:
    #
    #                        P       R      F1    false merges
    #     organisation    0.9626  0.9364  0.9493        4
    #     person          0.9863  0.6545  0.7869        1
    #     token-sort      0.8333  0.9545  0.8898       21
    #
    # The token-sort row is the meaningful comparison: +0.0595 F1 while cutting
    # false merges from 21 to 4. Beating the `person` pack only shows this pack
    # is genuinely calibrated rather than renamed.
    #
    # What that number is NOT: the set is small, near-saturated (published
    # learned baselines report ~100 F1) and is Anglophone restaurant listings.
    # It says nothing about African organisation names. The set that would
    # settle that is OpenSanctions Pairs (755,540 analyst-labelled pairs, 31
    # countries, cross-script), which is CC-BY-NC and needs a purchased licence
    # for commercial use. Reproduce with
    # `datasets/organisations_dataops/bench_organisation.py`.
    #
    # Ships with a population frequency table built from GLEIF (CC0) — see
    # datasets/organisations_dataops/SOURCES.md. It knows that `Limited`,
    # `Holdings` and `Central` are ordinary corporate tokens, which is what
    # stops a shared generic name clearing the distinctive gate. It knows
    # nothing about West African cooperative naming — LEI lists 51 entities
    # for the world's largest cocoa producer — so it must never be cited as
    # evidence for a claim about African organisation names.
    "organisation": [
        # `placename`, not `name`: organisation names must never consult the
        # person equivalence lexicon. Fatima≡Fatouma is a fact about people,
        # not about two businesses named after two different people — and
        # merging two companies is a commercial and legal error, not a
        # near-miss. Same reasoning as `place`, and it binds harder here.
        {"field": "name", "kind": "placename", "weight": 2.0,
         "strip_type": "organization"},
        {"field": "name", "kind": "tftoken", "weight": 2.0,
         "strip_type": "organization"},
        # Legal form and aggregation-node vocabulary — `Ltd`, `SARL`,
        # `Cooperative Society`, `Farmers Union`, `Washing Station`, `Factory`,
        # `Estate`. Ships at weight 0.0 like `place`'s type comparator:
        # visible in the evidence, deliberately uncalibrated until measured on
        # labelled pairs. Its real work is upstream — the vocabulary strips the
        # shared form so `tftoken` compares "Kuapa Kokoo" rather than letting
        # "Cooperative Union Ltd" carry the score.
        {"field": "name", "kind": "type", "domain": "organization", "weight": 0.0},
        # Legal form as a discriminator. `strip_type` above removes the form so
        # "Acme Ltd" and "Acme Limited" are one name; this compares the form
        # itself, so "Zenith Bank Plc" against "Zenith Bank Limited" (one can
        # become the other: 0.5) and a Ltd against an LLP (a company is never a
        # partnership: 0.0) go to `review` instead of merging at 1.0. A form
        # absent on either side says nothing — UK s60 lets many companies omit
        # "Limited". An exactly agreeing `registration_id` outranks the
        # conflict. Relations: `resolve/legal_form_compat.yaml`.
        {"field": "name", "kind": "legal_form", "weight": 0.5,
         "refutes_below": 0.6},
        # A company registration number is the national-ID analogue and the
        # only exact identity signal most supplier files carry.
        {"field": "registration_id", "kind": "id", "weight": 3.0},
        # The site/operator discriminator — the largest false-merge risk in
        # supply-chain data, and the one nothing else can catch. `Nyeri Hill
        # Factory` (site) and `Nyeri Hill Tea Factory Co Ltd` (its operator)
        # share a name AND a coordinate, so name, tftoken and geo all point the
        # wrong way at once, and stripping the type token leaves them MORE
        # alike. Only a declared class refutes it.
        #
        # weight 0.0 + refutes_below 1.0 is a pure discriminator: disagreement
        # demotes to `review`, agreement adds nothing. `category` is not a
        # distinctive kind, so two records both being SITE can never clear the
        # gate on that alone. A missing class refutes nothing, exactly as
        # absent coordinates cannot fire `veto_km` — so the comparator costs
        # callers who do not carry the field precisely nothing.
        {"field": "entity_class", "kind": "category", "weight": 0.0,
         "refutes_below": 1.0},
        {"field": "address", "kind": "address", "weight": 1.0},
        # The door, refuting and weightless.
        #
        # Two suppliers of one name at different addresses merged before this
        # existed. `address` carries weight 1.0 against name's 4.0 and cannot
        # outvote it, and raising the weight is the wrong instrument: a matching
        # street number is weak evidence (every street has a number 12) while a
        # differing one is strong evidence against, and a weight is symmetric.
        #
        # A `refutes_below` on the address SIMILARITY was tried first and cannot
        # work. Measured, same-premises pairs score 0.867 to 1.000 and
        # different-premises pairs reach 0.992 — `Unit 4, Trafford Park` against
        # `Unit 9, Trafford Park` scores HIGHER than one address written two
        # ways. The distributions overlap, so no threshold divides them and the
        # number has to be compared on its own.
        #
        # **This does sit in tension with the geo comment below**, which says
        # distance cannot refute a company because a registered office and an
        # operational site are legitimately far apart. The same objection
        # applies here and the answer is what the refutation actually does: it
        # demotes to `review`, never to `no_match`. Two records giving one
        # company's office and its site are exactly what a reviewer should see
        # rather than have merged silently, and `entity_class` above is the
        # comparator that settles which is which.
        {"field": "address", "kind": "premises", "weight": 0.0,
         "refutes_below": 0.5},
        # Geo is weak evidence for a party and carries NO veto, unlike `place`.
        # A registered office and an operational site are legitimately far
        # apart, so distance cannot refute a company; and a site sits on top of
        # its operator, so proximity cannot confirm one either. It informs a
        # reviewer and barely scores.
        {"kind": "geo", "lat": "lat", "lon": "lon", "weight": 0.5,
         "decay_km": 5.0},
        # Refute-only, added 18 Nov 2026: unit labels (`Cody Park A102` vs
        # `A103`, `Geregu I` vs `II`) and country words (`Birds Eye UK` vs
        # `Birds Eye Ireland`). None unless both names state one, so an
        # unlabelled name is never held for lacking a label.
        {"field": "name", "kind": "designator", "weight": 0.0, "refutes_below": 0.5},
        {"field": "name", "kind": "country", "weight": 0.0, "refutes_below": 0.5},
    ],
}

# American spelling accepted for the same pack — `organization` is the more
# common form globally and in the type vocabulary's own domain key, while this
# codebase writes `organisation` in prose. Guessing wrong should not be an
# error a caller has to debug; both names are the same list object.
ENTITY_PACKS["organization"] = ENTITY_PACKS["organisation"]

# Health facilities: the `place` pack plus two refute-only discriminators,
# shipped together on this pack's first release (18 Nov 2026) so that no earlier
# published number moves. `place` itself is unchanged: its benchmark figures
# predate these, and adopting them there is a separate, separately-measured
# decision (see `test_discriminator_veto`).
#
# * `rival`, reading the name with facility-type words stripped. The shipped
#   place table is built mostly from primary-care names, so specialty words look
#   rare there (`eye` 0.61, `vision` 0.93) when they are what every eye clinic is
#   called; `Impro Vision Eye Clinic` matched `Dupsnl Vision Eye Clinic` at
#   0.741. Stripped of its type, each side carries its own rare name, and the
#   pair is held. `near` 0.85 keeps transliterated spellings of ONE name
#   (`Okparavero`/`Akparavero`, `Kadija`/`Khadija`) from counting as rivals.
# * `designator`: `Ward 12` against `Ward 13`, `Geregu I` against `Geregu II`.
#
# Both have weight 0: they demote a match to review and do nothing else.
ENTITY_PACKS["health_facility"] = [
    # `place`, with its containment walk extended by one level: `admin3`, a
    # ward in Nigeria. A ward disagreement stops the walk at the LGA (it never
    # refutes -- only the coarsest level can), which matters because GRID3's
    # own ward label disagrees with its coordinates' ward on 23.6% of records.
    #
    # And the facility TYPE refutes across kinds (20 Nov 2026): a clinic is
    # never the hospital of the same town (`Nelspoort Clinic` / `Nelspoort
    # Hospital`). Only across type *groups* -- Nigerian lists call one facility
    # a PHC, a health clinic or a health centre, and refuting those held 353
    # GRID3 duplicates that are one facility. Silent when either name states no
    # type. `health_facility_za` refutes any tier difference.
    *[{**spec, "levels": ["admin1", "admin2", "admin3", "settlement"]}
      if spec.get("kind") == "containment"
      else {**spec, "refutes_below": 0.5, "compare": "group"} if spec.get("kind") == "type"
      else spec for spec in ENTITY_PACKS["place"]],
    {"field": "name", "kind": "rival", "weight": 0.0, "refutes_below": 0.5,
     "strip_type": "health_facility", "near": 0.85},
    {"field": "name", "kind": "designator", "weight": 0.0, "refutes_below": 0.5},
]

# Sites: a production site or establishment named after the business that runs
# it -- an Open Supply Hub facility, a retailer's supplier-site list. The
# `organisation` pack plus one refute-only discriminator, the postcode.
#
# A name says WHO; a postcode says WHERE. Supplier lists repeat names: one
# company runs many sites, and some lists name a site only by its town
# (`Andover`, `Head Office`). On the Co-op Food Tier 1 list against Open Supply
# Hub (20 Nov 2026) a postcode check changed 19 matches to review and created
# none; read pair by pair, 17 were one company's different sites (David Wood
# Baking Bolton vs Spalding; two `Head Office` records in two counties), 2 the
# same site behind a mistyped postcode.
#
# Refute-only, at 0.3: a different postcode DISTRICT refutes; the same district
# with another unit (0.5) does not, and a missing postcode on either side says
# nothing. With coordinates on both sides the disagreement is discounted near a
# boundary (`compare_postcodes`). Supply `postcode` as its own field.
#
# Not in `organisation`: a company's registered office is legitimately
# somewhere other than its sites, and companies move, so a postcode does not
# separate two records of one legal entity.
ENTITY_PACKS["site"] = [
    *ENTITY_PACKS["organisation"],
    {"field": "postcode", "kind": "postcode", "weight": 0.0, "refutes_below": 0.3},
]

# Legal entities: one side is a register of companies (Companies House, a
# business registry), where the address is the REGISTERED OFFICE. The
# `organisation` pack, with the address allowed to support and never to hold a
# pair back, and the name allowed to.
#
# * No `premises` refuter. A registered office is routinely an accountant's or
#   a business centre's door, not the trading address; on CQC providers against
#   Companies House (X16, 23 Nov 2026) it held 843 pairs whose names were
#   identical, `Unit 53` against `Unit 44, Wenta Business Centre`.
# * `rival` on the name with the legal form stripped, in its register form. A
#   shared address carried `The Dentist London Ltd` to `The Dentist Putney Ltd`:
#   two companies a director registers at one office are the commonest false
#   merge on a register, and only the name separates them. So one side's
#   distinctive word is enough (`Academy` against `Care`), a shared brand word
#   does not settle it, and an English word counts (`Putney`). `near` 0.85
#   keeps one word spelt two ways from counting. Chosen on X17's dev districts
#   (23 Nov 2026) over the shipped `rival` and two milder forms: engine
#   precision 98.32% -> 99.29% at recall 68.1% -> 67.9%.
#
# Measured once, on X17's held-out districts (13,131 CQC providers, truth the
# company number CQC records): precision 99.30% and recall 68.1% against
# `organisation`'s 98.48% and 65.6%, both arms in-district only. Behind an exact
# name pass over the whole register (names are unique there) it adds 0.9 points
# of recall for 0.05 of precision: 99.70% / 98.2%. One country, one register,
# one source list: EXPERIMENTAL.
ENTITY_PACKS["legal_entity"] = [
    *[spec for spec in ENTITY_PACKS["organisation"] if spec.get("kind") != "premises"],
    {"field": "name", "kind": "rival", "weight": 0.0, "refutes_below": 0.5,
     "strip_type": "organization", "mutual": False, "shared_overrides": False,
     "ordinary_words": False, "near": 0.85},
    # `group_words`: `Pondwell Limited` and `Pondwell Holdings Limited` are two
    # companies. `rival` cannot see it, because the group word is common.
    {"field": "name", "kind": "group_words", "weight": 0.0, "refutes_below": 0.5},
    # `differing_words`: `Federal Ministry of Health` and `Federal Ministry of
    # Agriculture` are two bodies. Each name has a word the other lacks, and the
    # words are common, so `rival` cannot see it. Mutual, so a shorter name that
    # only leaves words out is not held. See `_name_markers`.
    {"field": "name", "kind": "differing_words", "weight": 0.0, "refutes_below": 0.5},
]

# Organisation names written two ways ("Marks & Spencer P.L.C." / "MARKS AND SPENCER
# PLC", "Premier Quilting Co" / "PREMIER QUILTING COMPANY") are standardised before
# every name comparator reads them: `resolve/_data/name_standards.yaml`, pinned as
# `name_standards`. One pass over the three packs that read organisation names, so
# the specs they share stay one object and none is missed. Not `place` or `person`.
for _pack in ("organisation", "site", "legal_entity"):
    for _spec in ENTITY_PACKS[_pack]:
        if _spec.get("field") == "name":
            _spec["standardise"] = "organisation"
del _pack, _spec

# `person` with misspelt name tokens counting (`near`). In `person` a one-letter
# error in a name scores 0 on the token comparator and can also miss the
# distinctive floor, so a pair with the same birth date and address is held for
# review. On Febrl 4 (name, address, birth date) that is most of the true pairs
# held. `near` 0.90 was chosen on half of Febrl's people and scored once on the
# other half: true matches 2,164 -> 2,266 of 2,563, false 5 -> 6. On Parrish's
# children's records 258 -> 269 of 294, false 0 -> 0. Twins whose first names
# look alike merge, as they do in `person`; see `bench_twins.py`. EXPERIMENTAL.
ENTITY_PACKS["person_typos"] = [
    {**spec, "near": 0.90} if spec.get("kind") == "tftoken" else spec
    for spec in ENTITY_PACKS["person"]
]

# South Africa: `health_facility` with the facility type refuting on any tier
# difference. Its lists name tiers officially -- clinic, community health
# centre, satellite clinic, district / regional hospital -- so `Ngangelizwe
# CHC` and `Ngangelizwe Clinic` are two facilities, and a gateway clinic is not
# the hospital it fronts. Measured on WHO/KEMRI ZA against OSM and Overture.
ENTITY_PACKS["health_facility_za"] = [
    {k: v for k, v in spec.items() if k != "compare"} if spec.get("kind") == "type" else spec
    for spec in ENTITY_PACKS["health_facility"]
]

# Packs whose tftoken comparator defaults to a SHIPPED population table rather
# than self-calibration (small artist catalogs mislead a self-calibrated table
# — the toy-corpus trap the place tutorials document).
# Packs whose population is NOT the two lists being linked. Self-calibrating
# over a small pair of lists cannot know that `hospital` is common and
# `Gyaranya` is rare — that is a fact about the population, not about the
# lists. Before the place table shipped, `place` fell through to the person
# table, where facility words are unseen and therefore read as *rare*: two
# "General Hospital" records 4.4 km apart cleared the distinctiveness gate
# with the same evidence as two sharing a genuinely distinctive name.
_PACK_TF_DOMAIN: dict[str, str] = {
    "artist": "artist", "place": "place", "health_facility": "place",
    "health_facility_za": "place",
    # Both spellings, because both are keys of ENTITY_PACKS. Without a
    # shipped table the pack self-calibrated over the two lists being
    # linked, which is not a population: fourteen records cannot know
    # that "Central" is ordinary, so `Central Cooperative Society` in
    # two districts merged on a shared generic token.
    "organisation": "organisation", "organization": "organisation",
    "site": "organisation", "legal_entity": "organisation",
}



def _provided_tf_pin(tf: TokenFrequencyTable) -> str:
    """Name a caller-supplied token-frequency table, not merely its existence.

    This used to pin the string ``"provided"``. A token-frequency table decides
    which tokens are rare, and rarity is both a comparator input and a blocking
    key, so two different tables reach different verdicts on the same pair. The
    rest of this file already states that rule and follows it for shipped
    tables, which pin as ``shipped:place@sha256:...``. A caller's own table got
    the one word, so two runs that could not agree pinned identically, and
    `decision_id` claimed a reproducibility it did not have.

    Falls back to the bare word only when the table cannot be serialised. That
    is a weaker claim and it reads as one: no digest means the table was not
    identified, rather than quietly implying it was.
    """
    version = getattr(tf, "version", None)
    if version:
        return f"provided@{version}"
    digest = _tf_digest(tf)
    return f"provided@sha256:{digest}" if digest else "provided"


def _shipped_tf_pin(name: str) -> str:
    """Name a shipped table chosen BY STRING (``tf="organisation_gb"``) by its bytes.

    The entity-default path below already pins ``shipped:place@sha256:...``,
    but a caller who named the table as a string got the bare domain, so a
    rebuilt table -- which changes rarities, blocking keys and verdicts --
    pinned identically to the one it replaced. Tables that carry a content
    ``version`` (``place``, ``organisation_gb``) now say which one; tables that
    do not (``organisation``, ``person``, ``artist``) pin exactly as before, so
    no existing decision id scored against them moves.

    Falls back to the bare label when the table cannot be loaded; scoring then
    raises on the same name, so a label without a digest never reaches an edge
    that was actually scored.
    """
    domain = "person" if name == "default" else name
    label = f"shipped:{domain}"
    try:
        table = TokenFrequencyTable.default(domain=domain)
    except (ValueError, FileNotFoundError):
        return label
    if getattr(table, "version", None):
        label += f"@{table.version}"
    phrases = getattr(table, "phrases", None)
    if phrases is not None and getattr(phrases, "version", None):
        label += f"+phrases@{phrases.version}"
    return label


def _tf_digest(tf: TokenFrequencyTable) -> str | None:
    """sha256 over the table's canonical form, or ``None`` if it will not serialise.

    The table, not the corpus it came from. The table IS the scoring input, it
    is an aggregate rather than a copy of the records, and hashing it keeps the
    pin the same size whether it was built from ten names or ten million.
    """
    try:
        from arche.ids import content_hash
        return content_hash(tf.to_dict(), prefix="tf").split(":")[-1]
    except (AttributeError, TypeError, ValueError):
        return None


def _compare_via_pack(a: dict, b: dict, entity: str, **kwargs):
    """One pair, decided by the pack engine, returned as a decision.

    Two records and an entity pack is the same question `reconcile` answers for
    two lists, so this asks it that way rather than growing a second scorer.
    `_score_pair` is right there and calling it directly would be shorter, but
    it would mean re-deriving the pack, the frequency table, the code tables and
    the pins around it — a second path that drifts from the first the day either
    changes. Wrap, do not fork.

    Two deliberate choices, because both are visible in the result:

    **Blocking is off.** `block=None`. Blocking exists to avoid comparing every
    pair in two lists; a caller naming one pair has already done that job. Left
    on, `reconcile` answers "no shared rare token" — which surfaces as *no
    result* and reads exactly like "not the same". Measured on
    `Karfi Agro Cooperative Ltd` against `Zenith Bank Plc`: `block="union"`
    yields `candidate_pairs=0` (never compared), `block=None` yields
    `candidate_pairs=1` (compared, scored below the floor). Only the second is
    an answer to the question that was asked.

    **A pair below the surfacing floor is `different`, and says so honestly.**
    `reconcile` emits edges only at or above `threshold - review_margin`; below
    that it emits nothing, which for two lists means "not worth a reviewer's
    time" and for one named pair means "different". The thresholds are NOT bent
    to force an edge out: doing so would make the edge's own `decision` field
    say `review` while the receipt built from it said `different`, and that
    edge's `decision_id` is a hash over the field that disagrees. A receipt
    whose id addresses a different claim than the receipt makes is worse than
    no receipt.
    """
    from arche import ids as _ids
    from arche.canonical import Reference as _Reference
    from arche.resolve.coreference import Receipt

    threshold = kwargs.pop("threshold", 0.7)
    review_margin = kwargs.pop("review_margin", 0.15)
    # Same contract as the person path: a supplied issuer key makes the
    # reference ids (and so the decision address) per-issuer rather than a
    # keyless hash a third party could brute-force back to the source records.
    issuer_key = kwargs.pop("issuer_key", None)
    run = reconcile(
        [dict(a, **{"__arche_side": "a"})], [dict(b, **{"__arche_side": "b"})],
        entity=entity, id_field="__arche_side",
        block=None, threshold=threshold, review_margin=review_margin, **kwargs,
    )
    edge = run["matches"][0] if run["matches"] else None
    ref_a = _Reference.from_record(a)
    ref_b = _Reference.from_record(b)
    ref_id_a = _ids.reference_id(ref_a, key=issuer_key)
    ref_id_b = _ids.reference_id(ref_b, key=issuer_key)
    pins = dict(run["pins"])
    pins["entity_pack"] = entity

    if edge is not None:
        identity, action = (
            ("same_entity", "merge") if edge["decision"] == "match"
            else ("review", "hold")
        )
        factors = {k: v for k, v in edge["evidence"].items()
                   if isinstance(v, (int, float))}
        gate = {"distinctive_max": edge["distinctive_max"],
                "distinctive_floor": pins.get("distinctive_floor")}
        score = edge["score"]
        # The engine's own id, not a recomputed one. It addresses the edge that
        # was actually issued, under the `arche.crosswalk_edge.v1` format, and
        # re-deriving it here under a different shape would quietly mint a
        # second address for one decision.
        the_id = edge["decision_id"]
        basis = f"pack:{entity}"
    else:
        # Two very different silences. The engine compared what it was given
        # and nothing reached the floor: that is `different`, and it is an
        # answer. Or neither record carried a field the pack compares at all,
        # so nothing was compared: that is not an answer, and reporting it as
        # `different` at score 0.0 is the failure this library exists to
        # refuse. Measured on two supplier documents whose records arrived
        # under `organisation`/`supplier_name` while the pack reads `name`:
        # `different`, factors `{}`, and a merge with the fields renamed.
        compared = _comparable_fields(a, b, entity, kwargs.get("comparators"))
        if compared:
            identity, action = "different", "no_op"
        else:
            identity, action = "review", "hold"
        factors, gate, score = {}, {
            "surfacing_floor": round(threshold - review_margin, 4),
            "surfaced": False,
            "comparable_fields": sorted(compared),
        }, 0.0
        # No edge means the engine issued no receipt, so there is no engine id
        # to quote. This address is computed the way the person path computes
        # its own — over the two reference ids and the pins — so the answer is
        # still citable and still reproducible, and its `dec:` prefix says
        # plainly that it came from here rather than from an emitted edge.
        the_id = _ids.decision_id(
            reference_id_a=ref_id_a, reference_id_b=ref_id_b,
            decision=identity, factors={}, gate=gate, vetoes={},
            jurisdiction="default", pins=pins, key=issuer_key,
        )
        basis = (f"pack:{entity} (below surfacing floor)" if compared
                 else f"pack:{entity} (no comparable fields)")

    return Receipt(
        identity=identity, action=action, basis=basis, score=score,
        factors=factors, field_weights={}, gate=gate, vetoes={},
        explanation=_explain_pack(entity, identity, factors, gate),
        reference_id_a=ref_id_a, reference_id_b=ref_id_b,
        decision_id=the_id, entity_id=None,
        reference_a=ref_a, reference_b=ref_b,
        jurisdiction="default", pins=pins,
    )


def _comparable_fields(a, b, entity, comparators=None) -> set:
    """The pack's fields both records actually carry a value for.

    Empty means nothing was compared -- not that the comparison failed. A
    geo comparator names `lat`/`lon` rather than `field`, so both spellings
    are read.
    """
    packs = comparators if comparators is not None else ENTITY_PACKS.get(entity, [])
    fields = set()
    for spec in packs:
        for key in ("field", "lat", "lon"):
            name = spec.get(key)
            if name and a.get(name) not in (None, "") and b.get(name) not in (None, ""):
                fields.add(name)
    return fields


def _explain_pack(entity, identity, factors, gate) -> str:
    """One sentence a reviewer can read without knowing the pack."""
    if identity == "different":
        return (f"no {entity} evidence reached the surfacing floor of "
                f"{gate.get('surfacing_floor')}")
    if not factors and gate.get("comparable_fields") == []:
        return (f"neither record carries a field the {entity} pack compares; "
                f"nothing was compared, so this is not an answer either way "
                f"(see arche.describe({entity!r}) for the fields it reads)")
    agreeing = sorted((k for k, v in factors.items() if v >= 0.8))
    refuting = sorted((k for k, v in factors.items() if v <= 0.01))
    parts = []
    if agreeing:
        parts.append("agrees on " + ", ".join(agreeing))
    if refuting:
        parts.append("disagrees on " + ", ".join(refuting))
    return "; ".join(parts) if parts else "no strong signals either way"


def compare(a, b, *, entity: str = "person", store=None, **kwargs):
    """Are these two the same thing?

    The pairwise question, for any entity arche has a pack for. Returns a
    signable ``Receipt`` carrying the two-axis outcome
    (``identity`` / ``action``), the evidence that produced it, and a
    ``decision_id`` that re-derives from the same inputs.

    Accepts, on both sides and in any combination the pair agrees on:

    * two plain ``dict`` records -> the structured path;
    * two Pipeline ``Result``s -> the compliance-aware path (statute citations
      travel; drop-actioned values stay restricted);
    * two canonical ``Reference``s -> the deterministic core;
    * two strings -> extract, then decide.

    ``entity`` selects the vocabulary. ``"person"`` runs the Fellegi-Sunter
    engine in :mod:`arche.resolve.coreference`, which carries a fixed person
    schema (name / phone / national_id / email / address / dob / geo) and the
    jurisdiction priors that go with it. Every other entity runs the pack
    engine — the same one :func:`reconcile` uses — on a single pair.

    **The two engines do not share a score.** One is a log-odds sum, the other
    a weighted mean over a comparator pack, and a 0.8 from each does not mean
    the same thing. That is why ``pins`` records which engine decided: read the
    verdict, and read `score` only against other scores from the same engine.

    ``store=`` takes a :class:`arche.ledger.Ledger` (from :func:`arche.attach`).
    The receipt is then also recorded, together with the two inputs it was made
    from, so it can be found by ``decision_id`` and made again later. The
    receipt itself is identical with or without a store.
    """
    kwargs = _schema_to_decl(kwargs)
    receipt = _compare(a, b, entity=entity, **kwargs)
    if store is not None:
        store.record_compare(receipt, a, b, call={"entity": entity, **kwargs})
    return receipt


def _schema_to_decl(kwargs: dict) -> dict:
    """``schema=`` is the caller's word for ``decl=``: the same declaration
    object that drove extraction drives the decision. Either spelling, never both."""
    if "schema" in kwargs:
        schema = kwargs.pop("schema")
        if schema is not None:
            if kwargs.get("decl") is not None:
                raise ValueError("pass either schema= or decl=, not both")
            from arche.declare import schema as _load

            kwargs["decl"] = _load(schema)
    return kwargs


def _compare(a, b, *, entity: str = "person", **kwargs):
    """The dispatch behind :func:`compare`; see there."""
    if entity != "person":
        if entity not in ENTITY_PACKS:
            raise ValueError(
                f"no entity pack named {entity!r}; have "
                f"{', '.join(sorted(ENTITY_PACKS))}. Pass comparators= to "
                "reconcile(...) for a schema arche does not ship."
            )
        if not (isinstance(a, dict) and isinstance(b, dict)):
            raise TypeError(
                f"compare(entity={entity!r}) expects two dict records; got "
                f"{type(a).__name__} and {type(b).__name__}. The pack engine "
                "scores declared fields, so it needs the fields."
            )
        return _compare_via_pack(a, b, entity, **kwargs)

    from arche.resolve.coreference import (
        coref_documents,
        coref_from_pipeline,
        coref_references,
    )

    if hasattr(a, "detections") and hasattr(b, "detections"):
        return coref_from_pipeline(a, b, **kwargs)
    # Plain records reach the deterministic core the same way a structured
    # source does anywhere else in arche — through `Reference.from_record`,
    # which is already declaration-aware. Rejecting dicts here while
    # `reconcile` required them was the seam that made one question look like
    # two different libraries.
    if isinstance(a, dict) and isinstance(b, dict):
        from arche.canonical import Reference as _Reference

        decl = kwargs.get("decl")
        return coref_references(
            _Reference.from_record(a, decl=decl),
            _Reference.from_record(b, decl=decl),
            **kwargs,
        )
    if hasattr(a, "attributes") and hasattr(b, "attributes"):
        return coref_references(a, b, **kwargs)
    if isinstance(a, str) and isinstance(b, str):
        return coref_documents(a, b, **kwargs)
    # Names the shapes, not the function: `pairwise` forwards here, and an
    # error naming a function the caller did not call is a small cruelty.
    raise TypeError(
        f"expects two dicts, two Results, two References, or two strings; "
        f"got {type(a).__name__} and {type(b).__name__}"
    )


# What each comparator kind is actually doing, in the one sentence somebody
# looking at a field list needs. Not documentation of the algorithm — a reason
# the field is in the pack at all.
COMPARATOR_NOTES = {
    "name": "personal-name similarity, tolerant of spelling and of a dropped "
            "middle name",
    "placename": "place-name similarity, after the type word is set aside so "
                 "`General Hospital` and `General Clinic` are not near-matches "
                 "for sharing `General`",
    # Deliberately does NOT say "in these two lists". It said that, and it was
    # true only for a pack without a shipped table. For `place`, `organisation`
    # and `artist` the population is a shipped corpus, and the difference is the
    # whole reason the same pair can be `match` under one pack and `review`
    # under another. A caller told rarity came from their own two lists has no
    # way to predict that, and no reason to look for `frequency_table` below.
    "tftoken": "how rare the shared words are in this pack's reference "
               "population (see `frequency_table`). Agreeing on an ordinary "
               "word is not evidence; agreeing on a rare one is",
    "type": "the facility or organisation type, compared as a category rather "
            "than as text",
    "date": "a date, at whatever precision each side states. A year against a "
            "full date agrees on the year and claims nothing more",
    "id": "an exact identifier. Strong when it agrees",
    "code": "a product or model code",
    "spec": "a specification drawn out of the name, such as a capacity or size",
    "premises": "whether two addresses name the same door: the unit, plot or street "
                "number, compared on its own. Two different units on one estate share "
                "nearly all their address text, so this is the only part that separates "
                "them",
    "house_number": "how the house numbers of two addresses on one road stand: agree, "
                    "one missing, one inside the other's range, or different. Silent "
                    "when they are not on one road",
    "tokenset": "how much of the shorter text is also in the longer one, as a bag of "
                "words. Order- and length-tolerant, for long titles and descriptions",
    "rival": "whether each side names something distinctive the other does "
             "not. Two listings that each carry their own rare identifier "
             "are identifying different things. It can only hold a pair "
             "back, never push one up",
    "designator": "whether two names state different unit labels -- A102 "
                  "against A103, Geregu I against Geregu II. Silent when "
                  "either name states none. It can only hold a pair back",
    "country": "whether two names name different countries -- Birds Eye UK "
               "against Birds Eye Ireland. Silent when either names none. It "
               "can only hold a pair back",
    "group_words": "whether two company names differ in a word groups use to "
                   "name their companies apart -- Holdings, Services, "
                   "Properties -- or in a closing letter. It can only hold a "
                   "pair back",
    "differing_words": "whether each of two company names has a word the other "
                       "lacks -- Ministry of Health against Ministry of "
                       "Agriculture -- setting aside joining words, legal forms, "
                       "country words, codes and spelling variants. Silent when "
                       "one name only leaves words out. It can only hold a pair back",
    "postcode": "whether two postal codes agree -- same code, same district, "
                "or different districts. Silent when either side has none. "
                "In the site pack it can only hold a pair back",
    "phone": "a phone number, normalised before comparison",
    "email": "an email address",
    "address": "a postal address, compared by its parts",
    "category": "a declared class, compared exactly",
    "legal_form": "the legal form a name declares (Ltd, Plc, LLP, a business "
                  "name), compared on its own. A Ltd and an LLP are different "
                  "legal persons. It can hold a pair back, and says nothing "
                  "when either side states no form",
    "geo":"distance between two coordinates",
    "containment": "whether one administrative path contains the other",
}


def compare_names(name_a, name_b, priors=None):
    """Compare two names: returns ``(similarity, u_probability)``.

    Re-exported from :mod:`arche.resolve._matcher`, which is private. The
    function itself was always public-shaped — no leading underscore, a stable
    signature, a documented return — but reaching it meant importing through a
    private module, and anything that did so froze that module's name.

    `arche-mcp` did exactly that. Publishing it would have meant arche-core
    could no longer rename its own private module without breaking a released
    artifact, and a pin does not protect against that because a patch release
    could do it.
    """
    from arche.resolve._matcher import compare_names as _compare_names

    return _compare_names(name_a, name_b, priors)


# What each pack is FOR, in the one line somebody choosing between them needs.
#
# Added after watching a model answer "are General Hospital and General Hospital
# the same place?" by reaching for the `organisation` pack. It got `match` at
# distinctive_max 0.862. The `place` pack gives `review` at 0.564, because its
# frequency table knows `general` and `hospital` are ordinary facility words and
# the person and organisation tables do not.
#
# The engine refused correctly. The caller never reached the engine that would
# refuse. A pack list with no statement of purpose lets a chooser pick the pack
# whose vocabulary happens to flatter the answer, which is the failure this
# project exists to prevent, arriving one level above where it was defended.
ENTITY_PACK_PURPOSE: dict[str, str] = {
    "person": "people: names, dates of birth, national IDs, phone, email, address",
    "person_typos": "people, as `person`, where names are often misspelt: a token spelled "
                    "alike counts. EXPERIMENTAL",
    "place": "physical locations: facilities, buildings, sites, addresses and "
             "coordinates. Use this for anything you would visit or deliver to, "
             "including hospitals, schools and clinics",
    "organisation": "legal and institutional bodies: companies, agencies, "
                    "registered entities, by name and registration id",
    "organization": "alias of `organisation`",
    "legal_entity": "companies on a register (Companies House, a business registry), "
                    "where the address is a registered office: it supports a match "
                    "and never holds one back. EXPERIMENTAL",
    "artist": "performing artists and recording names, including aliases and "
              "stage names",
    "product_electronics": "electronic products, by model code and specification",
    "product_home_goods": "furniture, bedding, rugs and decor, by variant attributes: size, "
                          "colour, material, shape and length. Use this rather than "
                          "`product_electronics` for anything without a model code",
    "product_grocery": "supermarket groceries, by brand and net contents: a 200g pack and "
                       "a 500g pack of one item are two products",
}


def describe_pack(entity: str) -> dict:
    """What an entity pack reads, and what it does with each field.

    Written for somebody about to hand records to `reconcile` and wondering
    which columns will be used. The answer is derivable from the pack itself, so
    it is derived rather than maintained as prose that goes stale the first time
    a comparator is added — the `person` pack gained a date comparator in
    0.5.0a1 and any hand-written list would already have been wrong.

    The important thing it says is what happens to everything else. A field the
    pack does not name is **ignored, not rejected**: no error, no warning, no
    effect on the score. That is the right behaviour — records arrive with
    columns that are nobody's business here — but it is silent, and silent is
    how somebody spends an afternoon wondering why `occupation` changed nothing.
    """
    packs = ENTITY_PACKS
    if entity not in packs:
        raise ValueError(
            f"unknown entity pack {entity!r}; available: "
            f"{', '.join(sorted(packs))}")

    by_field: dict[str, dict] = {}
    for comparator in packs[entity]:
        kind = comparator.get("kind", "")
        if kind == "geo":
            # Geo names its columns differently: two of them, and not under
            # `field`. Presented as the pair it is.
            field = f"{comparator.get('lat', 'lat')} + {comparator.get('lon', 'lon')}"
        else:
            field = comparator.get("field", "")
        if not field:
            continue
        entry = by_field.setdefault(field, {
            "field": field, "kinds": [], "weight": 0.0,
            "notes": [], "refutes": False})
        entry["kinds"].append(kind)
        entry["weight"] += float(comparator.get("weight", 0.0) or 0.0)
        note = COMPARATOR_NOTES.get(kind)
        if note and note not in entry["notes"]:
            entry["notes"].append(note)
        if comparator.get("refutes_below") is not None:
            # Asymmetric: disagreement here can pull a pair down into review.
            # It never pushes one up, and it never reaches `no_match`.
            entry["refutes"] = True
        if kind == "geo":
            for key in ("decay_km", "veto_km"):
                if comparator.get(key) is not None:
                    entry.setdefault("geo", {})[key] = comparator[key]

    fields = sorted(by_field.values(), key=lambda f: (-f["weight"], f["field"]))
    return {
        "entity": entity,
        # What it is for, so a caller choosing between packs has something to
        # choose on. The field list says what it reads, never what it is about.
        "purpose": ENTITY_PACK_PURPOSE.get(entity, ""),
        # Which population rarity is measured against, which is the thing most
        # likely to surprise a caller comparing packs. Two records reading
        # `General Hospital` are `review` under `place` (a facility gazetteer
        # knows `hospital` is 1-in-57) and `match` under `organisation` (a
        # legal-entity registry has seen it eleven times). Same strings, same
        # score, different population -- and nothing else in this dict says so.
        #
        # `None` is not "no rarity check". It means the table is built from the
        # two lists handed to `reconcile`, so a small pair cannot know that any
        # of its own tokens are ordinary and everything reads as rare.
        "frequency_table": _PACK_TF_DOMAIN.get(entity),
        "fields": fields,
        # The names a caller can put on a record and have read. Flattened for
        # the common case of "is this column used?".
        "field_names": sorted(
            name
            for entry in fields
            for name in (entry["field"].split(" + ") if " + " in entry["field"]
                         else [entry["field"]])),
        "ignores_everything_else": True,
    }


def describe_packs() -> dict[str, dict]:
    """Every pack, described. For a picker that has to explain its options."""
    return {name: describe_pack(name) for name in sorted(ENTITY_PACKS)}


#: Records at and above this count are scored by a shipped Splink recipe when
#: ``backend="auto"`` and one exists for the entity; below it, by arche's own
#: engine. Measured on the generated supplier world (the size-floor script
#: ships with the `arche-synthetic` generator):
#: at 444 and 1,215 records the two are level on false merges (2 vs 5, 39 vs
#: 47) and the engine is the one with no threshold to choose; at 3,081 the
#: engine's false merges go to 456 against Splink's 49, and at 6,144 to 917
#: against 103. The floor sits under the point where the engine's precision
#: turns. It is a precision floor, not a runtime one: the engine's runtime
#: used to be the other reason (nine hours at 6,144 records) until the
#: per-pair recomputation was memoised on 2026-09-19 -- the same sweep now
#: runs in 70 s at 6,144 records (52 s at 3,081 against Splink's 9 s; the
#: numbers are recorded in the 0.9.0 changelog entry).
AUTO_SPLINK_FLOOR = 1_000


def _choose_backend(list_a, list_b, entity, kwargs) -> tuple[str, dict]:
    """What ``backend="auto"`` picks, and why -- the why goes in the pins.

    Splink only when every one of these holds: it is installed; the entity has
    a shipped recipe; the records carry that recipe's columns; the batch is
    at or above :data:`AUTO_SPLINK_FLOOR`; and no external candidates were
    supplied (the Splink path generates its own). Otherwise arche's engine.
    Never ``"derive"``: auto chooses between two measured configurations, not
    an inferred one.
    """
    import importlib.util

    from arche.resolve.recipes import RECIPE_CHAIN, RECIPES

    size = len(list_a) if list_a is list_b else len(list_a) + len(list_b)
    why = {"floor": AUTO_SPLINK_FLOOR, "records": size}

    def arche(reason: str) -> tuple[str, dict]:
        return "arche", {**why, "chosen": "arche", "reason": reason}

    if "candidate_pairs" in kwargs or "candidate_pins" in kwargs:
        return arche("external candidates supplied; the arche engine consumes them")
    if kwargs.get("retrieve") is not None:
        return arche("an encoder was supplied; the arche engine adds its candidates")
    if kwargs.get("min_gap") or "block_keep" in kwargs:
        return arche("min_gap and block_keep are options of the arche engine")
    if size < AUTO_SPLINK_FLOOR:
        return arche(f"{size} records is below the floor of {AUTO_SPLINK_FLOOR}")
    chain = RECIPE_CHAIN.get(entity or "")
    if not chain:
        single = RECIPES.get(entity or "")
        chain = (single,) if single is not None else ()
    if not chain:
        return arche(f"no shipped Splink recipe for entity {entity!r}")
    recipe = chain[0]
    if not recipe.auto:
        return arche(f"recipe {recipe.name} exists but the engine won its benchmark; "
                     f"pass splink_settings=recipes.PRODUCT to use it deliberately"
                     if entity == "product_electronics" else
                     f"recipe {recipe.name} is not enabled for auto")
    if importlib.util.find_spec("splink") is None:
        return arche("splink is not installed (arche-core[resolve])")
    # Try each recipe for this entity and take the first the records fit. The
    # last failure is the one reported, because it is the most specific.
    fitted, last = None, None
    for candidate in chain:
        if not candidate.auto:
            continue
        try:
            candidate.check(list_a, side="list_a")
            candidate.check(list_b, side="list_b")
        except ValueError as exc:
            last = exc
            continue
        fitted = candidate
        break
    recipe = fitted or recipe
    try:
        if fitted is None:
            raise last or ValueError("no recipe fits")
    except ValueError as exc:
        # The records are not in the recipe's schema -- a `name` blob where
        # the recipe reads given_name and surname. The engine reads blobs.
        return arche(f"records do not carry the recipe's columns: {exc}")
    return "splink", {**why, "chosen": "splink",
                      "reason": f"{size} records at or above the floor, recipe "
                                f"{recipe.name} fits the records",
                      "recipe": recipe.name}


def reconcile(list_a, list_b, comparators: list[dict] | None = None, *,
              entity: str | None = None, tf=None, decl=None, schema=None, store=None, **kwargs):
    """Link two lists of records: which of these are the same thing?

    The batch question, the counterpart to :func:`compare`. Returns the
    edges, the blocking diagnostics and the run pins.

    ``comparators`` is positional so that callers of the lower-level engine
    -- which this function used to sit above under a second name -- keep
    working unchanged. Handed the same comparators, the two produce
    byte-identical output including ``decision_id``; the only thing this
    adds is ``entity=`` pack lookup and declaration handling.

    Pass ``entity=`` to use a canned comparator pack (:data:`ENTITY_PACKS`),
    or bring explicit ``comparators=`` for your own schema. When the pack uses
    a ``tftoken`` comparator and no ``tf`` is given: packs with a shipped
    population table (``artist``) load it; other packs self-calibrate a table
    over both lists' text. Pass ``tf="default"`` (person table) or a domain
    name (``tf="artist"``) to choose explicitly. Delegates to
    :func:`~arche.resolve.reconcile.reconcile`.

    Every returned edge carries a ``decision_id`` hashed over the evidence and
    the run's ``pins`` (which include the declaration pin when ``decl=`` is
    used, and the tf table's provenance); sign edges with
    :func:`arche.resolve.reconcile.sign_edges`.

    ``backend`` defaults to ``"auto"``: arche's own engine below
    :data:`AUTO_SPLINK_FLOOR` records, and above it a shipped Splink recipe
    (:mod:`arche.resolve.recipes`) when the entity has one, Splink is
    installed, and the records carry the recipe's columns -- otherwise the
    engine again. The choice and its reason are returned as
    ``result["backend"]`` -- on the result, not in the pins, because which
    scorer ran is already pinned and hashed into every decision id, while
    *why it was chosen* names the batch size and must not move an id. A ``person`` caller with
    one ``name`` blob stays on the engine at every size; the recipe reads
    ``given_name`` and ``surname``, because that split is where Splink's
    recall comes from.

    ``backend="arche"`` is the engine regardless of size. ``backend="splink"``
    is Splink regardless of size, and requires ``splink_settings=``: a
    :class:`~arche.resolve.recipes.Recipe`, a ``SettingsCreator`` you wrote,
    or the string ``"derive"`` (infers one from the pack, warns, best-effort).
    See :mod:`arche.resolve._splink_backend` for why arche does not infer one
    by default.

    ``candidate_pairs=`` and ``candidate_pins=`` accept externally retrieved
    candidates on the default arche backend. Each candidate names ``a_id`` and
    ``b_id`` and may include a route and retrieval score; the pins describe the
    retrieval system and are included in each decision. Splink candidate
    generation remains configured through its ``SettingsCreator``.

    ``store=`` records every edge, and both lists, in a
    :class:`arche.ledger.Ledger`, so an edge can be looked up by its
    ``decision_id`` and replayed against the exact batch it was scored in.

    ``names_field="names"`` (EXPERIMENTAL) scores each of a record's other
    names as a candidate of its own: a list of strings, or of dicts with
    ``name`` and ``kind`` (``former``, ``acronym``, ...). The record's other
    fields are shared, and blocking and ``retrieve=`` see every name. One edge
    per record pair is returned, the best, with ``matched_name`` saying which
    name on each side matched and its kind (``"name"`` is the record's own).
    The kind is reported, never scored: a match through a former name is a
    match. The field name is pinned. Runs on the arche engine only.

    ``graph=`` (EXPERIMENTAL) reads an identity graph (:mod:`arche.identity`)
    before matching: each record finds its entity, by its id or by a name only
    one entity has, and gains that entity's names (former names, acronyms,
    pseudonyms) as ``names_field``; the graph's assertions between records in
    the two lists join ``known``. After matching, a ``match`` made on a name
    that another entity in the graph used to have (a company renamed, and its
    old name taken by another) becomes ``review``, with ``graph_check`` naming
    those entities; a pair a person settled as ``same`` is left alone. The
    graph's content hash is pinned, and ``result["identity_graph"]`` says how
    many records it placed and how, and how many matches it sent to review.

    ``known={"same": [...], "not_same": [...]}`` (EXPERIMENTAL) applies pairs
    a person or an official source has settled, each ``{"a": id, "b": id}``
    plus anything that says who and why (``source``, ``by``). A ``not_same``
    pair is held back as far as ``no_match``, which no comparator can do; a
    ``same`` pair is a ``match`` and keeps the score the comparators gave it
    (scored with no floor when the engine dropped it). The edge carries
    ``known`` with the reason. A pair in both lists raises ``ValueError``;
    pairs naming an id not in the lists are returned in
    ``result["known"]["unknown_ids"]``. A content hash of the pairs is pinned.

    ``graph=`` also takes a dict of rows, a ``.json`` or ``.duckdb`` file, or an RDF file
    (:func:`arche.identity.load_graph`).

    ``ask=`` (EXPERIMENTAL) asks a language model to settle the records left in
    review: ``"ollama/qwen2.5:7b-instruct"``, ``"anthropic/claude-haiku-5-5"``,
    an :class:`arche.llm.LLMConfig`, or a callable from chat messages to text.
    For each record with no match and a ``review`` edge, it picks one candidate,
    ``none`` or ``not sure``; with ``graph=`` it also sees each candidate's
    former names, how crowded its address is and its ownership links, which
    halved a model's wrong matches in a fixed test. Edges it settled carry
    ``asked``; ``result["asked"]`` counts the answers; the model is pinned.
    **Unless it is an Ollama on this machine, the records are sent to the
    provider.** A batch decided this way is stored but not replayed.

    With neither, nothing changes: the same edges and decision ids as before.

    Examples
    --------
    >>> from arche.resolve import reconcile
    >>> left = [{"id": "doc-1", "name": "Federal Ministry of Health"}]
    >>> right = [{"id": "ngpb:health", "name": "Federal Ministry of Health and Social Welfare",
    ...           "names": [{"name": "Federal Ministry of Health", "kind": "former"}]}]
    >>> result = reconcile(left, right, entity="legal_entity", names_field="names")
    >>> (edge,) = result["matches"]
    >>> right_name = edge["matched_name"].get("b")
    >>> edge["decision"], right_name.get("kind")
    ('match', 'former')
    """
    decl = _schema_to_decl({"schema": schema, "decl": decl})["decl"]
    ask = kwargs.pop("ask", None)
    if kwargs.get("graph") is not None:
        from arche.identity import load_graph

        kwargs["graph"] = load_graph(kwargs["graph"])
    if ask is not None:
        from arche.llm import as_config

        ask = as_config(ask)
        from arche.resolve._ask import describe as describe_ask

        kwargs["extra_pins"] = {**(kwargs.get("extra_pins") or {}),
                                "ask": describe_ask(ask, entity, kwargs.get("graph") is not None)}
    result = _reconcile(list_a, list_b, comparators, entity=entity, tf=tf,
                        decl=decl, **kwargs)
    if ask is not None:
        from arche.ids import edge_decision_id
        from arche.resolve._ask import ask_review

        id_field = kwargs.get("id_field", decl.id_field if decl is not None else "id")
        if callable(ask):
            call = ask
        else:
            from arche.llm.providers import complete

            def call(messages, config=ask):
                return complete(config, messages)

        result["asked"] = ask_review(result["matches"], list_a, list_b, call, entity=entity,
                                     graph=kwargs.get("graph"), id_field=id_field,
                                     name_field=kwargs.get("retrieve_field", "name"))
        for edge in result["matches"]:
            if "asked" in edge:
                edge["decision_id"] = edge_decision_id(edge, result["pins"])
    if store is not None:
        # A model's answer cannot be replayed: ``ask`` is stored by name only, as unreplayable.
        store.record_batch(result, list_a, list_b, call=_batch_call(
            comparators, entity=entity, tf=tf, decl=decl, ask=ask, **kwargs))
    return result


def _batch_call(comparators, **kwargs) -> dict:
    """The arguments a batch verb was called with, as the ledger stores them."""
    call = {"comparators": comparators, **kwargs}
    return {k: v for k, v in call.items() if v is not None}


def _reconcile(list_a, list_b, comparators: list[dict] | None = None, *,
               entity: str | None = None, tf=None, decl=None, **kwargs):
    """The engine dispatch behind :func:`reconcile`; see there."""
    extra_pins = dict(kwargs.pop("extra_pins", None) or {})
    false_merge_cost = kwargs.pop("false_merge_cost", None)
    names_field = kwargs.pop("names_field", None)
    known = kwargs.pop("known", None)
    graph = kwargs.pop("graph", None)
    graph_summary = None
    if graph is not None:
        from arche.identity._use import apply_graph

        list_a, list_b, names_field, known, graph_summary = apply_graph(
            graph, list(list_a), list(list_b), names_field=names_field, known=known,
            id_field=kwargs.get("id_field", decl.id_field if decl is not None else "id"),
            name_field=kwargs.get("retrieve_field", "name"))
        extra_pins["identity_graph"] = graph_summary["pin"]
        extra_pins["graph_checks"] = "name_changed_hands@1"
    if names_field is not None or known:
        result = _reconcile_names_known(list_a, list_b, comparators, entity=entity, tf=tf,
                                        decl=decl, names_field=names_field, known=known,
                                        extra_pins=extra_pins,
                                        false_merge_cost=false_merge_cost, **kwargs)
        if graph_summary is not None:
            from arche.identity._checks import check_matches
            from arche.ids import edge_decision_id

            sent = check_matches(graph, result["matches"], list_a, list_b,
                                 id_field=graph_summary["id_field"],
                                 name_field=graph_summary["name_field"])
            for edge in result["matches"]:
                if "graph_check" in edge:
                    edge["decision_id"] = edge_decision_id(edge, result["pins"])
            result["identity_graph"] = {
                **{k: v for k, v in graph_summary.items() if k not in ("id_field", "name_field")},
                "sent_to_review": sent}
        return result
    # Read early: the token-frequency work below is arche's own scoring input,
    # and a backend that does not consume it must not pin one. Splink applies
    # term frequency inside its own name comparisons, so building a table here
    # and naming it in the pin would claim an input the decision never saw.
    backend = kwargs.pop("backend", None)
    if backend == "splink" and (
        "candidate_pairs" in kwargs or "candidate_pins" in kwargs or "retrieve" in kwargs
    ):
        raise ValueError(
            "candidate_pairs and retrieve are currently supported by the default arche "
            "backend only; use backend='arche' or configure candidate "
            "generation in your Splink SettingsCreator"
        )
    tf_provenance: str | None = None
    if isinstance(tf, str):
        tf_provenance = _shipped_tf_pin(tf)
    elif tf is not None:
        tf_provenance = _provided_tf_pin(tf)
    if decl is not None:
        # A declaration IS a user-defined entity pack: generated comparators,
        # its own id_field and tf defaults. Explicit args still win.
        if entity is not None:
            raise ValueError("pass either decl= or entity=, not both")
        if comparators is None:
            comparators = decl.comparators()
        kwargs.setdefault("id_field", decl.id_field)
        extra_pins.setdefault("declaration", decl.pin())
        if tf is None and decl.tf is not None:
            tf = decl.tf
            tf_provenance = (_shipped_tf_pin(tf) if isinstance(tf, str)
                             else "provided")
    if comparators is None:
        if entity is None:
            # One exception: `backend="splink"` with the caller's own
            # `SettingsCreator` needs no pack at all. The settings already say
            # what to compare and how, and demanding a comparator pack besides
            # would be asking for a second description of the same thing.
            # `splink_settings="derive"` does need one and says so itself.
            if backend == "splink" and kwargs.get("splink_settings") is not None:
                return _splink(list_a, list_b, None, extra_pins, kwargs)
            raise ValueError(
                f"pass entity= (one of {sorted(ENTITY_PACKS)}), decl=, or "
                "explicit comparators="
            )
        try:
            comparators = ENTITY_PACKS[entity]
        except KeyError:
            raise ValueError(
                f"unknown entity pack {entity!r}; available: {sorted(ENTITY_PACKS)}"
            ) from None
    chosen: dict | None = None
    if backend in (None, "auto"):
        backend, chosen = _choose_backend(list_a, list_b, entity, kwargs)
        # The choice is provenance of the RUN, not an input to any decision:
        # the same pair scored by the engine is the same decision whether the
        # caller asked for the engine or auto picked it, and the reason names
        # the batch size, which an unrelated record would change. So it goes
        # on the result, never into the pins the decision ids hash over. The
        # scorer itself is already in the pins (`engine`, `backend`,
        # `settings`), which is what a decision id must move with.
        if backend == "splink":
            from arche.resolve.recipes import RECIPES

            # The recipe `auto` fitted, not the entity's first one. With a
            # chain these differ, and handing Splink a configuration whose
            # columns the records lack is the bug this chain exists to fix.
            # `chosen` is the reason dict `auto` returned; it names the
            # recipe that actually fitted, which with a chain is not
            # necessarily the entity's first one.
            fitted_name = (chosen or {}).get("recipe")
            fitted = RECIPES.get(fitted_name) or RECIPES[entity]
            kwargs.setdefault("splink_settings", fitted)
            if false_merge_cost is not None and "threshold" not in kwargs:
                # A declared cost moves the operating point, so it is an input
                # to the decision and belongs in the pins beside the threshold
                # it produced -- two runs under different cost policies are not
                # the same decision.
                point, margin = fitted.operating_point(float(false_merge_cost))
                kwargs["threshold"] = point
                kwargs.setdefault("review_margin", margin)
                extra_pins["cost_policy"] = {
                    "false_merge_cost": float(false_merge_cost),
                    "threshold": round(point, 6),
                    "rule": "bayes: p > c/(1+c)",
                }
    if (backend == "arche"
            and tf is None
            and any(c.get("kind") == "tftoken" for c in comparators)):
        domain = _PACK_TF_DOMAIN.get(entity or "")
        if domain is not None:
            # This pack's population is not the lists being linked (a small
            # artist catalog miscalibrates itself) — use the shipped table,
            # falling back loudly if the data asset is absent.
            try:
                tf = TokenFrequencyTable.default(domain=domain)
                # Name the exact table, not just the domain. A rebuild changes
                # which tokens are rare, and rare tokens are both a comparator
                # input and a BLOCKING key — so a new table proposes a
                # different candidate set and can change a decision. That has
                # to be visible in the pin.
                tf_provenance = f"shipped:{domain}"
                if getattr(tf, "version", None):
                    tf_provenance += f"@{tf.version}"
                # The phrase table is a second scoring input and changes
                # decisions, so it is named in the pin too. A decision has to
                # say which data produced it, not merely which domain.
                phrases = getattr(tf, "phrases", None)
                if phrases is not None and getattr(phrases, "version", None):
                    tf_provenance += f"+phrases@{phrases.version}"
            except FileNotFoundError as exc:
                _warnings.warn(
                    f"shipped {domain!r} frequency table unavailable ({exc}); "
                    "self-calibrating over the two lists instead",
                    RuntimeWarning,
                    stacklevel=2,
                )
        if tf is None:
            # Self-calibrate distinctiveness over the lists being linked — the
            # designed reconcile path for a corpus-specific vocabulary.
            fields = {c["field"] for c in comparators if c.get("kind") == "tftoken"}
            texts = [str(r.get(f, "")) for r in [*list_a, *list_b] for f in fields]
            tf = TokenFrequencyTable.from_corpus(t for t in texts if t)
            # Name the table this run built, not merely the fact that it built
            # one. A self-calibrated table is computed FROM THE TWO LISTS, so
            # the same pair scored in two different batches gets two different
            # rarities and can get two different decisions. Measured on one
            # pair: `Ngozi Adeyemi` against `Ngozi Adeyemi Bello` scores 0.7135
            # and matches among twelve unrelated names, and 0.6608 and goes to
            # review among twelve other Adeyemis.
            #
            # Pinning the bare string `self-calibrated` said a table existed
            # and not which one, so both of those runs pinned identically while
            # disagreeing about the answer. That is the same fault the shipped
            # tables avoid by naming a digest, and it made `decision_id` claim
            # a reproducibility it did not have.
            #
            # With the digest the batch dependence is still real. It is now
            # VISIBLE: two decisions carrying different tf digests were scored
            # against different vocabularies and were never expected to agree.
            digest = _tf_digest(tf)
            tf_provenance = (f"self-calibrated@sha256:{digest}" if digest
                             else "self-calibrated")
    if tf_provenance is not None:
        extra_pins.setdefault("tf", tf_provenance)

    # Backend dispatch. The default is arche's own engine and stays that way;
    # `backend="splink"` swaps the SCORER and keeps everything arche puts around
    # it (evidence, refusal, pins, decision ids), returning the same result
    # shape so `review_pack`, `crosswalk_report` and the studio are unaffected.
    #
    # It is a different scoring model with different provenance: it trains
    # on the corpus, so its pins name a model and a corpus rather than a
    # comparator set alone. `auto` reaches for it only through a shipped,
    # benchmarked recipe and only above the size floor, and records the
    # reason in the pins; an explicit `backend="splink"` is the caller's own
    # decision and requires `splink_settings=`. arche will not infer a Splink
    # configuration from a comparator pack behind the caller's back: a pack
    # says "compare this as a name" and says nothing about column dtype, date
    # format or field cardinality, and inferring them measured worse than
    # arche's own engine. `splink_settings="derive"` opts into the inference
    # and warns.
    if backend == "arche":
        result = _reconcile_engine(list_a, list_b, comparators, tf=tf,
                                   extra_pins=extra_pins or None, **kwargs)
    elif backend == "splink":
        result = _splink(list_a, list_b, comparators, extra_pins, kwargs)
    else:
        result = None
    if result is not None:
        if chosen is not None:
            result["backend"] = chosen
        return result
    raise ValueError(
        f"unknown backend {backend!r}; available: 'auto' (default), 'arche', 'splink'"
    )


def _reconcile_names_known(list_a, list_b, comparators, *, entity, tf, decl, names_field,
                           known, extra_pins, false_merge_cost, **kwargs):
    """:func:`reconcile` with ``names_field=`` and/or ``known=``; see there.

    The engine scores as it always does. Before it, each record's other names
    become candidates of their own; after it, one edge per record pair is kept
    and settled pairs are applied. Both options are pinned, and decision ids
    are computed last, over the edges as returned.
    """
    from arche.ids import edge_decision_id
    from arche.resolve import _names_known as nk
    from arche.resolve.reconcile import hold_ambiguous

    backend = kwargs.pop("backend", None)
    if backend not in (None, "auto", "arche"):
        raise ValueError("names_field= and known= run on the arche engine; "
                         f"backend={backend!r} is not supported with them")
    id_field = kwargs.get("id_field", decl.id_field if decl is not None else "id")
    name_field = kwargs.get("retrieve_field", "name")
    settled = nk.normalise_known(known)
    unique_match = kwargs.pop("unique_match", False)
    pins = dict(extra_pins)
    if names_field is not None:
        if "candidate_pairs" in kwargs or "truth_pairs" in kwargs:
            raise ValueError("names_field= does not take candidate_pairs= or truth_pairs= yet")
        if kwargs.get("min_gap"):
            raise ValueError("names_field= does not take min_gap= yet")
        pins["names_field"] = names_field
    if known:
        pins["known"] = nk.known_pin(settled)

    def run(a, b, **over):
        return _reconcile(a, b, comparators, entity=entity, tf=tf, decl=decl,
                          backend="arche", extra_pins=pins,
                          false_merge_cost=false_merge_cost, **{**kwargs, **over})

    if names_field is not None:
        a_rows, origin_a = nk.expand(list(list_a), names_field=names_field,
                                     name_field=name_field, id_field=id_field)
        b_rows, origin_b = nk.expand(list(list_b), names_field=names_field,
                                     name_field=name_field, id_field=id_field)
    else:
        a_rows, b_rows, origin_a, origin_b = list(list_a), list(list_b), None, None
    engine_kw = {} if names_field is not None else {"unique_match": unique_match}
    result = run(a_rows, b_rows, **engine_kw)
    matches = result["matches"]
    if names_field is not None:
        matches = nk.collapse(matches, origin_a, origin_b)
        # Counted over names, not records: a record's own other names would be
        # its runner-up.
        result.pop("runner_up", None)
        if unique_match == "name_only":
            raise ValueError("names_field= does not take unique_match='name_only' yet")
        if unique_match:
            hold_ambiguous(matches)

    by_id_a = {repr(r.get(id_field, i)): r for i, r in enumerate(list_a)}
    by_id_b = {repr(r.get(id_field, j)): r for j, r in enumerate(list_b)}

    def score_pair(a_id, b_id):
        ra, rb = by_id_a.get(repr(a_id)), by_id_b.get(repr(b_id))
        if ra is None or rb is None:
            return None
        threshold = kwargs.get("threshold", 0.7)
        one = [ra], [rb]
        if names_field is not None:
            ea, oa = nk.expand(one[0], names_field=names_field, name_field=name_field,
                               id_field=id_field)
            eb, ob = nk.expand(one[1], names_field=names_field, name_field=name_field,
                               id_field=id_field)
            edges = nk.collapse(run(ea, eb, block=None, review_margin=threshold + 1)["matches"],
                                oa, ob)
        else:
            edges = run(*one, block=None, review_margin=threshold + 1)["matches"]
        if not edges:
            return None
        edge = edges[0]
        edge.pop("decision_id", None)
        return edge

    if known:
        matches = nk.apply_known(matches, settled, score_pair)
        result["known"] = {"unknown_ids": nk.unknown_ids(settled, set(by_id_a), set(by_id_b))}
    for edge in matches:
        edge["decision_id"] = edge_decision_id(edge, result["pins"])
    matches.sort(key=lambda m: -1.0 if m.get("score") is None else m["score"], reverse=True)
    result["matches"] = matches
    result["count"] = len(matches)
    return result


def dedupe(records, comparators: list[dict] | None = None, *,
           entity: str | None = None, tf=None, decl=None, schema=None, store=None, **kwargs):
    """Collapse one list: which of these records are the same thing?

    The third question, after :func:`compare` ("are these two the same?") and
    :func:`reconcile` ("which of these are the same as those?"). Returns the
    surviving edges, the clusters they imply, and the run pins.

    Not the same as ``reconcile(records, records)``, which answers a question
    nobody asked: joined to itself a list yields ``n`` self-pairs -- every
    record matching itself at 1.000 -- plus two mirrored edges for every real
    pair. Both are dropped here, so an edge is always a claim about two
    *different* records, made once.

    ``clusters`` are the transitive closure over ``match`` edges only.
    ``review`` never merges: an abstention that quietly collapsed two records
    would make the third outcome decorative.

    Every cluster declares how it is held together:

    ``"direct"``
        every pair of members was compared and matched. The cluster is a
        clique; nothing in it is taken on trust.
    ``"transitive"``
        at least one member pair was never directly judged the same. A matched
        B and B matched C, so all three are grouped -- but A and C may never
        have been compared, and if they were, they may not have matched. That
        is the classic way a dedupe run swallows two genuinely different
        records, so it is reported rather than hidden.

    Ids must be unique. Two records sharing one is not a duplicate to be
    found; it is a list that cannot say which record an edge refers to.
    """
    decl = _schema_to_decl({"schema": schema, "decl": decl})["decl"]
    id_field = kwargs.get("id_field", "id")
    # Positions, resolved exactly the way the engine resolves them, so the
    # ordering below refers to the same identities the edges carry.
    identities = [r.get(id_field, i) for i, r in enumerate(records)]
    order: dict = {}
    for position, identity in enumerate(identities):
        try:
            seen = identity in order
        except TypeError:  # an unhashable id: a dict or list in the id column
            raise ValueError(
                f"record {position} has an unhashable {id_field}={identity!r}; "
                "dedupe needs an id it can compare"
            ) from None
        if seen:
            raise ValueError(
                f"duplicate {id_field}={identity!r} at positions "
                f"{order[identity]} and {position}. Deduplication reports which "
                "records are the same thing, so it has to be able to tell them "
                "apart first -- two records sharing an id make every edge "
                "between them ambiguous. Give each row a distinct id, or drop "
                f"{id_field}= and let position identify them."
            )
        order[identity] = position

    run = _reconcile(records, records, comparators, entity=entity, tf=tf,
                     decl=decl, **kwargs)

    # One edge per unordered pair, and none from a record to itself. `order` is
    # consulted rather than comparing ids directly because ids need not be
    # orderable; positions always are.
    edges = [m for m in run["matches"] if order[m["a_id"]] < order[m["b_id"]]]

    matched = [(m["a_id"], m["b_id"]) for m in edges if m["decision"] == "match"]
    clusters = _clusters(identities, matched)
    if store is not None:
        store.record_batch(
            {"matches": edges, "pins": run["pins"], "blocking": run["blocking"]},
            records, records, verb="dedupe",
            call=_batch_call(comparators, entity=entity, tf=tf, decl=decl, **kwargs),
        )
    return {
        "matches": edges,
        "count": len(edges),
        "clusters": clusters,
        "cluster_count": len(clusters),
        "review": [m for m in edges if m["decision"] == "review"],
        "pins": run["pins"],
        "blocking": run["blocking"],
    }


def _clusters(identities: list, matched: list[tuple]) -> list[dict]:
    """Transitive closure over matched pairs, with how each group is held.

    Singletons are included. A record that matched nothing is a finding --
    it is the answer "this one is unique" -- and dropping it would leave the
    output impossible to line up against the input.
    """
    parent = {identity: identity for identity in identities}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in matched:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[root_b] = root_a

    groups: dict = {}
    for identity in identities:
        groups.setdefault(find(identity), []).append(identity)

    direct = {frozenset(pair) for pair in matched}
    out = []
    for members in groups.values():
        size = len(members)
        # A clique means every member pair was compared and matched. Anything
        # less and some pair is grouped on a chain rather than on evidence.
        pairs_needed = size * (size - 1) // 2
        pairs_present = sum(
            1
            for i, a in enumerate(members)
            for b in members[i + 1:]
            if frozenset((a, b)) in direct
        )
        out.append({
            "members": members,
            "size": size,
            "held_together_by": (
                "direct" if pairs_present == pairs_needed else "transitive"
            ),
        })
    out.sort(key=lambda c: (-c["size"], str(c["members"][0])))
    return out


#: One line per verb: the question it answers, and what it hands back.
#:
#: Written out rather than derived from docstrings because this is the text an
#: agent chooses on, and a docstring's first line is written for a human who
#: has already decided to read it. These are written for a reader deciding
#: which of four to call.
_VERBS: dict[str, dict[str, str]] = {
    "compare": {
        "question": "Are these two the same thing?",
        "takes": "two records (or two documents, or two references)",
        "returns": "a Receipt: identity, action, the evidence, and a "
                   "reproducible decision_id",
    },
    "reconcile": {
        "question": "Which of these are the same as those?",
        "takes": "two lists of records",
        "returns": "edges, blocking diagnostics and run pins",
    },
    "dedupe": {
        "question": "Which of these are the same thing?",
        "takes": "one list of records",
        "returns": "edges plus clusters, each saying whether it is held "
                   "together directly or transitively",
    },
    "find": {
        "question": "Which of these is this one?",
        "takes": "one record, and a list to look in",
        "returns": "a verdict of found / ambiguous / not_found, and when "
                   "ambiguous, the fields that would break the tie",
    },
}


def describe(entity: str | None = None) -> dict:
    """What arche can be asked, and about what.

    Built for a caller deciding what to do next -- typically an agent, which is
    why it is a data structure rather than prose. Names the four verbs, the
    entity packs, and for each pack the fields it reads and what each
    comparator is actually doing.

    Pass ``entity`` for one pack instead of all of them.

    The verb list is the point. Before this surface was tightened there were
    eight overlapping ways to ask three questions -- ``pairwise``, ``match``,
    ``crosswalk``, ``link``, ``resolve_entities``, ``resolve_places``,
    ``resolve_identity_records``, ``group_by_identity`` -- and no way to tell
    from their names which one to reach for. Four named questions can be chosen
    between; eight overlapping ones cannot.
    """
    packs = ({entity: describe_pack(entity)} if entity is not None
             else describe_packs())
    return {
        "verbs": _VERBS,
        "entities": sorted(packs),
        "packs": packs,
        "comparators": dict(COMPARATOR_NOTES),
        "outcomes": {
            "match": "the evidence supports one entity",
            "review": "a human should look; NOT a weak match, and never "
                      "merged automatically",
            "different": "the evidence does not support one entity",
        },
        "note": (
            "Scores are not comparable across verbs: `compare` on a person "
            "sums log-odds, the pack engine takes a weighted mean. Every "
            "receipt pins the engine that issued it -- read the verdict, and "
            "read the score only against others from the same engine."
        ),
    }


#: How close the runner-up may be before a top hit stops being an answer.
#:
#: Not a tuned constant -- a statement about what a score means. `reconcile`
#: scores a pair on its own, so two candidates at 0.85 and 0.84 are two records
#: the evidence cannot separate, not a winner and a loser. Returning the top one
#: would be arche inventing a distinction its own comparators did not find.
#:
#: 0.05 is deliberately generous. Being told "these two, and here is what would
#: tell them apart" costs a glance; picking wrong writes a false identity into a
#: master list, and that is the failure this library exists to avoid.
AMBIGUITY_MARGIN = 0.05


def find(query: dict, within: list[dict], comparators: list[dict] | None = None, *,
         entity: str | None = None, tf=None, decl=None, schema=None,
         ambiguity_margin: float = AMBIGUITY_MARGIN, store=None, **kwargs):
    """Which of these is this one?

    The lookup question: you hold one record -- a supplier read off an invoice,
    a facility from a survey -- and you want the entry it refers to in a list
    you already have. :func:`compare` answers it for a named pair,
    :func:`reconcile` for two lists, :func:`dedupe` for one; none of them
    answers it for one record against many.

    Returns a verdict, not a ranking:

    ``"found"``
        one candidate matched, and nothing else came close.
    ``"ambiguous"``
        two or more candidates are within ``ambiguity_margin`` of each other.
        ``would_resolve`` says what evidence would separate them. **This is not
        a match.** Taking the top row here is how a wrong supplier gets written
        into a master list, and it is indistinguishable from a correct answer
        afterwards.
    ``"not_found"``
        nothing matched. Reported separately from ``"ambiguous"`` because they
        call for opposite actions: create a new entity, versus go and look.

    ``candidates`` always carries what was actually compared, best first, so a
    caller who disagrees with the verdict can see the same evidence it saw.
    """
    decl = _schema_to_decl({"schema": schema, "decl": decl})["decl"]
    id_field = kwargs.get("id_field", "id")
    run = _reconcile([query], within, comparators, entity=entity, tf=tf,
                     decl=decl, **kwargs)
    if store is not None:
        store.record_batch(run, [query], within, verb="find", call=_batch_call(
            comparators, entity=entity, tf=tf, decl=decl, **kwargs))
    edges = sorted(run["matches"], key=lambda m: m["score"], reverse=True)
    by_id = {r.get(id_field, i): r for i, r in enumerate(within)}

    matches = [e for e in edges if e["decision"] == "match"]
    result = {
        "query": query,
        "candidates": edges,
        "pins": run["pins"],
        "blocking": run["blocking"],
    }

    if not matches:
        # Nothing cleared the bar. Anything that was surfaced is a near miss
        # worth showing -- it is the difference between "no such supplier" and
        # "one that nearly fits, go and look".
        result["verdict"] = "not_found"
        result["match"] = None
        result["reason"] = (
            f"no candidate reached `match`; {len(edges)} were compared and "
            "scored below it" if edges else
            "no candidate was comparable to the query"
        )
        return result

    best = matches[0]
    rivals = [e for e in matches[1:]
              if best["score"] - e["score"] <= ambiguity_margin]
    if rivals:
        result["verdict"] = "ambiguous"
        result["match"] = None
        result["rivals"] = [best, *rivals]
        result["reason"] = (
            f"{len(rivals) + 1} candidates within {ambiguity_margin} of each "
            f"other (top score {best['score']}); the evidence does not "
            "separate them"
        )
        # And what would. Named fields the caller can go and fetch, not a
        # list of everything absent.
        result["would_resolve"] = _what_separates(
            result["rivals"], query, by_id, id_field)
        return result

    result["verdict"] = "found"
    result["match"] = best
    result["reason"] = f"one candidate matched at {best['score']}"
    return result


def _what_separates(rivals, query, by_id, id_field):
    """Fields that would break the tie, most discriminating first.

    Deliberately NOT :func:`would_resolve`. That answers "what would settle
    this pair", and in an ambiguous lookup every tied pair has already settled
    -- asked here it replies "already resolved", which is true and useless. The
    question an ambiguous lookup actually poses is different: not *is this a
    match* but *which of these matches is it*, and that is answered by the
    fields on which the tied candidates disagree.

    A field qualifies when the candidates give different values for it and the
    query gives none. Both halves matter. A field the candidates share cannot
    separate them however well populated it is, and a field the query already
    states has had its chance and did not.
    """
    records = [by_id.get(edge["b_id"], {}) for edge in rivals]
    fields: set = set()
    for record in records:
        fields |= set(record)
    fields.discard(id_field)

    scored = []
    for field in sorted(fields):
        if str(query.get(field, "") or "").strip():
            continue  # the query states it; it did not separate them
        values = {
            str(record.get(field, "") or "").strip().lower()
            for record in records
        }
        values.discard("")
        if len(values) > 1:
            # More distinct values means a cleaner split between the rivals.
            scored.append((len(values), field))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [field for _, field in scored]


#: Old spellings, each mapped to the verb that replaced it.
#:
#: Both were named for the wrong thing. `pairwise` names the SHAPE of the
#: algorithm; `crosswalk` names the ARTIFACT handed back. The rule this surface
#: follows is that a verb is named for the question being asked, so they became
#: `compare` and `reconcile`. These remain as working aliases that say so.
#:
#: The word `crosswalk` survives where it was always right: the wire format is
#: still ``arche.crosswalk_edge.v1`` and stays that way, because those strings
#: are hashed into every edge ever signed. A crosswalk is the artifact;
#: reconcile is the question.
_DEPRECATED: dict[str, str] = {
    "crosswalk": "reconcile",
    "pairwise": "compare",
}


def _renamed(old: str, new: str, target):
    """Wrap ``target`` so calling it by its old name says so.

    A wrapper rather than a bare alias, because a bare alias cannot warn --
    which is what these were until every call site in this repo had been
    migrated. Warning before that migration would have fired hundreds of times
    in our own passing test run, and a DeprecationWarning people learn to
    filter is how the next real deprecation gets missed.
    """
    import functools

    @functools.wraps(target)
    def wrapper(*args, **kwargs):
        _warnings.warn(
            f"arche.resolve.{old} is now {new}; the old name still works and "
            "will be removed in a future release",
            DeprecationWarning,
            stacklevel=2,
        )
        return target(*args, **kwargs)

    wrapper.__name__ = old
    wrapper.__qualname__ = old
    wrapper.__doc__ = (
        f"Deprecated spelling of :func:`{new}`. Forwards unchanged, and warns."
    )
    return wrapper


# The comparator helpers, on a public path.
#
# They were in `arche.__all__` until 1.0, which recommended six matcher
# internals beside the four verbs. They are useful when you are building your
# own comparator and meaningless otherwise, so they live here, documented,
# rather than in the package's front door.
from arche.resolve._matcher import compare_geo as compare_geo  # noqa: E402
from arche.resolve._matcher import (  # noqa: E402
    compare_place_qualifiers as compare_place_qualifiers,
)
from arche.resolve._matcher import load_type_vocab as load_type_vocab  # noqa: E402
from arche.resolve._matcher import (  # noqa: E402
    normalize_type_token as normalize_type_token,
)
from arche.resolve._matcher import split_place_name as split_place_name  # noqa: E402
from arche.resolve._matcher import to_match_record as to_match_record  # noqa: E402

# isort: split
# Acronyms, one checked table per country, expanded before `reconcile`.
from arche.resolve._acronyms import acronyms_pin as acronyms_pin  # noqa: E402
from arche.resolve._acronyms import expand_acronyms as expand_acronyms  # noqa: E402

crosswalk = _renamed("crosswalk", "reconcile", reconcile)
pairwise = _renamed("pairwise", "compare", compare)


def _splink(list_a, list_b, comparators, extra_pins: dict, kwargs: dict):
    """Hand off to the Splink backend. One call site, reached from two places."""
    from arche.resolve._splink_backend import splink_crosswalk
    return splink_crosswalk(list_a, list_b, comparators,
                            extra_pins=extra_pins or None, **kwargs)

# The v0.1 callable-module shim (``arche.resolve(text)`` forwarding to the
# pipeline with a DeprecationWarning) was removed in v0.3.0a1 as promised.
# ``arche.resolve`` is now purely the facade package: ``resolve.compare``,
# ``resolve.reconcile``. The v0.1 function itself was removed in 0.8.0.
