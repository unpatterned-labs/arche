# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""The v0.2 framework primitive: `Pipeline` and `Result`.

A slim composition class that wires together detection,
address parsing, jurisdiction-aware policy, and audit into a single
`process(text)` call. Replaces the v0.1 monolithic `resolve()` god-function
without breaking it (the legacy function lives on via the deprecation
shim on `arche.resolve` / `arche.pipeline`).



    from arche import Pipeline, Result

    pipeline = Pipeline(
        jurisdiction="NG",
        statute="NDPA-2023",
        detectors=["ng", "core"],
        address_parsing=True,
        audit=True,
    )
    result = pipeline.process(text)
    # result.detections      -> list[Detection]
    # result.addresses       -> list[Address]
    # result.policy_outcomes -> list[PolicyOutcome]
    # result.redacted_text   -> str
    # result.audit_log       -> list[AuditEvent]
    # result.metadata        -> dict

The v0.2 Pipeline is deliberately small (~150 LOC). The heavy lifting -
the per-country detectors, the policy engine, the address parser - lives
in their own modules. Pipeline is the *composition* layer.
"""

from __future__ import annotations

import hashlib
import warnings as _warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from arche._types import SensitivityTier

# ---------------------------------------------------------------------------
# Result schema (PRD §10.2)
# ---------------------------------------------------------------------------

@dataclass
class Detection:
    """A single detection record. Per PRD §10.2.

    This is a minimal shape that the v0.2 Pipeline emits. Existing detectors
    (`arche.detect.ng.ids.detect_nigerian_ids`, etc.) return their own
    richer records (`NationalID`, etc.); the Pipeline normalizes those into
    this canonical shape.

    Two fields populated by the statute-aware enrichment step (which runs
    inside Pipeline.process after detectors emit, before policy applies):

    -   ``sensitivity_tier`` — the per-jurisdiction PII tier the loaded
        statute assigns to this category. Defaults to MODERATE for
        standalone detector calls that bypass Pipeline (no statute
        loaded means no tier mapping).
    -   ``regulatory_citation`` — the specific statute section
        (``"NDPA-2023 s.29"``) the loaded statute cites for this
        category. ``None`` for standalone detector calls.
    """

    id: str
    category: str
    text: str
    start: int
    end: int
    confidence: float
    detector: str
    identity_class: str = "inferred"  # foundational | functional | federated | inferred
    sensitivity_tier: SensitivityTier = SensitivityTier.MODERATE
    regulatory_citation: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    """The output of `Pipeline.process(text)`. Per PRD §10.2."""

    document_hash: str
    detections: list[Detection] = field(default_factory=list)
    addresses: list[Any] = field(default_factory=list)  # arche.addr.Address (Week 3)
    policy_outcomes: list[Any] = field(default_factory=list)  # arche.policy.PolicyOutcome
    redacted_text: str = ""
    audit_log: list[Any] = field(default_factory=list)  # reserved; nothing writes it yet
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Pipeline (PRD §7.3)
# ---------------------------------------------------------------------------

class Pipeline:
    """Compose detection + policy + audit for one jurisdiction.

    This is the framework primitive; `resolve_documents`, the studio and
    `arche-mcp` build on top of it.

    Parameters
    ----------
    jurisdiction : str, optional
        ISO 3166-1 alpha-2 code (e.g. ``"NG"``). When provided, only the
        per-country detector(s) for that jurisdiction run, and the matching
        statute is loaded automatically if ``statute`` is not given.
    statute : str, optional
        Statute identifier (e.g. ``"NDPA-2023"``). When omitted, inferred
        from ``jurisdiction``: NG -> NDPA-2023, ZA -> POPIA, KE -> KENYA-DPA,
        GH -> GHANA-DPA. If neither is given, no policy is applied (raw
        detections are returned).
    detectors : list of str, optional
        Which detector packages to run. Defaults to a sensible per-country
        set when ``jurisdiction`` is provided: rule-based identifier
        detectors plus the cross-cutting names, locations, emails, phones.
    backend : str
        What proposes the personal data the rules cannot see -- names the
        lexicon does not hold, addresses written as prose, dates of birth.
        ``"basic"`` (default) runs the rule packages alone: no model, no
        download, the same output as every earlier release. ``"gliner2-pii"``
        adds GLiNER2-PII (``arche-core[detect2]``) as a proposer and raises
        if it is not installed; ``"auto"`` adds it when installed and warns
        once when it is not. A proposal never overrides a validated
        detection; see :mod:`arche.detect.model` for the merge rule.
    address_parsing : bool
        Run ``arche.addr.parse_address`` over the text. Stage 1 / Week 3
        delivery; the field exists today as a forward-compatibility hook.
    audit : bool
        Reserved: emit audit records into ``Result.audit_log`` for each
        detection and policy decision. Nothing writes the field yet.
    tokenize_salt : str
        Per-deployment salt for the ``tokenize`` policy action. Different
        salts across organizations prevent token re-identification leaks
        when redacted documents cross trust boundaries.
    judge : str, LLMConfig or callable, optional
        A language model that says whose each detail is, after everything else
        has run: ``"ollama/qwen2.5:7b-instruct"``, an :class:`arche.llm.LLMConfig`,
        or a callable from chat messages to the model's text. ``None`` (default) asks no model. Any
        provider but a local Ollama is sent the text before it is masked; see
        :mod:`arche.detect.judge`.
    overlays : list of str, optional
        Regulatory overlays (``"EU-AI-ACT"``) read last, over the finished
        outcomes; each adds its obligations to ``Result.metadata``.
    transparency_notice : str, optional
        The operator's own notice, as evidence for an overlay's transparency
        obligation. Without one that obligation reads unsatisfied.
    on_uncovered : str
        What to do when no pack covers the jurisdiction: ``"silent"``
        (default), ``"warn"``, or ``"baseline"`` for arche's conservative floor.

    Examples
    --------
    >>> from arche import Pipeline
    >>> Pipeline(jurisdiction="NG").process("Call me on 0803 555 7890.").metadata["statute_id"]
    'NDPA-2023'
    """

    #: Kept as a class attribute for the callers that already read it, but the
    #: data now lives in :mod:`arche.policy` so that anything outside the
    #: pipeline can ask the same question. See :func:`arche.policy.statute_for`
    #: for the version that explains an absence instead of returning ``None``.
    from arche.policy import STATUTE_FOR_JURISDICTION as _STATUTE_FOR_JURISDICTION

    # Jurisdictions the African detector inventory is calibrated for. Any OTHER
    # explicit jurisdiction gets cross-cutting detectors ONLY: running African
    # ID regexes on e.g. German text risks confident mislabels (a Steuer-ID is
    # 11 digits — the same shape as a NIN) entering a signed audit log.
    _AFRICAN_JURISDICTIONS = frozenset({
        "NG", "KE", "ZA", "GH", "RW", "TZ", "UG", "ET", "CI", "SN", "CM",
        "EG", "MA", "AO", "MZ",
    })

    def __init__(
        self,
        jurisdiction: str | None = None,
        statute: str | None = None,
        detectors: list[str] | None = None,
        address_parsing: bool = False,
        audit: bool = True,
        tokenize_salt: str = "",
        overlays: list[str] | None = None,
        transparency_notice: str | None = None,
        on_uncovered: str = "silent",
        backend: str = "basic",
        judge: Any | None = None,
    ):
        from arche.detect.model import resolve_backend

        if judge is not None:  # a wrong type fails here, not at the first document
            from arche.detect.judge import describe as describe_judge
            from arche.llm import as_config

            judge = as_config(judge)
            describe_judge(judge)
        self.judge = judge

        self.backend = resolve_backend(backend)
        self.jurisdiction = jurisdiction.upper() if jurisdiction else None
        self.statute_id = statute or (
            self._STATUTE_FOR_JURISDICTION.get(self.jurisdiction)
            if self.jurisdiction else None
        )
        # What to do when a jurisdiction is named but no pack covers it — the
        # United Kingdom, the United States outside HIPAA, India, Brazil, and
        # most of the world.
        #
        # This matters more than it looks. A Pipeline with no statute returns
        # `redacted_text` UNCHANGED, so `jurisdiction="GB"` protects nothing.
        # Measured on a British bank statement: `jurisdiction="NG"` produces 36
        # false TIN detections but does mask the email; `jurisdiction="GB"`
        # produces none and masks nothing. "Correcting" the jurisdiction would
        # therefore take false positives from 36 to 0 by switching protection
        # off — a flattering number bought by removing the feature.
        #
        #   "silent"   today's behaviour, kept as the default so no existing
        #              caller's output changes
        #   "warn"     same, plus a warning naming the uncovered jurisdiction
        #   "baseline" apply BASELINE.yaml, a conservative floor that is
        #              explicitly not law and says so in every citation
        #
        # `resolve_documents` passes "baseline" when it *inferred* the
        # jurisdiction, because inference plus silence is the trap above.
        if on_uncovered not in ("silent", "warn", "baseline"):
            raise ValueError(
                f"on_uncovered must be 'silent', 'warn' or 'baseline', "
                f"got {on_uncovered!r}"
            )
        self.on_uncovered = on_uncovered
        self.uncovered = bool(self.jurisdiction) and self.statute_id is None
        if self.uncovered and on_uncovered != "silent":
            if on_uncovered == "baseline":
                self.statute_id = "BASELINE"
            _warnings.warn(
                f"no statute pack covers jurisdiction {self.jurisdiction!r}. "
                + (
                    "Applying arche's baseline floor, which is a conservative "
                    "default and NOT the law of any country: every citation it "
                    "emits says so."
                    if on_uncovered == "baseline"
                    else "No statute is applied, so `redacted_text` will be "
                         "returned unchanged. Pass on_uncovered='baseline' for a "
                         "conservative default."
                ),
                UserWarning,
                stacklevel=2,
            )
        self.detector_packages = detectors or self._default_detectors()
        self.address_parsing = address_parsing
        self.audit = audit
        self.tokenize_salt = tokenize_salt
        # Regulatory overlays (e.g. "EU-AI-ACT") evaluated as the LAST step of
        # process() — they read the assembled policy outcomes + audit log and
        # stamp an obligations block into Result.metadata. transparency_notice
        # feeds the Art 50 transparency obligation; without one that obligation
        # reads unsatisfied (by design — it is operator-supplied evidence).
        self.overlays = list(overlays) if overlays else []
        self.transparency_notice = transparency_notice

        # Lazy-load the statute so importing `Pipeline` doesn't read YAML
        # at module load time. Loaded on first `process()` call.
        self._statute: Any | None = None

    def _default_detectors(self) -> list[str]:
        """Pick a sensible default detector set based on jurisdiction.

        Default routing per the 2026-05-22 detection-scope expansion CEO
        plan: every jurisdiction gets the per-country IDs PLUS the
        cross-cutting names + locations + ip + digital_id + addr.

        Callers who want narrower routing override via
        ``Pipeline(detectors=["ng"])`` — opt-out preserved for backward
        compatibility.
        """
        # `emails` is in the default set as of v0.3.0a1. It was previously
        # opt-in, on the grounds that adding it would change existing callers'
        # detections, policy outcomes and redacted text. That is true, and it
        # was the wrong trade: an email address is PII under all six shipped
        # statute packs — each maps PII-3-EMAIL to tokenize or mask with a
        # citation — and `Pipeline` is the redaction path. A redaction pipeline
        # that returns email addresses in the clear, by default, is not a
        # compatible behaviour worth preserving. Narrow with
        # `Pipeline(detectors=[...])` if you need the old output.
        cross_cutting = [
            "names", "locations", "emails", "ip", "digital_id", "addr", "core", "financial",
            "dates", "special", "records",
        ]
        if self.jurisdiction in {"NG", "KE", "ZA", "GH", "US", "GB"}:
            return [self.jurisdiction.lower(), *cross_cutting]
        if self.jurisdiction is None or self.jurisdiction in self._AFRICAN_JURISDICTIONS:
            # Unspecified (back-compat) or another African jurisdiction: the
            # multi-country African ID pack + cross-cutting.
            return ["africa", *cross_cutting]
        # Explicit NON-African jurisdiction: cross-cutting ONLY. The African ID
        # pack must not run here — an 11-digit EU identifier would confidently
        # mislabel as PII-2-NIN in a signed audit log. (The US has its own pack,
        # above; EU ID packs are future work.)
        return list(cross_cutting)

    #: African ID packs, which must not run outside Africa.
    _AFRICAN_ID_PACKS = frozenset({"ng", "ke", "za", "gh", "africa"})

    def effective_detectors(self, *, warn: bool = False) -> list[str]:
        """The detector packages that will actually run, not the ones requested.

        ENFORCED, not a default: African ID detectors must not run for an
        explicit non-African jurisdiction, because an 11-digit EU identifier
        would confidently mislabel as ``PII-2-NIN`` in a signed audit log. This
        holds even when the caller passes ``detectors=`` explicitly.

        This is a separate method because two callers need the answer and they
        must not disagree. `_run_detectors` needs it to decide what to run;
        :func:`arche.coverage.coverage` needs it to decide what *could* have
        been found. When coverage read the requested list instead, it reported
        Nigerian ID categories as detectable for a British pipeline that had
        already discarded that pack — claiming protection that was not there,
        which is the exact failure coverage exists to expose.

        ``warn`` is off by default so a coverage report can ask the question
        without emitting a warning the caller did not cause.
        """
        packages = list(self.detector_packages)
        if (
            self.jurisdiction is not None
            and self.jurisdiction not in self._AFRICAN_JURISDICTIONS
        ):
            blocked = [p for p in packages if p in self._AFRICAN_ID_PACKS]
            if blocked:
                if warn:
                    import warnings
                    warnings.warn(
                        f"African ID detector packages {blocked} skipped for "
                        f"jurisdiction {self.jurisdiction!r}: cross-region ID "
                        "regexes mislabel foreign identifiers (e.g. a German "
                        "Steuer-ID as PII-2-NIN). Use an African jurisdiction or "
                        "jurisdiction=None to run them.",
                        UserWarning,
                        stacklevel=3,
                    )
                packages = [p for p in packages if p not in self._AFRICAN_ID_PACKS]
        return packages

    def _ensure_statute(self) -> Any | None:
        if self._statute is None and self.statute_id:
            from arche.policy import load_statute
            self._statute = load_statute(self.statute_id)
        return self._statute

    # -----------------------------------------------------------------------
    # Main entry point
    # -----------------------------------------------------------------------

    def process(self, text: str) -> Result:
        """Run the configured pipeline over a document.

        Detection sources are composed according to ``detector_packages``;
        policy is applied via ``arche.policy.apply_policy`` if a statute
        is configured.

        Parameters
        ----------
        text:
            Input document.

        Returns
        -------
        Result
            Document hash, detections, addresses, policy outcomes, redacted
            text, audit log, and metadata.
        """
        doc_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

        # 1. Detection: the rule packages, then -- if a backend asks for one --
        #    a model proposing what the rules cannot see, merged so that a
        #    validated detection always outranks a proposal.
        raw_detections = self._run_detectors(text)
        detections = [self._to_detection(d) for d in raw_detections]
        model_name: str | None = None
        if self.backend != "basic":
            from arche.detect.model import merge, propose_pii

            proposals, model_name = propose_pii(text, backend=self.backend)
            if proposals:
                detections = merge(detections, proposals)

        # 1b. Whose is each one? A shared mailbox, a switchboard and a company's
        #     number are an organisation's, and the pack treats them as such.
        if detections:
            from arche.detect.owner import settle_owners

            detections = settle_owners(text, detections, jurisdiction=self.jurisdiction)
            if "names" in self.effective_detectors():
                from arche.detect.names import repeat_names

                detections = repeat_names(text, detections)

        # 1c. Opt-in: a language model answers "whose is it?" where the rules could not.
        judged: dict[str, Any] | None = None
        if self.judge is not None:
            from arche.detect.judge import judge_owners

            detections, judged = judge_owners(
                text, detections, self.judge, statute=self._ensure_statute())

        # 2. Statute-aware enrichment (Lane A 1B, 2026-05-22 detection-first
        # reposition). When a statute is loaded, walk each Detection and
        # populate sensitivity_tier + regulatory_citation from the statute
        # YAML. Standalone detector callers that bypass Pipeline get the
        # MODERATE / None defaults (documented in Detection docstring).
        statute = self._ensure_statute()
        if statute and detections:
            self._enrich_detections(detections, statute)

        # 3. Address parsing (Week 3 delivery - placeholder hook)
        addresses: list[Any] = []
        if self.address_parsing:
            import contextlib
            with contextlib.suppress(ImportError):
                from arche.addr import parse_address  # noqa: F401
                # Stage 1 address parser not yet implemented; placeholder hook.

        # 4. Policy enforcement
        if statute and detections:
            from arche.policy import apply_policy
            redacted_text, policy_outcomes = apply_policy(
                text,
                detections,
                statute,
                tokenize_salt=self.tokenize_salt,
            )
        else:
            redacted_text = text
            policy_outcomes = []

        # 5. Audit (Week 3 SQLite delivery - in-memory record for now)
        audit_log: list[dict] = []
        if self.audit:
            for det in detections:
                audit_log.append({
                    "event_type": "detection",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "document_hash": doc_hash,
                    "detection_id": det.id,
                    "category": det.category,
                    "span": (det.start, det.end),
                    "confidence": det.confidence,
                    "detector": det.detector,
                    "sensitivity_tier": det.sensitivity_tier.value,
                    "regulatory_citation": det.regulatory_citation,
                })
            for out in policy_outcomes:
                audit_log.append({
                    "event_type": "policy",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "document_hash": doc_hash,
                    "detection_id": out.detection_id,
                    "category": out.category,
                    "action": out.action,
                    "statute_id": out.statute_id,
                    "statute_reference": out.statute_reference,
                })

        result = Result(
            document_hash=doc_hash,
            detections=detections,
            addresses=addresses,
            policy_outcomes=policy_outcomes,
            redacted_text=redacted_text,
            audit_log=audit_log,
            metadata={
                "jurisdiction": self.jurisdiction,
                "statute_id": self.statute_id,
                "statute_version": statute.version if statute else None,
                "detectors": list(self.detector_packages),
                "backend": self.backend,
                "model": model_name,
                "address_parsing": self.address_parsing,
                "audit": self.audit,
                "pipeline_version": "v0.2",
                **({"judge": judged} if judged is not None else {}),
            },
        )

        # 6. Regulatory overlays — LAST, because they evaluate the assembled
        # policy outcomes + audit log (e.g. EU AI Act Art 12 logging /
        # Art 50 transparency) and stamp their obligations block into metadata.
        if self.overlays:
            from arche.policy.overlay import apply_overlay, load_overlay
            for overlay_id in self.overlays:
                apply_overlay(
                    result,
                    load_overlay(overlay_id),
                    transparency_notice=self.transparency_notice,
                )

        return result

    # -----------------------------------------------------------------------
    # File-aware entry point (delegates to arche.doc)
    # -----------------------------------------------------------------------

    def process_file(self, source: str | Any) -> Result:
        """Parse a file via ``arche.doc`` then run ``process()`` over its text.

        Requires the ``arche-core[doc]`` extra. See ``arche.doc`` for the
        full docling-backed parsing pipeline (PDF, DOCX, PPTX, XLSX, HTML,
        images, with optional OCR via ``[doc-ocr]``).

        Returns the same :class:`Result` as :meth:`process` plus
        ``metadata["source_file"]`` and ``metadata["num_pages"]`` for
        provenance.
        """
        from arche.doc import parse  # raises DoclingNotInstalledError if missing

        parsed = parse(source)
        result = self.process(parsed.text)
        result.metadata["source_file"] = parsed.source
        result.metadata["num_pages"] = parsed.num_pages
        return result

    # -----------------------------------------------------------------------
    # Introspection (PRD FR-WF-8)
    # -----------------------------------------------------------------------

    def describe(self) -> dict[str, Any]:
        """Return a structured description of what this pipeline will do."""
        return {
            "jurisdiction": self.jurisdiction,
            "statute": self.statute_id,
            "detectors": list(self.detector_packages),
            "backend": self.backend,
            **({"judge": True} if self.judge is not None else {}),
            "address_parsing": self.address_parsing,
            "audit": self.audit,
            "overlays": list(self.overlays),
        }

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _run_detectors(self, text: str) -> list[Any]:
        """Dispatch to the configured detectors and concatenate results.

        The default detector set per jurisdiction (see ``_default_detectors``)
        runs the per-country IDs plus the cross-cutting names + locations +
        addresses + IPs + digital_ids. Callers can opt-out via the
        ``detectors=`` parameter on Pipeline.
        """
        results: list[Any] = []

        packages = self.effective_detectors(warn=True)

        for pkg in packages:
            if pkg == "ng":
                from arche.detect.ng.ids import detect_nigerian_ids
                results.extend(detect_nigerian_ids(text))
            elif pkg == "ke":
                from arche.detect.ke.ids import detect_kenyan_ids
                results.extend(detect_kenyan_ids(text))
            elif pkg == "za":
                from arche.detect.za.ids import detect_south_african_ids
                results.extend(detect_south_african_ids(text))
            elif pkg == "gh":
                from arche.detect.gh.ids import detect_ghanaian_ids
                results.extend(detect_ghanaian_ids(text))
            elif pkg == "us":
                # SSN, ITIN, EIN, NPI (label-anchored where the digits alone are
                # ambiguous) and ZIP codes after a state or "ZIP" (PII-4-ZIP).
                # NANP phones ride the `core` package with the jurisdiction.
                from arche.detect.us.ids import detect_us_ids
                from arche.detect.us.zip import detect_us_zips
                results.extend(detect_us_ids(text))
                results.extend(detect_us_zips(text))
            elif pkg == "gb":
                # NHS (mod 11), NINO (HMRC prefix rules), DVLA licence (encoded
                # DOB); passport, UTR and company number only after their labels.
                from arche.detect.gb.ids import detect_gb_ids
                results.extend(detect_gb_ids(text))
            elif pkg == "africa":
                from arche.detect._africa.ids import detect_african_ids
                results.extend(detect_african_ids(text))
            elif pkg == "names":
                # African name lexicon (114 equivalence groups via YAML
                # dataset, 20-group bundled starter as fallback). Restores
                # the v0.1 "African names just work" default. Lazy-loads
                # the lexicon on first call (Lane A1/A2, 2026-05-22 eng
                # review §1 issue 4 locked decision).
                from arche.detect.names import detect_names
                results.extend(detect_names(text))
            elif pkg == "locations":
                # African city gazetteer (~104 cities + aliases). New
                # category PII-4-LOCATION (Pan-African PII Taxonomy v0.1.1).
                from arche.detect.locations import detect_locations
                results.extend(detect_locations(text))
            elif pkg == "emails":
                # Cross-cutting email detector (PII-3-EMAIL). In the default
                # set as of v0.3.0a1 — see `_default_detectors` for why it
                # stopped being opt-in.
                from arche.detect.emails import detect_emails
                results.extend(detect_emails(text))
            elif pkg == "ip":
                from arche.detect.ip import detect_ip
                results.extend(detect_ip(text))
            elif pkg == "digital_id":
                from arche.detect.digital_id import detect_digital_ids
                results.extend(detect_digital_ids(text))
            elif pkg == "addr":
                # Address parser (NG + ZA MVP). Stage 1 / Week 3 delivery;
                # full PRD §5 parser is Stage 2 grant work. Converts the
                # arche.addr.Address dataclass to canonical Detection with
                # street/city/region/country in metadata (Lane A7 from the
                # 2026-05-22 eng review §1 issue 6 locked decision).
                # Homes told in words, by label, code or coordinates run beside it.
                from arche.detect.locations.described import detect_described
                results.extend(detect_described(text, self.jurisdiction))
                try:
                    from arche.addr import parse_addresses
                    for addr in parse_addresses(text):
                        comp = addr.components
                        meta = {
                            "plot": comp.plot or None,
                            "po_box": comp.po_box or None,
                            "street_number": comp.street_number or None,
                            "street": comp.street or None,
                            # Landmark anchor is the operative locator in
                            # informal African addresses — carry it through
                            # so downstream resolution can match on it.
                            "anchor": comp.anchor or None,
                            "anchor_type": comp.anchor_type or None,
                            "more_anchors": list(comp.more_anchors) or None,
                            "neighborhood": comp.neighborhood or None,
                            "city": comp.city or None,
                            "region": comp.region or None,
                            "postal_code": comp.postal_code or None,
                            "country": comp.country or addr.country_inferred or None,
                        }
                        results.append(Detection(
                            id=f"det:address:{addr.span[0]}:{addr.span[1]}",
                            category="PII-4-ADDRESS",
                            text=addr.raw,
                            start=addr.span[0],
                            end=addr.span[1],
                            confidence=addr.confidence,
                            detector="rule:addr_parser",
                            identity_class="inferred",
                            metadata={k: v for k, v in meta.items() if v is not None},
                        ))
                except ImportError:
                    # arche.addr not installed; skip gracefully
                    pass
            elif pkg == "dates":
                # Dates, DOBs and stated ages (HIPAA identifier C). Numeric dates
                # read M/D/Y for US, D/M/Y elsewhere; metadata carries y/m/d.
                from arche.detect.dates import detect_dates
                results.extend(detect_dates(text, self.jurisdiction))
            elif pkg == "special":
                # Special-category content (health, religion, race/ethnicity, sexual
                # orientation, political, trade union): cue-anchored, precision first.
                from arche.detect.special import detect_special_categories
                results.extend(detect_special_categories(text))
            elif pkg == "records":
                # MRN, health-plan id, VIN, device id; URLs that name a person
                # (PII-8-URL) apart from those that do not (PII-8-URL_OTHER).
                from arche.detect.records import detect_record_ids
                found = [(r.start, r.end) for r in results if hasattr(r, "id_type")]
                results.extend(
                    d for d in detect_record_ids(text, self.jurisdiction)
                    if d.category != "PII-2-PASSPORT"
                    or not any(s < d.end and d.start < e for s, e in found)
                )
            elif pkg == "financial":
                # IBANs (mod-97), cards (Luhn), sort codes and labelled account numbers: every
                # statute pack governs PII-5-BANK_ACCOUNT and PII-5-CARD, and only a model
                # proposed them before.
                from arche.detect.financial import detect_financial
                results.extend(detect_financial(text))
            elif pkg == "core":
                # Phone numbers via the multi-country, prefix-validated
                # detector (PRD FR-DETECT-9). Emits PII-3-PHONE; local-format
                # numbers are interpreted against the active jurisdiction.
                from arche.detect.phones import detect_phones
                results.extend(
                    detect_phones(text, default_country=self.jurisdiction or "NG")
                )
            # A model proposer is not a package in this list; it is selected
            # by `backend=` and merged after these run (see `process`).

        return results

    @staticmethod
    def _to_detection(raw: Any) -> Detection:
        """Normalize per-country detector output into the canonical
        ``Detection`` shape.

        Two raw shapes accepted:

        1. :class:`arche.detect._base.NationalID` — the per-country
           pattern. Translates to ``PII-2-{id_type}`` with
           ``identity_class`` inferred from foundational ID list.

        2. :class:`Detection` itself — new-style cross-cutting detectors
           (``arche.detect.ip``, ``arche.detect.digital_id``) emit the
           canonical shape directly. Passes through unchanged so the
           detector controls its own category mapping.

        ``sensitivity_tier`` and ``regulatory_citation`` default to
        MODERATE / None here. They are populated by
        :meth:`_enrich_detections` immediately after this step when a
        statute is loaded.
        """
        # New-style: detector already emits canonical Detection. Pass through.
        if isinstance(raw, Detection):
            return raw

        # Old-style: NationalID → Detection conversion.
        category_id = getattr(raw, "id_type", None) or "UNKNOWN"
        identity_class = "foundational" if category_id in {
            # HUDUMA is the NIIMS number — Kenya's foundational identity under
            # the National Integrated Identity Management System, not a
            # sector-specific functional id like NHIF or a KRA PIN.
            "NIN", "NATIONAL_ID", "GHANA_CARD", "HUDUMA",
            # The SSN is the de facto US national identifier.
            "SSN",
        } else "functional"
        return Detection(
            # Detector-qualified id: span-only ids collide when two detectors
            # fire on one span, making policy-outcome lookup ambiguous.
            id=f"det:{category_id.lower()}:{raw.start}:{raw.end}",
            category=f"PII-2-{category_id}",
            text=raw.text,
            start=raw.start,
            end=raw.end,
            confidence=raw.confidence,
            detector=f"rule:{getattr(raw, 'country', 'xx').lower()}_{category_id.lower()}",
            identity_class=identity_class,
            metadata=getattr(raw, "metadata", {}) or {},
        )

    @staticmethod
    def _enrich_detections(detections: list[Detection], statute: Any) -> None:
        """Populate ``sensitivity_tier`` and ``regulatory_citation`` on each
        Detection from the loaded statute.

        Mutates the detections in place (Detection is a non-frozen dataclass).
        Called by :meth:`process` after detectors run, before policy applies,
        so policy actions have the enriched information available.

        Each detection's category is looked up in the statute's
        ``policy_mappings``. If the category is unmapped, the tier defaults
        to MODERATE and the citation remains None — consistent with the
        standalone-detector contract documented on :class:`Detection`.

        The enrichment exposes the regulatory citation at detection time, not
        just policy time — the unique differentiator vs Presidio.
        """
        for det in detections:
            det.sensitivity_tier = statute.tier_for(det.category)
            # action_for returns (action, statute_reference, rationale).
            # We surface only the statute_reference as the citation.
            _, citation, _ = statute.action_for(det.category)
            det.regulatory_citation = citation or None
