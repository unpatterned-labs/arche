# Copyright 2026 unpatterned.org
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Reconcile two record lists — the place/entity crosswalk engine.

Given two independently-maintained lists (a facility registry vs a survey, two
address books, a UK gazetteer vs a delivery file) find which records refer to
the same real-world thing. This is the composable core that used to live inside
the MCP ``compare_records`` handler, lifted into ``arche-core`` so the SDK, the
API, and the MCP server share one implementation.

Three ideas make it more than a nested loop:

* **Distinctive-signal gate.** A pair can only be ``match`` if a *distinctive*
  comparator (name / id / TF-token) clears ``distinctive_floor``. Supporting
  signals (geo proximity, admin containment, address) amplify but never
  manufacture a merge — a shared coordinate with a weak name lands in
  ``review``, never ``match``.
* **Term-frequency weighting** via the ``"tftoken"`` comparator kind: agreement
  on a *rare* token counts far more than agreement on a common one
  ("Karfi" >> "Central"), computed over the lists being reconciled.
* **H3 blocking** (``block="h3"``) turns the O(n·m) cross-product into O(n·k) by
  only scoring records in the same spatial neighbourhood — with a reported
  ``reduction_ratio`` — and an optional **block-aware reranker** that lets the
  token that discriminates *within a block* decide close calls.

Entity-agnostic by construction: nothing here knows about Africa, health
facilities, or any schema. You bring the comparators.
"""

from __future__ import annotations

import contextlib
import warnings
from functools import lru_cache
from typing import Any

from arche.resolve._block import BLOCK_KEEP
from arche.resolve._block import blocking_recall as _blocking_recall
from arche.resolve._block import candidate_pairs as _h3_candidate_pairs
from arche.resolve._block import union_candidate_pairs as _union_candidate_pairs
from arche.resolve._gate import (
    DISTINCTIVE_FLOOR,
    distinctive_residual,
    name_tokens,
    shared_name_distinctiveness,
)
from arche.resolve._legal_form import compare_legal_form_names
from arche.resolve._matcher import (
    BOUNDARY_UNCERTAINTY_KM,
    POSTCODE_BOUNDARY_UNCERTAINTY_KM,
    compare_addresses,
    compare_categories,
    compare_containment,
    compare_dates,
    compare_emails,
    compare_geo,
    compare_house_numbers,
    compare_ids,
    compare_names,
    compare_phones,
    compare_place_names,
    compare_place_qualifiers,
    compare_postcodes,
    haversine_km,
    load_type_groups,
    load_type_vocab,
    normalize_type_token,
    parse_date_value,
    split_place_name,
)
from arche.resolve._productcode import build_code_table, compare_codes, compare_specs
from arche.resolve._rerank import rerank_score
from arche.resolve._tokenfreq import TokenFrequencyTable

# Simple single-value comparators keyed by comparator ``kind``.
_FIELD_COMPARATORS = {
    "name": lambda a, b: compare_names(a, b)[0],
    # Place names never consult the person equivalence lexicon —
    # Fatima≡Fatouma is a fact about people, not about two facilities
    # named after them (the false-merge vector the place audit measured).
    "placename": compare_place_names,
    # The containing region a source appended to disambiguate — `Petra
    # (Jordan)`, `Cordoba, Spain`. Returns None when either side is
    # unqualified, because sources qualify inconsistently and an absent
    # qualifier is missing evidence rather than disagreement.
    "qualifier": compare_place_qualifiers,
    "phone": compare_phones,
    "id": compare_ids,
    "email": compare_emails,
    "address": compare_addresses,
    # Same comparator pairwise and in crosswalk — a kind vocabulary that means
    # different things on two paths is exactly the confusion the declaration
    # layer exists to remove.
    "date": compare_dates,
    # Closed-vocabulary categorical (entity class, tier, status). Absent
    # from _DISTINCTIVE_KINDS on purpose: agreeing that two records are
    # both a SITE is not evidence they are the same site. Intended as a
    # weight-0 `refutes_below` discriminator.
    "category": compare_categories,
    # Legal form read from a name ("Plc" vs "Limited" vs "LLP"), related by
    # `legal_form_compat.yaml`. None when either side declares no form. Not
    # distinctive: sharing "Ltd" is not evidence of being the same company.
    # Declare it WITHOUT `strip_type` -- the form is what it reads.
    "legal_form": compare_legal_form_names,
}

# Kinds `_field_sim` handles in its own branches rather than through
# `_FIELD_COMPARATORS`. Together they are every kind that means something; any
# other kind is a typo and raises rather than being skipped as "inapplicable".
_STRUCTURAL_KINDS = frozenset({
    "geo", "containment", "postcode", "date", "type", "code", "spec",
    "premises", "tokenset", "rival", "tftoken", "designator", "country",
    "group_words", "differing_words", "house_number",
})


def _unknown_kind_message(kind: Any) -> str:
    known = sorted(_STRUCTURAL_KINDS | set(_FIELD_COMPARATORS))
    return (f"unknown comparator kind {kind!r}; known kinds: "
            f"{', '.join(known)}")

# Comparator kinds whose fields carry free text worth reranking on (also the
# fields rare-token union blocking keys on).
_TEXT_KINDS = ("tftoken", "name", "placename", "address")

# `tokenset` is here for the same reason `name` is: it is a similarity over
# text, so it can carry the gate. Leaving it out is not neutral -- a pack whose
# only text comparator was `tokenset` produced `distinctive_max` 0.0 on every
# pair, so the gate demoted all of them and the run returned zero matches from
# 93% of true pairs surfaced. That reads exactly like a comparator that does not
# work, and it was a comparator the gate could not see.
#: What a reconcile `match` can assert between a left and a right record.
RELATIONS = frozenset({"same_as", "operated_by"})

_DISTINCTIVE_KINDS = ("name", "placename", "id", "tftoken", "code", "tokenset")
# Kinds whose similarity is a claim about STRINGS, so it must be priced by the
# rarity of what the two strings share before it may clear a gate. `id` is
# absent on purpose: an identifier is distinctive by construction.
_NAME_LIKE_KINDS = ("name", "placename", "tftoken", "tokenset")


def _text_values(
    spec: dict[str, Any], ra: dict, rb: dict, field: str
) -> tuple[str, str]:
    """Both records' values for ``field``, with ``strip_qualifier`` applied.

    ``strip_qualifier`` makes a text comparator judge the *core* name and leave
    the appended region to a ``qualifier`` comparator alongside it. Declare both
    on the same field:

        {"field": "name", "kind": "placename", "weight": 2.0,
         "strip_qualifier": True},
        {"field": "name", "kind": "qualifier",  "weight": 1.0},

    ``strip_type`` is the same idea for entity *form*. Given a type-vocabulary
    domain it removes the recognised type token and compares the residual, so a
    text comparator judges "Kuapa Kokoo" rather than letting the shared
    "Cooperative Union Ltd" carry the score:

        {"field": "name", "kind": "tftoken", "weight": 2.0,
         "strip_type": "organization"},

    Without it the vocabulary only feeds the ``type`` comparator's own
    agree/disagree, and the shared form still inflates every name-like
    comparator alongside it — which is the failure the vocabulary exists to
    prevent. Stripping to an empty residual leaves the comparator inapplicable
    rather than comparing empty strings: a record named only for its form
    ("Produce Buying Company") carries no distinctive name, and saying nothing
    is the correct answer.

    Both are opt-in because they change what a comparator compares, and
    therefore every number a pack has published.
    """
    a_val, b_val = str(ra[field]), str(rb[field])
    std = spec.get("standardise")
    if std:
        # First, so the legal form is found in "P.L.C." and the name compared is the
        # standard one. See `resolve._standardise`.
        from arche.resolve._standardise import standardise

        a_val, b_val = standardise(a_val, str(std)), standardise(b_val, str(std))
    if spec.get("strip_qualifier"):
        a_val, b_val = split_place_name(a_val)[0], split_place_name(b_val)[0]
    domain = spec.get("strip_type")
    if domain:
        a_val = _strip_type_cached(a_val, str(domain))
        b_val = _strip_type_cached(b_val, str(domain))
    return a_val, b_val


def _shipped_asset_pins(comparators: list[dict]) -> dict[str, str]:
    """Digest the shipped data assets these comparators actually read.

    The same discipline `code_tf` follows below, applied to the two assets that
    did not have it. Scoped to what is used rather than digesting whole files,
    so that editing the health-facility vocabulary does not change the pin of
    an organisation run that never read it -- a pin that moves for unrelated
    reasons teaches people to ignore it.
    """
    from arche.ids import content_hash

    out: dict[str, str] = {}
    domains = sorted({
        str(spec[key])
        for spec in comparators
        for key in ("strip_type", "domain")
        if spec.get(key)
    })
    for domain in domains:
        vocab = load_type_vocab(domain)
        if vocab:
            # Sorted, so the digest names the vocabulary as a set. That is only
            # honest because matching is order-independent too: see the
            # tie-break in `_matcher._compiled_vocab`. Full length, for the
            # reason `comparators_sha256` gives.
            # Groups change verdicts too (a type comparator may compare them),
            # so they are in the digest -- only for a domain that declares
            # them, so the organisation vocabulary's pin does not move.
            groups = load_type_groups(domain)
            body = [sorted(vocab.items()), sorted(groups.items())] if groups \
                else sorted(vocab.items())
            digest = content_hash(body, prefix="tt")
            out[f"type_tokens:{domain}"] = digest.split(":")[-1]
    if any(spec.get("kind") == "legal_form" for spec in comparators):
        from arche.resolve._legal_form import pin as _legal_form_pin

        out["legal_form"] = _legal_form_pin()
    stds = {str(spec["standardise"]) for spec in comparators if spec.get("standardise")}
    for std in sorted(stds):
        from arche.resolve._standardise import pin as _standards_pin

        out[f"name_standards:{std}"] = _standards_pin(std)
    if any(spec.get("kind") == "designator" for spec in comparators):
        from arche.resolve._name_markers import designator_markers_pin

        out["designator_markers"] = designator_markers_pin()
    if any(spec.get("kind") == "country" for spec in comparators):
        from arche.resolve._name_markers import country_markers_pin

        out["country_markers"] = country_markers_pin()
    if any(spec.get("kind") == "group_words" for spec in comparators):
        from arche.resolve._name_markers import group_words_pin

        out["group_words"] = group_words_pin()
    if any(spec.get("kind") == "differing_words" for spec in comparators):
        from arche.resolve._name_markers import differing_words_pin

        out["differing_words"] = differing_words_pin()
    return out


def runtime_record() -> dict[str, str]:
    """The environment a run executed in: recorded, deliberately NOT hashed.

    Python, the Unicode database (it drives NFKD normalisation) and the
    string-similarity libraries can all move a score. They are not pinned into
    ``decision_id`` because every upgrade would then change every id, and
    review marks are keyed by ``decision_id``: each release would orphan every
    human judgement, and no two languages could ever produce the same id. So
    behaviour-affecting configuration is hashed, and the environment is
    written beside the receipt, where a verifier can see that two runs
    differed without the ids churning.
    """
    import platform
    import unicodedata
    from importlib.metadata import PackageNotFoundError, version

    import arche

    # The running code's own version, not the installed metadata: a stale
    # editable install reports the metadata of whatever was installed last.
    out = {
        "python": platform.python_version(),
        "unicodedata": unicodedata.unidata_version,
        "arche-core": arche.__version__,
    }
    for dist in ("jellyfish", "rapidfuzz"):
        try:
            out[dist] = version(dist)
        except PackageNotFoundError:
            out[dist] = "absent"
    return out


def _check_extra_pins(extra_pins: dict[str, Any], pins: dict[str, Any]) -> None:
    """Refuse ``extra_pins`` that would overwrite a pin the engine set itself.

    ``extra_pins`` exists to ADD provenance (a declaration, a cost policy, a
    case name). Before this check it was a plain ``dict.update``, so a caller
    could replace ``engine``, ``comparators_sha256`` or ``threshold`` and the
    receipt would name a configuration that never ran -- the one thing a pin is
    for is to be believed.

    One refinement is allowed: ``tf``. The engine only knows a table was
    ``provided``; the caller that built it knows which one, and naming it
    (``shipped:organisation@sha256:...``) says strictly more.
    """
    clashes = sorted(
        key for key in extra_pins
        if key in pins and not (key == "tf" and pins[key] == "provided")
    )
    if clashes:
        raise ValueError(
            f"extra_pins may not overwrite pins the engine sets: {clashes}. "
            "Use a new key to add provenance."
        )


@lru_cache(maxsize=65536)
def _strip_type_cached(value: str, domain: str) -> str:
    """:func:`_strip_all_type_tokens` once per distinct value.

    A record's name is stripped for every pair the record appears in --
    a few hundred times in a 444-record dedupe -- and the answer is the same
    each time. Keyed on the domain name rather than the vocabulary dict so
    the key is hashable; :func:`load_type_vocab` is itself cached per domain.
    """
    vocab = load_type_vocab(domain)
    return _strip_all_type_tokens(value, vocab) if vocab else value


def _strip_all_type_tokens(value: str, vocab: dict[str, str], _max: int = 4) -> str:
    """Remove every recognised type token, not just the longest one.

    Organisation names stack their forms — ``Cooperative Society Ltd`` is two,
    ``Farmers Cooperative Union Ltd`` is arguably three — where facility names
    rarely do (``Primary Health Centre`` is one). :func:`normalize_type_token`
    removes a single token by design, and changing that would move every number
    the ``place`` pack has published, so the repetition lives here instead,
    reached only through the opt-in ``strip_type``.

    Bounded at ``_max`` passes: a vocabulary entry that somehow matched its own
    output would otherwise spin, and no real name stacks more forms than that.
    Stops early when a pass changes nothing.
    """
    for _ in range(_max):
        canonical, residual = normalize_type_token(value, vocab)
        if canonical is None or residual == value:
            break
        value = residual
    return value


def _pair_distance_km(spec: dict[str, Any], ra: dict, rb: dict) -> float | None:
    """Great-circle distance for a comparator that needs one, or ``None``.

    The categorical geographic comparators (``containment``, ``postcode``)
    discount a disagreement by how plausibly the pair merely straddles a
    boundary, which means they need a distance the way ``geo`` does. They read
    the same ``lat``/``lon`` spec keys with the same defaults, so a schema that
    already works for ``geo`` needs no extra configuration.

    ``None`` on any missing, unparseable or non-coordinate value: the callers
    treat that as "no distance evidence" and fall back to undiscounted
    refutation, so a bad coordinate can never soften a disagreement.
    """
    lat, lon = spec.get("lat", "lat"), spec.get("lon", "lon")
    try:
        return haversine_km(
            float(ra[lat]), float(ra[lon]), float(rb[lat]), float(rb[lon]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _field_sim(
    spec: dict[str, Any],
    ra: dict,
    rb: dict,
    tf: TokenFrequencyTable | None,
    code_tf: dict | TokenFrequencyTable | None = None,
) -> float | None:
    """One comparator's similarity for a record pair, or ``None`` if inapplicable.

    ``None`` means "this comparator has nothing to say about this pair" (a field
    is missing on either side, or a structural comparator found no data) — it is
    dropped from the weighted mean rather than scored as a disagreement.
    """
    kind = spec["kind"]
    if kind == "geo":
        lat, lon = spec.get("lat", "lat"), spec.get("lon", "lon")
        if all(k in ra and k in rb for k in (lat, lon)):
            try:
                return compare_geo(
                    float(ra[lat]), float(ra[lon]), float(rb[lat]), float(rb[lon]),
                    decay_km=float(spec.get("decay_km", 1.5)),
                )
            except (TypeError, ValueError):
                return None
        return None
    if kind == "containment":
        field = spec.get("field", "admin_path")
        levels = spec.get("levels")
        return compare_containment(
            ra.get(field), rb.get(field),
            **({"levels": tuple(levels)} if levels else {}),
            distance_km=_pair_distance_km(spec, ra, rb),
            boundary_km=float(spec.get("boundary_km", BOUNDARY_UNCERTAINTY_KM)),
        )
    if kind == "postcode":
        # Postal-code agreement, boundary-discounted like containment. Absent
        # on either side is missing evidence, never a disagreement.
        field = spec.get("field", "postcode")
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        return compare_postcodes(
            str(ra[field]), str(rb[field]),
            distance_km=_pair_distance_km(spec, ra, rb),
            boundary_km=float(
                spec.get("boundary_km", POSTCODE_BOUNDARY_UNCERTAINTY_KM)
            ),
        )
    if kind == "date":
        # A date carries weight and can refute, so an unreadable one must say
        # nothing rather than 0.0. `compare_dates` returns 0.0 for unreadable
        # input to keep faith with callers that pre-check both sides; here the
        # pair is dropped instead, so a field the record never had in a form we
        # can read cannot be held against it.
        field = spec.get("field", "birth_date")
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        if (parse_date_value(str(ra[field])) is None
                or parse_date_value(str(rb[field])) is None):
            return None
        return compare_dates(str(ra[field]), str(rb[field]))
    if kind == "type":
        # Type-token agreement ("PHC" vs "HOSPITAL") via the domain vocabulary.
        # Inapplicable (None) unless BOTH names yield a recognised type —
        # absence of a type token is not evidence of anything.
        vocab = load_type_vocab(spec.get("domain", ""))
        if not vocab:
            return None
        field = spec.get("field", "name")
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        ta, tb = str(ra[field]), str(rb[field])
        if spec.get("standardise"):
            from arche.resolve._standardise import standardise

            domain = str(spec["standardise"])
            ta, tb = standardise(ta, domain), standardise(tb, domain)
        type_a, _ = normalize_type_token(ta, vocab)
        type_b, _ = normalize_type_token(tb, vocab)
        if type_a is None or type_b is None:
            return None
        if type_a == type_b:
            return 1.0
        if spec.get("compare") == "group":
            # Two tiers of one kind (PHC and health clinic): not the same type,
            # not a contradiction either -- 0.5, which `refutes_below` 0.5
            # does not fire on. Different kinds (a clinic, a hospital): 0.0.
            groups = load_type_groups(spec.get("domain", ""))
            ga, gb = groups.get(type_a, type_a), groups.get(type_b, type_b)
            return 0.5 if ga == gb else 0.0
        return 0.0
    if kind in ("code", "spec"):
        # Product evidence. Both read a title field and are inapplicable when
        # the category's rules find nothing to compare, never scored as a
        # disagreement for being absent.
        field = spec["field"]
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        category = spec.get("category")
        if kind == "spec":
            return compare_specs(str(ra[field]), str(rb[field]), category)
        table = (code_tf or {}).get(category) if isinstance(code_tf, dict) else code_tf
        return compare_codes(str(ra[field]), str(rb[field]), table, category)
    if kind in ("designator", "country", "group_words", "differing_words"):
        # Unit labels, country words and group words in a name: refute-only.
        # See `arche.resolve._name_markers`.
        from arche.resolve._name_markers import (
            compare_countries,
            compare_designators,
            compare_differing_words,
            compare_group_words,
        )

        field = spec.get("field", "name")
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        fn = {"designator": compare_designators, "country": compare_countries,
              "group_words": compare_group_words,
              "differing_words": compare_differing_words}[kind]
        return fn(str(ra[field]), str(rb[field]))
    if kind == "house_number":
        # The house number of two addresses on one road, read apart from the
        # rest of the address, where it can be outvoted.
        field = spec.get("field", "address")
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        return compare_house_numbers(ra[field], rb[field])
    if kind == "premises":
        # The premises number in an address, compared on its own. A similarity
        # over the whole address cannot carry it: `Unit 4` against `Unit 9`
        # scores 0.992 there, higher than one address written two ways. See
        # `arche.resolve._premises` for the measurement.
        from arche.resolve._premises import compare_premises

        field = spec["field"]
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        return compare_premises(str(ra[field]), str(rb[field]))
    if kind == "tokenset":
        # Long text: a product title, a description, a name with an address
        # trailing it. Order- and length-tolerant, which the `name` comparators
        # are not, because they are sequence measures built for two to four
        # tokens of personal or place name.
        from arche.resolve._gate import tokenset_similarity

        field = spec["field"]
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        a_val, b_val = _text_values(spec, ra, rb, field)
        if not a_val or not b_val:
            return None
        rule = getattr(tf, "token_rule", None) if tf is not None else None
        return (tokenset_similarity(a_val, b_val, rule) if rule
                else tokenset_similarity(a_val, b_val))
    if kind == "rival":
        # Each side carries a distinctive token the other lacks. Refuting only:
        # returns 0.0 or None, never 1.0, so it cannot manufacture agreement.
        # Needs the same table `tftoken` uses, because "distinctive" has to mean
        # one thing within a run.
        from arche.resolve._gate import DISTINCTIVE_FLOOR, rival_distinctive_tokens

        if tf is None:
            raise ValueError(
                "comparator kind 'rival' requires a TokenFrequencyTable passed "
                'as tf= (or tf="default"); it decides what counts as rare'
            )
        field = spec["field"]
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        a_val, b_val = _text_values(spec, ra, rb, field)
        if not a_val or not b_val:
            return None
        return rival_distinctive_tokens(
            a_val, b_val, tf,
            floor=float(spec.get("floor", DISTINCTIVE_FLOOR)),
            near=float(spec["near"]) if spec.get("near") is not None else None,
            mutual=bool(spec.get("mutual", True)),
            shared_overrides=bool(spec.get("shared_overrides", True)),
            ordinary_words=bool(spec.get("ordinary_words", True)),
        )
    if kind == "tftoken":
        if tf is None:
            raise ValueError(
                "comparator kind 'tftoken' requires a TokenFrequencyTable "
                "passed as tf=; build one with "
                "TokenFrequencyTable.from_corpus(...) or pass tf=\"default\""
            )
        field = spec["field"]
        if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
            return None
        a_val, b_val = _text_values(spec, ra, rb, field)
        if not a_val or not b_val:
            return None
        # `orthography` names a spelling pack ("hausa"), so two renderings of
        # one name count as the same token rather than two rare ones. Opt-in
        # per comparator, like `strip_type`: it changes what agreement means,
        # and therefore every number a pack has published.
        # `near`: a misspelt token still counts, by its similarity. Opt-in too.
        near = spec.get("near")
        return tf.weighted_token_sim(
            a_val, b_val, orthography=spec.get("orthography"),
            near=float(near) if near is not None else None)
    fn = _FIELD_COMPARATORS.get(kind)
    if fn is None:
        # An unknown kind used to return None here, which reads as "nothing to
        # say about this pair" -- so a misspelt comparator silently contributed
        # nothing to every pair and the run merely looked less confident.
        raise ValueError(_unknown_kind_message(kind))
    field = spec["field"]
    if ra.get(field) in (None, "") or rb.get(field) in (None, ""):
        return None
    if kind == "qualifier":
        # Reads the qualifier itself; stripping it would leave nothing.
        return fn(str(ra[field]), str(rb[field]))
    a_val, b_val = _text_values(spec, ra, rb, field)
    if not a_val or not b_val:
        return None
    return fn(a_val, b_val)


def _score_pair(
    ra: dict,
    rb: dict,
    comparators: list[dict],
    tf: TokenFrequencyTable | None,
    distinctive_kinds: tuple[str, ...],
    code_tf: dict | TokenFrequencyTable | None = None,
) -> tuple[float, float, bool, dict[str, float]] | None:
    """Weighted-mean similarity for one pair.

    Returns ``(score, distinctive_max, conflict, evidence)`` or ``None`` when
    no comparator applied (nothing to compare).

    ``conflict`` is set by an admin-unit disagreement, a geographic
    impossibility, or a comparator declared with ``refutes_below`` scoring
    under its threshold, and demotes an otherwise-matching pair to ``review``.
    """
    num = den = 0.0
    distinctive_max = 0.0
    conflict = False
    # Corroboration. A comparator declared `needs_support: <floor>` cannot
    # carry a match on its own: some other positively weighted comparator must
    # agree at `floor` or better. A weighted mean over only the fields both
    # records carry otherwise turns a name-only pair into a perfect score --
    # measured 21 Nov 2026, two person records sharing nothing but "Andrea
    # Kropp" scored 1.0 and auto-linked here, while the coreference engine
    # (`arche.compare`) held the same pair for review.
    support_floor: float | None = None
    best_support = 0.0
    form_conflict = False
    id_agrees: str | bool = False
    evidence: dict[str, float] = {}
    for spec in comparators:
        sim = _field_sim(spec, ra, rb, tf, code_tf)
        if sim is None:
            continue
        weight = float(spec.get("weight", 1.0))
        num += weight * sim
        den += weight
        if spec.get("needs_support") is not None:
            floor = float(spec["needs_support"])
            support_floor = floor if support_floor is None else max(support_floor, floor)
        elif weight > 0:
            best_support = max(best_support, sim)
        # Unique evidence keys: two comparators on one field (e.g. name +
        # tftoken) must not overwrite each other — that hid the fuzzy name
        # similarity behind the tftoken value in place-pack output.
        key = spec.get("field", spec["kind"])
        if key in evidence:
            key = f"{key}_{spec['kind']}"
        evidence[key] = round(sim, 3)
        # Refutation. Some attributes discriminate without confirming, and a
        # weight cannot express one because a weight is symmetric: it rewards
        # agreement by exactly as much as it punishes disagreement.
        #
        # Measured on DBLP-ACM, where the mapping is complete so false merges
        # are visible: publication year agrees on 2,224 of 2,224 true pairs and
        # separates 213 of the 391 false merges. Raising its weight *lowers*
        # precision — 0.850 at weight 0.5, 0.876 at 2.0, 0.653 at 7.0 — because
        # thousands of unrelated papers share a year, so turning the field up
        # turns up the noise it sits in. No weight recovers what the field
        # plainly knows.
        #
        # `refutes_below` is the asymmetric form, and it generalises the
        # geographic veto rather than inventing anything: disagreement demotes
        # to `review` (never `no_match` — a refutation says a human must look,
        # not that the answer is no), while agreement adds nothing beyond
        # whatever `weight` already grants. Pair it with `weight: 0.0` for a
        # pure discriminator that refutes and never confirms.
        #
        # A missing value never refutes: `sim is None` was dropped above, so
        # absent evidence cannot fire this, exactly as absent coordinates
        # cannot fire `veto_km`.
        refutes_below = spec.get("refutes_below")
        if spec["kind"] == "id" and sim >= 1.0:
            id_agrees = id_agrees or spec.get("field", "id")
        if spec["kind"] == "legal_form":
            # The forms themselves are NOT recorded here. They used to be, as
            # `form_a` / `form_b`, so a reviewer could see that one side said
            # Plc and the other Limited -- but evidence is hashed into
            # `decision_id`, and a masked pack replaces every string value in
            # it, which makes an organisation pack carrying a legal form
            # unverifiable the moment it is shared. The forms are recoverable
            # from the two names, which the working pack shows in full, and a
            # masked pack is not adjudicated.
            if refutes_below is not None and sim < float(refutes_below):
                # Held until every comparator has run: an exactly agreeing
                # identifier outranks it (a Ltd re-registered as a PLC keeps
                # its company number), and `id` may be declared after it.
                form_conflict = True
                evidence[f"{key}_conflict"] = round(sim, 3)
        elif refutes_below is not None and sim < float(refutes_below):
            conflict = True
            evidence[f"{key}_conflict"] = round(sim, 3)
        if spec["kind"] == "geo":
            # Reviewers read metres, not decayed similarities: 0.136 hides
            # what "3.2 km apart" says plainly. Distance is evidence, not a
            # scored comparator — it carries no weight of its own.
            lat, lon = spec.get("lat", "lat"), spec.get("lon", "lon")
            with contextlib.suppress(KeyError, TypeError, ValueError):
                km = haversine_km(
                    float(ra[lat]), float(ra[lon]), float(rb[lat]), float(rb[lon]),
                )
                evidence["distance_km"] = round(km, 2)
                # Geographic veto. Distance is a physical constraint, not a
                # preference: two buildings 143 km apart are not one building
                # however alike their names. As a weighted signal geo was
                # outvoted 4:1 by name+tftoken, so an identical common
                # place name merged facilities in different LGAs — 137 of 636
                # Kano matches crossed an LGA boundary. Vetoing beyond a
                # threshold took LGA precision from 78.4% to 88.1%.
                #
                # The veto demotes to `review`, never to `no_match`: distance
                # says a human must look, not that the answer is no. Absent
                # coordinates never veto — you cannot refute on missing
                # evidence.
                veto_km = spec.get("veto_km")
                if veto_km is not None and km > float(veto_km):
                    conflict = True
                    evidence["geo_conflict_km"] = round(km, 2)
        if spec["kind"] in distinctive_kinds:
            contribution = sim
            if (
                spec["kind"] in _NAME_LIKE_KINDS
                and tf is not None
                and getattr(tf, "population_scale", False)
            ):
                # A name comparator returning 1.0 says "these two strings are
                # identical", which is a fact about strings and not evidence of
                # identity: "General Hospital" is identical to "General
                # Hospital" in every state in the country. What may clear a
                # gate is agreement on something *rare*.
                #
                # Cap the contribution by how distinctive the shared tokens
                # actually are. This is the two-clause test the coreference
                # gate already applies (see `_gate` C4), so both engines now
                # refuse the same pair for the same stated reason, and the
                # architecture page's claim — "two identical common names must
                # not clear it" — becomes true on the place lane too.
                a_val = str(ra.get(spec.get("field", ""), "") or "")
                b_val = str(rb.get(spec.get("field", ""), "") or "")
                if a_val and b_val:
                    # Two ways to hold a distinctive signal, combined with max
                    # so this is strictly additive: a literally shared rare
                    # token, or a rare residual on both sides once generic
                    # words are stripped. The second exists because a
                    # one-letter difference in the identifying word
                    # ("Kalahaddi"/"Kalahadi") shares no literal token and
                    # would otherwise be judged on `health` and `post`.
                    rarity = max(
                        shared_name_distinctiveness(
                            a_val, b_val, tf,
                            orthography=spec.get("orthography"),
                        ),
                        distinctive_residual(a_val, b_val, tf),
                    )
                    contribution = min(contribution, rarity)
                    # Name the phrase when phrase rarity is what carried the
                    # gate. A scoring input a reviewer cannot see is a weight
                    # wearing the word "representation"; the edge has to say
                    # which claim it relied on, not merely that it cleared.
                    best_phrase = getattr(tf, "best_shared_phrase", None)
                    if best_phrase is not None:
                        found = best_phrase(a_val, b_val)
                        if found is not None:
                            phrase, phrase_rarity = found
                            # The token-only reading, computed directly:
                            # `shared_name_distinctiveness` already folds the
                            # phrase measure in, so comparing against it would
                            # never fire.
                            rule = getattr(tf, "token_rule", "plain")
                            shared_toks = (name_tokens(a_val, rule)
                                           & name_tokens(b_val, rule))
                            token_only = max(
                                (tf.distinctiveness(t) for t in shared_toks),
                                default=0.0,
                            )
                            if phrase_rarity > token_only:
                                evidence["name_phrase"] = phrase
                                evidence["name_phrase_rarity"] = round(phrase_rarity, 3)
            distinctive_max = max(distinctive_max, contribution)
        if spec["kind"] == "containment" and sim == 0.0:
            # Exactly 0.0 is `compare_containment`'s undiscounted disagreement:
            # different coarsest admin units, and either no coordinates or a
            # separation at/beyond the boundary-uncertainty band. Inside that
            # band the comparator returns a small positive value instead, so
            # refutation is withheld exactly where an admin disagreement is a
            # boundary artefact rather than evidence of difference. That
            # positive value is capped below the weakest agreement score, so
            # this branch is the only thing being withheld. No agreement is
            # manufactured, and the distinctive gate still governs.
            conflict = True
    if form_conflict:
        if id_agrees:
            # Reported, not acted on: the edge still says the forms differ.
            # Numeric, not the field name, for the reason above -- a string
            # here costs the pack its verifiability. Which identifier agreed is
            # recoverable: it is the `id` comparator scoring 1.0 in the same
            # evidence.
            evidence["legal_form_conflict_yielded"] = 1.0
        else:
            conflict = True
    if den == 0:
        return None
    uncorroborated = support_floor is not None and best_support < support_floor
    return num / den, distinctive_max, conflict, evidence, uncorroborated


def _geo_fields(comparators: list[dict]) -> tuple[str, str]:
    """Lat/lon field names for blocking, taken from the geo comparator if any."""
    for spec in comparators:
        if spec.get("kind") == "geo":
            return spec.get("lat", "lat"), spec.get("lon", "lon")
    return "lat", "lon"


def _rerank_text(record: dict, text_fields: tuple[str, ...]) -> str:
    """Concatenate a record's text-comparator field values for reranking."""
    return " ".join(str(record[f]) for f in text_fields if record.get(f))


def _add_retrieved(
    list_a: list[dict],
    list_b: list[dict],
    pairs: list[tuple[int, int]],
    retrieval: dict[tuple[int, int], dict[str, Any]],
    encoder: Any,
    k: int,
    field: str,
) -> int:
    """Add each left record's ``k`` nearest right records by ``field`` to ``pairs``.

    In place, after arche's own blocking: a pair blocking already found keeps
    its place and its evidence; a pair only the encoder found is appended, best
    first per left record, and its edge carries ``candidate`` with the route and
    the cosine. The cosine never enters the score. Returns how many were added.
    """
    import numpy as np

    left = [(i, str(r.get(field) or "").strip()) for i, r in enumerate(list_a)]
    right = [(j, str(r.get(field) or "").strip()) for j, r in enumerate(list_b)]
    left = [(i, t) for i, t in left if t]
    right = [(j, t) for j, t in right if t]
    if not left or not right:
        return 0
    q = np.asarray(encoder.encode([t for _, t in left]))
    g = np.asarray(encoder.encode([t for _, t in right]))
    sims = q @ g.T
    kk = min(k, sims.shape[1])
    seen = set(pairs)
    added = 0
    for row, (i, _) in enumerate(left):
        scores = sims[row]
        top = np.argpartition(-scores, kk - 1)[:kk] if kk < len(scores) else np.arange(len(scores))
        for col in sorted(top.tolist(), key=lambda c: (-float(sims[row, c]), c)):
            pair = (i, right[col][0])
            if pair in seen:
                continue
            seen.add(pair)
            pairs.append(pair)
            retrieval[pair] = {"route": "encoder",
                               "retrieval_score": round(float(sims[row, col]), 6)}
            added += 1
    return added


def _add_linked(pairs: list[tuple[int, int]], retrieval: dict[tuple[int, int], dict[str, Any]],
                linked: dict[tuple[int, int], dict[str, Any]], route: str, block: Any) -> int:
    """Append the linked pairs blocking did not propose; how many were added."""
    if block is None:
        return 0
    seen = set(pairs)
    added = 0
    for pair in sorted(linked):
        if pair not in seen:
            pairs.append(pair)
            retrieval[pair] = {"route": route}
            added += 1
    return added


def _external_candidate_indices(
    list_a: list[dict],
    list_b: list[dict],
    candidate_pairs: list[dict[str, Any]],
    candidate_pins: dict[str, Any] | None,
    id_field: str,
) -> tuple[list[tuple[int, int]], dict[tuple[int, int], dict[str, Any]]]:
    """Validate external candidates and map their stable ids to list indices."""
    if not candidate_pins:
        raise ValueError(
            "candidate_pairs requires candidate_pins describing the retriever, "
            "index/model version, filters and top_k"
        )

    def index(records: list[dict], side: str) -> dict[Any, int]:
        result: dict[Any, int] = {}
        for position, record in enumerate(records):
            record_id = record.get(id_field, position)
            try:
                already_present = record_id in result
            except TypeError as exc:
                raise ValueError(
                    f"{side} record id {record_id!r} is not hashable; "
                    "external candidates require stable scalar ids"
                ) from exc
            if already_present:
                raise ValueError(
                    f"duplicate {side} record id {record_id!r}; external "
                    "candidates require unique ids on each side"
                )
            result[record_id] = position
        return result

    a_indices, b_indices = index(list_a, "a"), index(list_b, "b")
    pairs: list[tuple[int, int]] = []
    retrieval: dict[tuple[int, int], dict[str, Any]] = {}
    allowed = {"a_id", "b_id", "route", "retrieval_score"}
    for candidate in candidate_pairs:
        if not isinstance(candidate, dict):
            raise ValueError(
                "each candidate pair must be a dict with a_id and b_id"
            )
        unknown = sorted(set(candidate) - allowed)
        if unknown:
            raise ValueError(
                "candidate pairs only accept a_id, b_id, route and "
                f"retrieval_score; got {unknown}"
            )
        if "a_id" not in candidate or "b_id" not in candidate:
            raise ValueError("each candidate pair requires a_id and b_id")
        try:
            i, j = a_indices[candidate["a_id"]], b_indices[candidate["b_id"]]
        except KeyError as exc:
            raise ValueError(
                f"external candidate refers to an unknown {exc.args[0]!r} id"
            ) from None
        pair = (i, j)
        if pair in retrieval:
            raise ValueError(
                "duplicate external candidate pair; combine retrieval routes "
                "before passing it to reconcile"
            )
        route = candidate.get("route", "external")
        if not isinstance(route, str) or not route.strip():
            raise ValueError("candidate route must be a non-empty string")
        metadata: dict[str, Any] = {"route": route}
        if "retrieval_score" in candidate:
            try:
                metadata["retrieval_score"] = float(candidate["retrieval_score"])
            except (TypeError, ValueError):
                raise ValueError("candidate retrieval_score must be numeric") from None
        pairs.append(pair)
        retrieval[pair] = metadata
    return pairs, retrieval


def reconcile(
    list_a: list[dict],
    list_b: list[dict],
    comparators: list[dict],
    *,
    threshold: float = 0.7,
    review_margin: float = 0.15,
    id_field: str = "id",
    distinctive_kinds: tuple[str, ...] = _DISTINCTIVE_KINDS,
    distinctive_floor: float = DISTINCTIVE_FLOOR,
    tf: TokenFrequencyTable | str | None = None,
    block: str | None = "union",
    rerank: bool = False,
    truth_pairs: list[tuple[Any, Any]] | None = None,
    extra_pins: dict[str, Any] | None = None,
    candidate_pairs: list[dict[str, Any]] | None = None,
    candidate_pins: dict[str, Any] | None = None,
    relation: str = "same_as",
    unique_match: bool | str = False,
    retrieve: Any = None,
    retrieve_k: int = 10,
    retrieve_field: str = "name",
    initials: bool = False,
    initials_cap: int = 20,
    aliases: Any = None,
    block_keep: int | None = BLOCK_KEEP,
    min_gap: float = 0.0,
) -> dict[str, Any]:
    """Reconcile two record lists into scored, decisioned match candidates.

    Parameters
    ----------
    list_a, list_b:
        The two record lists (dicts). Records are identified by ``id_field``
        (falling back to positional index when absent).
    comparators:
        Comparator specs, e.g.::

            [{"field": "name", "kind": "name", "weight": 2.0},
             {"field": "name", "kind": "tftoken", "weight": 2.0},
             {"field": "address", "kind": "address", "weight": 1.0},
             {"kind": "geo", "lat": "lat", "lon": "lon", "weight": 1.0},
             {"kind": "containment", "field": "admin_path", "weight": 1.0}]

        Kinds: ``name``, ``phone``, ``id``, ``email``, ``address`` (field
        comparators); ``geo`` and ``containment`` (structural); ``tftoken``
        (TF-weighted token overlap — **requires** ``tf``).

        Any spec may add ``"refutes_below": x`` to make that comparator a
        **discriminator**: when it applies and scores below ``x``, the pair is
        demoted to ``review`` regardless of how well everything else agrees.
        It never demotes to ``no_match``, and a missing value never refutes.
        Use it for attributes that disagree meaningfully but agree cheaply —
        a publication year, an edition, a model number, a date of birth —
        where raising ``weight`` makes precision *worse* because agreement on
        a low-entropy field is not evidence. Pair with ``"weight": 0.0`` for a
        discriminator that refutes and never confirms::

            {"field": "year", "kind": "date", "weight": 0.0,
             "refutes_below": 0.99}
    threshold:
        Score at/above which a pair is a ``match`` (subject to the gate).
    review_margin:
        Pairs scoring in ``[threshold - review_margin, threshold)`` are
        ``review``; below that floor they are dropped entirely.
    distinctive_kinds:
        Comparator kinds that count as *distinctive* identity evidence.
    distinctive_floor:
        A ``match`` requires some distinctive comparator to reach this — the
        gate that stops a shared location from manufacturing a merge.
    tf:
        A :class:`TokenFrequencyTable` (required iff a ``tftoken`` comparator
        or ``rerank`` is used). Pass ``tf="default"`` for the population-scale
        person name table shipped with arche (US Census surnames + African
        names), or a shipped domain name (e.g. ``tf="artist"`` for the
        MusicBrainz catalog table), so distinctiveness weighting works without
        building one.
    block:
        ``"union"`` (default) ORs three candidate keys — H3 spatial (res 7 +
        a res-6 safety ring), shared words on the text-comparator fields, and
        shared-id — so a true match whose coordinates disagree by kilometres,
        or that has no coordinates at all, still reaches the comparators.
        ``"h3"`` is spatial-only (the pre-v0.3 behaviour; coordless records
        pair with everything, loudly). ``None`` scores the full cross-product.
    rerank:
        When ``True``, apply the block-aware distinguishing-token reranker to
        each pair's score before banding (requires ``tf``).
    truth_pairs:
        Optional labelled true-match pairs as ``(a_id, b_id)`` (``id_field``
        values). When given, the blocking report includes ``recall`` — the
        fraction of true pairs the blocker kept, the ceiling on every
        downstream metric — and ``missed``, the true pairs it never proposed.
        :func:`arche.resolve.metrics.explain_misses` reads both.
    extra_pins:
        Extra provenance pinned into every edge's ``decision_id`` (e.g. a
        declaration pin, an admin-boundary-layer vintage).
    candidate_pairs:
        Optional externally retrieved candidates. Each item is
        ``{"a_id", "b_id", "route"?, "retrieval_score"?}``, where ids are
        the values of ``id_field`` on the two lists. These pairs replace local
        blocking; arche still compares, gates and decides each pair.
    candidate_pins:
        Required with ``candidate_pairs``. JSON-safe provenance for the
        retriever, such as its provider, index or model version, filters and
        top-k. It is pinned into every resulting ``decision_id``.
    relation:
        What a ``match`` asserts. ``"same_as"`` (default): the two records are
        one entity. ``"operated_by"``: each left record is a site run by the
        right record (a factory and the company that owns it), so a match links
        them without merging them; the ledger records it and never unions the
        two. Pinned as ``relation`` when not the default.
    unique_match:
        Hold any ``match`` that is not the only plausible candidate on both
        sides. With ``True``, a ``match`` stands only when its left record has
        no other candidate scoring ``match`` or ``review``, and neither does
        its right record; otherwise it becomes ``review`` and the edge records
        ``ambiguous``: how many plausible candidates competed. For lists
        without a location that could tell siblings apart -- a facility list
        matched within its LGA by name, where `Makera PHC` meets both `Makera
        I` and `Makera II`. Demotes only; pinned when on.
        With ``"name_only"``, only a ``match`` that rests on the names alone is
        held, and only when either of its records has another ``match``: a
        record with no address that agrees in name with two branches would
        otherwise join them.
    retrieve, retrieve_k, retrieve_field:
        An encoder (anything with ``encode(texts)`` and ``pins()``, such as
        ``TextEncoder.from_pretrained("arche-embed-org-118m-v1")``) whose
        ``retrieve_k`` nearest right records by ``retrieve_field`` are added
        to arche's own blocking for each left record. For lists where the same
        organisation is written differently (previous and trading names,
        transliterations) and shares no word to block on. The comparators and
        the gate still decide; an encoder-only pair carries ``candidate`` with
        its cosine, and the encoder's pins (its weights digest) go into every
        ``decision_id``.
    initials, initials_cap:
        When ``True``, a name that is wholly an acronym of 3 to 8 capitals
        (``NPHCDA``, ``HTB Ltd``) is paired with every name on the other side
        whose initials spell it, at most ``initials_cap`` per acronym, and
        those pairs are compared even where blocking did not propose them. An
        initials pair is scored as if the acronym were the other record's
        name, carries ``initials`` (the acronym and which side wrote it), and
        is held at ``review`` unless a field other than the name agrees as
        well (0.9 or better): initials collide, so they never decide a match
        alone. Off by default; when on, the setting is pinned.
    aliases:
        A name-link index such as :func:`arche.identity.bundled_artists` (a
        :class:`~arche.identity.HashedNames`): records whose names it links
        (a stage name and a legal name) are compared even where blocking did
        not propose them, scored as if the names were the same, marked
        ``alias``, and held at ``review`` unless a field other than the name
        agrees at 0.9 or better, as for ``initials``. The index's pin is pinned.
    block_keep:
        How many candidates ``block="union"`` takes from shared words for each
        left record: those sharing the rarest words, plus any tied with the
        last, plus any that also hold the same phone, email or date. Location
        and shared ids add theirs on top. ``None`` takes every record sharing a
        word that is not too common, which is slower and finds a little more.
        Which words are too common depends on ``list_b`` alone, so a record's
        candidates do not change with the other records in ``list_a``.
    min_gap:
        Hold a ``match`` at ``review`` unless it scores at least this much
        above the left record's next best candidate; the edge then carries
        ``runner_up_gap``. A left record that fits two right records about
        equally well has not been identified, however high both score. Off at
        0.0; pinned when on. Remove duplicates from ``list_b`` first, or a
        record's own duplicate will hold it.

    Returns
    -------
    dict
        ``{"matches": [{"a_id", "b_id", "score", "decision", "evidence",
        "distinctive_max", "decision_id"}], "count": int, "pins": {...},
        "runner_up": [{"a_id", "best", "next", "gap"}],
        "blocking": {"candidate_pairs": int, "reduction_ratio": float,
        "strategies": {...}, "recall": float?, "missed": [(a_id, b_id)]?}}``
        — ids and numeric evidence only, never raw PII. ``matches`` is sorted by descending score.
        ``decision_id`` is a content hash over the edge and the pins:
        recompute it to verify nothing changed; sign it with
        :func:`sign_edges`. ``runner_up`` has one row for each left record
        with an edge: its best score, the next best among everything compared
        (kept or not), and the gap; ``next`` and ``gap`` are ``None`` when only
        one candidate was compared.
    """
    if block_keep is not None and not (isinstance(block_keep, int) and block_keep > 0):
        raise ValueError(f"block_keep must be a positive integer or None, got {block_keep!r}")
    if not 0.0 <= min_gap <= 1.0:
        raise ValueError(f"min_gap must be in [0.0, 1.0], got {min_gap!r}")
    if isinstance(tf, str):
        # "default" keeps its historical meaning (the person table); any other
        # string names a shipped domain ("artist", ...) — unknown domains raise
        # a ValueError listing what is available.
        tf = TokenFrequencyTable.default(
            domain="person" if tf == "default" else tf
        )
    if candidate_pairs is None and candidate_pins is not None:
        raise ValueError("candidate_pins requires candidate_pairs")
    if retrieve is not None:
        if candidate_pairs is not None:
            raise ValueError("retrieve adds to arche's own blocking; with candidate_pairs, "
                             "put the retrieved pairs in candidate_pairs instead")
        if block is None:
            raise ValueError("block=None already compares every pair; retrieve has nothing to add")
        if not (isinstance(retrieve_k, int) and retrieve_k > 0):
            raise ValueError(f"retrieve_k must be a positive integer, got {retrieve_k!r}")
    initials_field: str | None = None
    if initials or aliases is not None:
        if not (isinstance(initials_cap, int) and initials_cap > 0):
            raise ValueError(f"initials_cap must be a positive integer, got {initials_cap!r}")
        initials_field = next((spec["field"] for spec in comparators
                               if spec.get("kind") in ("name", "placename") and "field" in spec),
                              None)
        if initials_field is None:
            raise ValueError("initials= and aliases= read the field of a 'name' or "
                             "'placename' comparator; there is none")
    if aliases is not None and not (hasattr(aliases, "partners_of") and hasattr(aliases, "pin")):
        raise ValueError("aliases= takes a name-link index with partners_of() and pin(), "
                         "such as arche.identity.bundled_artists()")
    if rerank and tf is None:
        raise ValueError("rerank=True requires a TokenFrequencyTable passed as tf= "
                         '(or tf="default")')

    # Validate refutation thresholds once, not per pair. A silent out-of-range
    # value is the worst outcome here: above 1.0 it refutes every pair it
    # touches and the run looks merely conservative, at or below 0.0 it can
    # never fire and the run looks merely permissive. Both read as a tuning
    # problem rather than a typo, so they fail loudly instead.
    for spec in comparators:
        # Unknown kinds fail here, before any pair is scored (and again in
        # `_field_sim` for callers that reach it directly).
        kind = spec.get("kind")
        if kind not in _STRUCTURAL_KINDS and kind not in _FIELD_COMPARATORS:
            raise ValueError(_unknown_kind_message(kind))
        below = spec.get("refutes_below")
        if below is None:
            continue
        try:
            below = float(below)
        except (TypeError, ValueError):
            raise ValueError(
                f"refutes_below must be a number, got {below!r} on comparator "
                f"{spec.get('field', spec.get('kind'))!r}"
            ) from None
        if not 0.0 < below <= 1.0:
            raise ValueError(
                f"refutes_below must be in (0.0, 1.0], got {below} on "
                f"comparator {spec.get('field', spec.get('kind'))!r}; "
                "comparator similarities are bounded to [0.0, 1.0], so a "
                "threshold outside that range either always or never fires"
            )

    # A `code` comparator is only as good as its frequency table: without one
    # it blocks Abt-Buy at 0.8865 precision, with one at 0.9973 on rare codes.
    # Build it here, from both lists, so `reconcile(a, b, entity=...)` is a
    # single call rather than a setup ritual.
    #
    # One table PER CATEGORY, not one for the first spec found. Two `code`
    # comparators declaring different categories read titles under different
    # rules, so a single shared table would have them looking up counts
    # accumulated under someone else's definition of a code — the same class of
    # bug as a phrase table built under a different tokenisation rule.
    code_tf: dict[str | None, TokenFrequencyTable] = {}
    code_specs = [s for s in comparators if s.get("kind") == "code"]
    for category in {s.get("category") for s in code_specs}:
        fields = {s["field"] for s in code_specs if s.get("category") == category}
        code_tf[category] = build_code_table(
            (str(r[f]) for r in (*list_a, *list_b) for f in fields if r.get(f)),
            category,
        )

    n_a, n_b = len(list_a), len(list_b)
    full = n_a * n_b

    # --- candidate generation (blocking) ---------------------------------
    strategy_info: dict[str, int] | None = None
    retrieval: dict[tuple[int, int], dict[str, Any]] = {}
    if candidate_pairs is not None:
        pairs, retrieval = _external_candidate_indices(
            list_a, list_b, candidate_pairs, candidate_pins, id_field
        )
        strategy_info = {"external": len(pairs)}
    elif block == "union":
        lat_field, lon_field = _geo_fields(comparators)
        pairs, strategy_info = _union_candidate_pairs(
            list_a, list_b,
            lat_field=lat_field, lon_field=lon_field,
            text_fields=tuple(dict.fromkeys(
                spec["field"] for spec in comparators
                if spec.get("kind") in _TEXT_KINDS and "field" in spec
            )),
            id_fields=tuple(dict.fromkeys(
                spec["field"] for spec in comparators
                if spec.get("kind") == "id" and "field" in spec
            )),
            keep=block_keep,
            agree_fields=tuple(dict.fromkeys(
                spec["field"] for spec in comparators
                if spec.get("kind") in ("phone", "email", "date") and "field" in spec
            )),
        )
        coordless = strategy_info["coordless_a"] + strategy_info["coordless_b"]
        if coordless and not (strategy_info["token"] or strategy_info["id"]):
            warnings.warn(
                f"{coordless} record(s) lack coordinates and no token/id "
                "blocking key applied — those records reached no candidate "
                "pair. Add a text or id comparator, or pass block=None.",
                RuntimeWarning,
                stacklevel=2,
            )
    elif block == "h3":
        lat_field, lon_field = _geo_fields(comparators)
        coordless = sum(
            1 for r in [*list_a, *list_b]
            if r.get(lat_field) in (None, "") or r.get(lon_field) in (None, "")
        )
        if coordless:
            warnings.warn(
                f"block='h3': {coordless} record(s) lack coordinates and are "
                "compared against every record on the other side (O(n*m) for "
                "those rows). block='union' covers them with token/id keys.",
                RuntimeWarning,
                stacklevel=2,
            )
        pairs = list(_h3_candidate_pairs(
            list_a, list_b, lat_field=lat_field, lon_field=lon_field,
        ))
    elif block is None:
        pairs = [(i, j) for i in range(n_a) for j in range(n_b)]
    else:
        raise ValueError(
            f"unknown block strategy {block!r}; use 'union', 'h3' or None"
        )

    if retrieve is not None:
        added = _add_retrieved(list_a, list_b, pairs, retrieval,
                               retrieve, retrieve_k, retrieve_field)
        strategy_info = {**(strategy_info or {}), "retrieved": added}

    initials_of_pair: dict[tuple[int, int], dict[str, Any]] = {}
    if initials and initials_field is not None:
        from arche.resolve._initials import initials_pairs

        initials_of_pair, capped = initials_pairs(
            list_a, list_b, initials_field, cap=initials_cap)
        added = _add_linked(pairs, retrieval, initials_of_pair, "initials", block)
        strategy_info = {**(strategy_info or {}), "initials": added,
                         "initials_capped": capped}
    alias_of_pair: dict[tuple[int, int], dict[str, Any]] = {}
    if aliases is not None and initials_field is not None:
        from arche.identity._hashed import hashes_of

        by_hash: dict[int, list[int]] = {}
        for j, rb in enumerate(list_b):
            for h in hashes_of(rb.get(initials_field)):
                by_hash.setdefault(h, []).append(j)
        for i, ra in enumerate(list_a):
            for h in aliases.partners_of(ra.get(initials_field)):
                for j in by_hash.get(h, ()):
                    alias_of_pair.setdefault((i, j), {"source": aliases.source, "side": "a"})
        added = _add_linked(pairs, retrieval, alias_of_pair, "alias", block)
        strategy_info = {**(strategy_info or {}), "aliases": added}

    n_cand = len(pairs)
    reduction_ratio = round(1.0 - (n_cand / full), 4) if full else 0.0

    # --- rerank block context: for each a, the b's blocked with it --------
    text_fields: tuple[str, ...] = tuple(
        spec["field"] for spec in comparators
        if spec.get("kind") in _TEXT_KINDS and "field" in spec
    )
    block_of_a: dict[int, list[int]] = {}
    if rerank:
        for i, j in pairs:
            block_of_a.setdefault(i, []).append(j)

    # --- provenance pins (hashed into every edge's decision_id) ----------
    # Imported here, not at module level: arche.ids itself imports from
    # arche.resolve, so a module-level import is a circular-import landmine
    # whenever arche.ids is the first entry point.
    from arche.ids import content_hash, edge_decision_id

    pins: dict[str, Any] = {
        # WIRE FORMAT — do not rename. This string and the
        # ``arche.crosswalk_edge.v1`` schema tag below are hashed into every
        # edge's `decision_id`, so they are not Python names that follow the
        # Python vocabulary; they are the version an already-issued edge cites
        # to say which rules produced it. When the public verb `crosswalk`
        # becomes `reconcile`, these two strings stay exactly as they are.
        # Renaming them to match the new verb would silently invalidate every
        # edge ever signed, which is the one failure this pin exists to make
        # impossible. Bump to `.v2` only for a deliberate format change.
        "engine": "crosswalk.v1",
        # The FULL digest. This used to be truncated to 16 hex characters, which
        # is 64 bits: fine against accident, not fine against anyone who wants
        # two comparator sets to pin identically, and the field is called
        # `comparators_sha256` so it should hold one. A pin exists so a third
        # party can check which configuration produced a decision, and a pin
        # that can be collided on purpose cannot do that.
        "comparators_sha256": content_hash(comparators, prefix="cmp").split(":")[-1],
        "block": "external" if candidate_pairs is not None else block or "none",
        "threshold": threshold,
        "review_margin": review_margin,
        "distinctive_floor": distinctive_floor,
        "tf": "provided" if tf is not None else None,
    }
    # Two switches that change verdicts, pinned only when they depart from the
    # default so that runs which never touched them keep the ids they had.
    # `rerank` moves scores by the other candidates in a record's block, and
    # `distinctive_kinds` decides which comparators can clear the gate; leaving
    # either out let two runs disagree on a verdict with identical pins.
    if rerank:
        pins["rerank"] = True
    # What a `match` asserts. `same_as` (the default) says the two records are
    # one entity. `operated_by` says each record on the left is a SITE run by
    # the record on the right -- a factory and the company that owns it -- so a
    # match links them without making them one thing. Declared for the whole
    # run, because it is a statement about what the two lists ARE, not a
    # property any one pair could reveal. Pinned, so every receipt says which.
    if relation not in RELATIONS:
        raise ValueError(f"relation must be one of {sorted(RELATIONS)}, got {relation!r}")
    if relation != "same_as":
        pins["relation"] = relation
    if unique_match not in (True, False, "name_only"):
        raise ValueError(
            f'unique_match must be True, False or "name_only", got {unique_match!r}')
    if unique_match:
        pins["unique_match"] = unique_match
    if min_gap:
        pins["min_gap"] = min_gap
    # Who was compared changes no pair's own score, so it is pinned only where
    # a decision reads the other candidates, or where the caller chose it. Runs
    # that did neither keep the decision ids they had.
    if block == "union" and candidate_pairs is None and (
            rerank or unique_match or min_gap or block_keep != BLOCK_KEEP):
        pins["candidates"] = {"rule": "ranked_words@1", "keep": block_keep}
    if tuple(distinctive_kinds) != _DISTINCTIVE_KINDS:
        pins["distinctive_kinds"] = sorted(distinctive_kinds)
    if code_tf:
        # The code table is a scoring input: it decides whether a shared code is
        # identifying, so two runs with different tables can reach different
        # verdicts on the same pair. An input that changes a decision has to be
        # named in the pin, or `decision_id` claims a reproducibility it does
        # not have. This is the discipline the place pack already follows with
        # `shipped:place@sha256:...`.
        import hashlib as _hashlib

        pins["code_tf"] = {
            str(category or "default"): "codes@sha256:" + _hashlib.sha256(
                repr(sorted(table._as_counts().items())).encode()
            ).hexdigest()
            for category, table in code_tf.items()
        }
    # The other shipped scoring inputs, by the same rule as `code_tf` above.
    # Without these, two runs that disagree on a verdict because a shipped
    # vocabulary changed are indistinguishable by their pins.
    if (asset_pins := _shipped_asset_pins(comparators)):
        pins["data_assets"] = asset_pins
    if extra_pins:
        _check_extra_pins(extra_pins, pins)
        pins.update(extra_pins)
    if candidate_pairs is not None:
        pins["candidate_provider"] = candidate_pins
    if retrieve is not None:
        pins["retriever"] = {**retrieve.pins(), "k": retrieve_k, "field": retrieve_field,
                             "mode": "added_to_blocking"}
    if aliases is not None:
        pins["aliases"] = aliases.pin()
    if initials:
        pins["initials"] = {"version": 1, "field": initials_field, "cap": initials_cap,
                            "min_letters": 3, "decides": "never alone"}

    # --- score + band -----------------------------------------------------
    matches: list[dict[str, Any]] = []
    place_of_edge: list[tuple[int, int]] = []
    name_only: list[dict[str, Any]] = []
    floor = threshold - review_margin
    scores_of_a: dict[int, list[tuple[float, int]]] = {}
    for i, j in pairs:
        ra, rb = list_a[i], list_b[j]
        initials_hit = initials_of_pair.get((i, j))
        alias_hit = alias_of_pair.get((i, j))
        if initials_hit is None and alias_hit is not None:
            initials_hit = alias_hit
        if initials_hit is not None:
            # Scored as if the acronym were the other record's name: the name
            # comparators then agree, and every other field speaks as usual.
            full = (rb if initials_hit["side"] == "a" else ra)[initials_field]
            scored = _score_pair(
                {**ra, initials_field: full} if initials_hit["side"] == "a" else ra,
                {**rb, initials_field: full} if initials_hit["side"] == "b" else rb,
                comparators, tf, distinctive_kinds, code_tf)
        else:
            scored = _score_pair(ra, rb, comparators, tf, distinctive_kinds, code_tf)
        if scored is None:
            continue
        score, distinctive_max, conflict, evidence, uncorroborated = scored

        if rerank:
            a_text = _rerank_text(ra, text_fields)
            b_text = _rerank_text(rb, text_fields)
            other_texts = [
                _rerank_text(list_b[k], text_fields)
                for k in block_of_a.get(i, ())
                if k != j
            ]
            score = rerank_score(score, a_text, b_text, other_texts, tf)

        # Decide on the values the receipt records, not on the unrounded ones.
        # Otherwise a score within 5e-5 of a threshold can be decided one way
        # here and the other way on a machine whose last float bits differ,
        # while both write the same rounded number into the receipt -- and a
        # reader of the receipt cannot tell which side of the line it fell.
        score = round(score, 4)
        distinctive_max = round(distinctive_max, 3)
        top = scores_of_a.setdefault(i, [])
        top.append((score, j))
        if len(top) > 2:
            top.remove(min(top))
        if score < floor:
            continue
        decision = "match" if score >= threshold else "review"
        # Distinctive-signal gate + conflict flag: a shared location can never
        # auto-merge two records without a distinctive signal clearing the
        # floor, no admin-unit disagreement, and no geographic impossibility.
        if decision == "match" and (
            distinctive_max < distinctive_floor or conflict
        ):
            decision = "review"
        edge = {
            "a_id": ra.get(id_field, i),
            "b_id": rb.get(id_field, j),
            "score": score,
            "decision": decision,
            "evidence": evidence,
            "distinctive_max": distinctive_max,
        }
        if decision == "match" and uncorroborated:
            # Numeric, like `ambiguous`: the edge is hashed, and a flag a
            # masked pack could rewrite would cost it its verifiability.
            edge["decision"] = "review"
            edge["uncorroborated"] = 1
        if (candidate := retrieval.get((i, j))) is not None:
            edge["candidate"] = candidate
        if initials_hit is not None:
            if initials_hit is alias_hit:
                edge["alias"] = {"source": alias_hit["source"]}
            else:
                edge["initials"] = dict(initials_hit)
            if edge["decision"] == "match" and _rests_on_name(
                    ra, rb, comparators, tf, code_tf, floor=0.9):
                edge["decision"] = "review"
        matches.append(edge)
        place_of_edge.append((i, j))
        if (unique_match == "name_only" and edge["decision"] == "match"
                and _rests_on_name(ra, rb, comparators, tf, code_tf)):
            name_only.append(edge)

    if min_gap:
        for edge, (i, j) in zip(matches, place_of_edge, strict=True):
            others = [s for s, k in scores_of_a[i] if k != j]
            if edge["decision"] != "match" or not others:
                continue
            gap = round(edge["score"] - max(others), 4)
            if gap < min_gap:
                edge["decision"] = "review"
                edge["runner_up_gap"] = gap
    if unique_match == "name_only":
        hold_ambiguous([m for m in matches if m["decision"] == "match"], only=name_only)
    elif unique_match:
        hold_ambiguous(matches)
    # The reproducible address of each edge: a pure function of the (rounded)
    # evidence and the pins — no timestamp, recomputable by anyone holding the
    # same inputs. Computed after every pass that can change a decision, so
    # the id covers the decision the edge finally carries.
    for edge in matches:
        edge["decision_id"] = edge_decision_id(edge, pins)

    runner_up: list[dict[str, Any]] = []
    for i in sorted({i for i, _ in place_of_edge}):
        best, *rest = sorted((s for s, _ in scores_of_a[i]), reverse=True)
        runner_up.append({
            "a_id": list_a[i].get(id_field, i), "best": best,
            "next": rest[0] if rest else None,
            "gap": round(best - rest[0], 4) if rest else None,
        })

    matches.sort(key=lambda m: m["score"], reverse=True)
    blocking: dict[str, Any] = {
        "candidate_pairs": n_cand,
        "reduction_ratio": reduction_ratio,
    }
    if strategy_info is not None:
        blocking["strategies"] = strategy_info
    if truth_pairs is not None:
        id_of_a = [ra.get(id_field, i) for i, ra in enumerate(list_a)]
        id_of_b = [rb.get(id_field, j) for j, rb in enumerate(list_b)]
        proposed = {(id_of_a[i], id_of_b[j]) for i, j in pairs}
        blocking["recall"] = round(_blocking_recall(truth_pairs, proposed), 4)
        # The true pairs blocking never proposed: no later step can find them.
        # `metrics.explain_misses` reads this to tell them from pairs that were
        # compared and scored below the floor.
        blocking["missed"] = sorted(
            {tuple(p) for p in truth_pairs} - proposed, key=lambda p: (str(p[0]), str(p[1])))
    return {
        "matches": matches,
        "count": len(matches),
        "pins": pins,
        "runtime": runtime_record(),
        "blocking": blocking,
        "runner_up": runner_up,
    }


#: Comparators that read a name, or something read out of one.
_NAME_READING_KINDS = frozenset(
    {"name", "placename", "tftoken", "qualifier", "legal_form", "type"})


def _rests_on_name(
    ra: dict[str, Any], rb: dict[str, Any], comparators: Any, tf: Any, code_tf: Any,
    *, floor: float = 0.5,
) -> bool:
    """Whether nothing but the names supports a pair: no other weighted comparator
    agrees at ``floor`` or better."""
    for spec in comparators:
        if float(spec.get("weight", 1.0)) <= 0 or spec["kind"] in _NAME_READING_KINDS:
            continue
        sim = _field_sim(spec, ra, rb, tf, code_tf)
        if sim is not None and sim >= floor:
            return False
    return True


def hold_ambiguous(
    matches: list[dict[str, Any]], *, only: list[dict[str, Any]] | None = None,
) -> None:
    """Demote every ``match`` that is not the only plausible candidate, both ways.

    Plausible means scored ``match`` or ``review`` (every edge the engine
    keeps). Writes ``ambiguous`` -- the larger of the two competitor counts --
    onto each demoted edge. With ``only``, all of ``matches`` count as
    competitors and only the edges in it are demoted. Mutates in place; call
    before decision ids are computed.
    """
    from collections import Counter

    per_a = Counter(str(m["a_id"]) for m in matches)
    per_b = Counter(str(m["b_id"]) for m in matches)
    for m in matches if only is None else only:
        n = max(per_a[str(m["a_id"])], per_b[str(m["b_id"])])
        if m["decision"] == "match" and n > 1:
            m["decision"] = "review"
            m["ambiguous"] = n


def sign_edges(
    result: dict[str, Any],
    *,
    private_key: Any,
    kid: str,
    decisions: tuple[str, ...] = ("match", "review"),
) -> list[dict[str, str]]:
    """JWS-sign crosswalk edges — the place-decision attestation path.

    Each signed payload is the edge dict plus the run's ``pins``, under the
    ``arche.crosswalk_edge.v1`` schema — the same claim shape its
    ``decision_id`` hashes, so a verifier can recompute the id from the signed
    payload (dropping the ``decision_id`` field itself first) and confirm
    nothing was altered. Returns
    ``[{"decision_id", "jws"}, ...]`` for edges whose decision is in
    ``decisions``. Edges carry ids and numeric evidence only (never raw PII),
    so the signed artifact is as shareable as the crosswalk output itself.

    Keys come from ``arche.sign.generate_keypair()`` or your own Ed25519 key;
    verify with ``arche.sign.verify``.
    """
    from arche.ids import EDGE_SCHEMA
    from arche.sign import sign as _jws_sign

    pins = result.get("pins", {})
    signed: list[dict[str, str]] = []
    for edge in result.get("matches", ()):
        if edge.get("decision") not in decisions:
            continue
        payload = {"schema": EDGE_SCHEMA, **edge, "pins": pins}
        signed.append({
            "decision_id": edge.get("decision_id", ""),
            "jws": _jws_sign(
                payload=payload, private_key=private_key, kid=kid,
                typ="arche+jws",
            ),
        })
    return signed


# Re-exported so ``from arche.resolve.reconcile import TokenFrequencyTable``
# gives callers the table builder alongside the function that consumes it.
__all__ = ["reconcile", "sign_edges", "TokenFrequencyTable"]
