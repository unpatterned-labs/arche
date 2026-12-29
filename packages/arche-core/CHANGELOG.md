# Changelog

All notable changes to `arche-core` are documented here. Format loosely follows [Keep a Changelog](https://keepachangelog.com/) and the project uses [PEP 440](https://peps.python.org/pep-0440/) version identifiers.

## [Unreleased]

### Added
- **`reconcile` reports the runner-up.** `result["runner_up"]` has one row for each left record with an edge: its best score, the next
  best among everything compared, and the gap between them. `min_gap=` (off by default, pinned when on) holds a `match` at `review`
  when the next candidate is closer than that; the edge then carries `runner_up_gap`. Not with `names_field=` yet.
- **`block_keep=`** (default 50): how many candidates shared words propose for one record. `None` keeps all of them.
- **P.O. boxes have a field of their own, `po_box`.** They were put in `plot`, where "PO Box 991" read as a house number. It also reads
  PMB, Private Bag, Ghana's lettered boxes ("P.O. Box CT 1234") and Kenya's postcode after the box ("P.O. Box 991-00100"), and keeps a box
  written beside a street. **If you read a box from `plot`, read `po_box` instead.** The end of a word is no longer a box ("inbox 5").
- **An address keeps every landmark.** `components.anchors` has all of them in order, and `more_anchors` those after the first; `anchor`
  is still the first one named. "Behind Obodo Mosque" with a capital is now read as a landmark too.

### Changed
- **A record's candidates no longer depend on the other records in the run.** Whether a word was too common to look records up by was
  decided from its count in both lists, so a record could find its match in a small run and lose it in a large one. It is now decided
  from `list_b` alone.
- **Shared words propose the best 50 candidates, not all of them.** Candidates are ranked by how rare the words they share are; ties with
  the last are kept, and so is any candidate with the same phone, email or date. Location and shared ids add theirs as before. On 2.4
  million UK addresses, 1,000 look-ups per row: 99.5% found their address among about 50 candidates, against 99.7% among about 1,850
  before; with the postcode missing 99.1%, with two typos 98.8%. **With two typos and no postcode it finds less: 83.2%, against 89.0%.**
- **Scores and decision ids of existing runs are unchanged**, but a run may contain different pairs. The rule is pinned only where a
  decision depends on the other candidates (`rerank`, `unique_match`, `min_gap`) or where `block_keep` was set, and those ids change.
  Benchmarks: DBLP-ACM and Abt-Buy are unchanged; Febrl 4 keeps its 3,180 true matches, with 55 false (was 48); with twins and parents
  added it finds 4,149 true matches (was 4,154), or 4,368 with typo matching on (was 4,374), with the same 433 false.
- **Two landmarks in a row are one address, not two**: "behind the Total filling station, opposite the central mosque, Madina". A landmark
  belongs to the street it is next to, not to a later one. Only the first landmark is compared when matching, as before.
- **Address comparison treats a box as it did**: it counts where a box is the whole address, and is not weighed beside a street. PMBs and
  lettered boxes now count too, so scores can change where a list has them.

### Documentation
- **The README, the docs home page and `llms.txt` tell one story: linked, protected, explained.** The README is also the PyPI page (a
  test keeps the two identical), its examples run in the test suite and, in CI, on a clean install of the base wheel with their output
  checked.
- **Every headline number links to its result** on the benchmarks page, and a test fails when a number and its result disagree.
- **New pages:** [Linking sensitive records](https://unpatterned-labs.github.io/arche/how-it-works/linking-sensitive-records/) (match
  inside each organisation, share only the decision) and [arche and other tools](https://unpatterned-labs.github.io/arche/reference/compared/)
  (GLiNER, Presidio, libpostal, Pelias, Splink).
- **PII set 2 is published** (`data/er_bench/pii_set2/`): 200 invented texts, the answer key, the pass marks and results, with
  `data/scripts/benchmark_pii_set2.py` to rerun them. Numbers that could belong to real people were replaced first. GLiNER2-PII alone
  was added as a baseline, with its set-up written before the run: 81.9% hidden, 29.8% of look-alikes masked.
- `CITATION.cff`, `ROADMAP.md`, and a "Who decides" section in `CONTRIBUTING.md`. Docs and README changes now run the tests.

## [0.15.0] — 2026-12-18

Scored once on held-out text, with results fixed before the run: personal-data masking on a sealed set of 200 texts (`backend="gliner2-pii"` 92.5% of personal details hidden and 7.7% of look-alikes masked; with `judge=` and a local Qwen2.5 7B 93.3% and 4.8%; both past the 90% and 10% marks); graph facts shown to a model, on 2,127 charities (wrong matches 88 to 43); the name-history check, on 30,159 charities (flagged matches wrong 23 times as often; asking a model about them did not pass, so they go to a person). Not yet scored on held-out text: the address-parser changes (81.5% on development data), place roles v2, and `ask=` with candidates from the engine's own review edges.

### Added
- **`reconcile(..., ask=...)`: a language model settles what the engine left in review (EXPERIMENTAL, opt-in).** For each record with no match and a `review` edge, the model sees the record and up to ten candidates and answers one candidate, `none` or `not sure`. `ask` takes `"ollama/qwen2.5:7b-instruct"`, `"anthropic/claude-haiku-5-5"`, an `LLMConfig` or a callable. Edges it settled carry `asked`, `result["asked"]` counts the answers, and the model and its instructions are pinned; a batch decided this way is stored but not replayed. **Unless the model is an Ollama on this machine, the records are sent to its provider.**
- **Graph facts for the model.** With `graph=` as well, each candidate is shown what the graph knows: former names, how many others share its address, and what it owns and is owned by (`arche.identity.facts_about`). In a test fixed before it ran, on 2,127 charities whose company has another name, these facts cut Claude Haiku 5.5's wrong matches from 88 to 43, with right 1,750 and 1,774. That test chose candidates by search and by postcode; `ask=` takes them from the engine's review edges.
- **Easier to opt in.** `graph=` takes a graph, an open connection (a Neo4j session, a Ladybug or DuckDB connection, an Oxigraph store, an `rdflib.Graph`), a dict of rows, or a `.json`, `.duckdb` or RDF file (`arche.identity.load_graph`). `from_cypher` reads Neo4j sessions, and ownership and address links through a `links` query. Graphs hold `Link`s: `owns` between entities and `located_at` a place. `judge=` and `ask=` take a `"provider/model"` string (`arche.llm.as_config`).
- **Identity graphs check a match after it is made (EXPERIMENTAL).** With `reconcile(..., graph=g)`, a `match` made on a name that another entity in the graph used to have, such as a company renamed whose old name a new company took, becomes `review`. `graph_check` names those entities, and `result["identity_graph"]["sent_to_review"]` counts them; a pair a person settled as `same` is left alone. `arche.identity.name_checks(graph, records, ref_field=...)` lists records whose reference (a company number) and name point at different entities: `name_held_by_another` when another entity has or had the name, `name_not_known` when none does. Tested once on 30,159 charities of England and Wales against Companies House: the first check flagged 147 of 28,037 identical-name matches (0.5%), wrong 23 times as often as the rest; the second found 63 charities whose name belongs to another company, which include 60 of the 65 wrong identical-name matches. `name_key`, `former_holders` and `MemoryGraph.entities_keyed` compare names without a leading "the" or a legal form.
- **`judge=`: ask a language model whose a detail is (opt-in).** `deidentify`, `detect_pii` and `Pipeline` take an `LLMConfig` or any callable from chat messages to text; `arche redact` takes `--judge PROVIDER/MODEL`. After the rules and the detector have run, the model may leave in clear a detail it is sure is an organisation's or only a place, and may add one that was missed, if the words are in the text. The statute pack still decides what each category means, and an unsure or unreadable answer changes nothing. Changes are listed without values in `Deidentified.judged` and kept by the ledger; the model is pinned. With Ollama each detail gets one question and the token probabilities say how sure the model is (needs an Ollama that returns `logprobs`); other providers get one request per text. **Any provider but a local Ollama is sent the text before it is masked.** On 200 invented texts not used to build it, details fully hidden went from 88.6% to 91.2% with Qwen2.5 7B and 96.0% with Claude Haiku 5.5; other details masked by mistake went from 8.4% to 5.6% and 1.4%. Off by default.
- **Whose detail is it? (`arche.detect.owner`)** A detector finds an email or a number; it does not say whose. After detection, a shared mailbox (`accounts@`), a switchboard, a company's tax or registration number, an institution and a road with no house number are now told apart from a person's, by the words around them. They become `PII-3-ORG_CONTACT`, `PII-2-RC` and `PII-4-LOCATION`, which every pack but HIPAA keeps, with its reason; `metadata` records `owner`, `was` and `why`. When the words do not say, the detail stays personal. A sole trader is a person: "trading as" keeps the number and the trader's own name masked. **This changes redacted text:** to mask organisations' contacts as before, map `PII-3-ORG_CONTACT` to `mask` in your own pack.
- **New kinds found by rule:** number plates (a company's or public vehicle is left), logins, passwords, session tokens, social handles after their platform, card security codes, US passports, business-name numbers, coordinates, GhanaPost addresses, and homes given in words ("the green house behind the mosque").
- **Names by position.** Greetings, sign-offs, "my sister X", "Tenant: X", a name column in pasted CSV, weekday given names, and names under an isiZulu prefix (*kaSibusiso*), in English, Pidgin, Swahili, isiZulu and Afrikaans. A name found once is masked everywhere in the text.

### Changed
- **Addresses are masked to their end.** The suburb, town, postcode and unit no longer stay in clear beside `[ADDRESS]`. A full UK postcode in a person's record is an address.
- **The model's proposals are checked for shape:** a bank's name is not an account number, a year is not a birth date, an acronym is not a password.
- **Pack versions** go up with the new entries: `NDPA-2023` v1.1, `GHANA-DPA` v0.3, `UK-GDPR`, `BASELINE`, `US-STATE-BREACH` v0.2, `KENYA-DPA` and `POPIA` v0.2-scaffold.
- **Studio label packs can set a minimum time per item.** `"min_seconds": 20` in `pack.json` refuses a save made sooner after the item was shown, and each saved line records the seconds spent. Checks made at a second or two per item miss what they are there to catch.
- **Addresses: corners, road endings, letter units and numbers after the street.** A corner is read as one road ("Cnr Long & Jacaranda Streets", "c/o Fifth Avenue & Main Road"). A direction or "Ext" closing a road stays in it, after a numbered highway too and before a unit ("Highway 1 S", "Auburn Way N STE B", "Division Street Ext"); it used to become the suburb. A unit given by a letter ("Suite A", "STE B") is a unit, and so are Australia's short forms before a number ("U 2 259 Glen Osmond Rd", "L 4 50 Queen St"). A number after the street, as South Africa writes it ("Meyer Street 7, Newlands"), is the house number, and the places after it are read. A postcode in a comma part of its own closing the line ("Lynedoch, 7603") is read. A town that starts with "St" is a town ("St Austell"), and a known town ending in "Junction" is not a landmark ("Bondi Junction NSW 2022"). On development data, every field right: 200 blind UK, US, Australian and South African addresses already scored once (72.0% there, so now development data) go to 81.5%, and libpostal's US, GB, AU and ZA test file 82.9% to 83.4%; the African development pack is unchanged at 69.5%. Not yet tested on a fresh blind set.
- **Place roles: trips that are not going ahead, more motion words, and route lines (`place_roles` v2).** A status word in the cue's own clause makes an origin, destination or via abstain (`unknown`, evidence `status:`): plans and conditions ("if", "may", "hopes to", "planning"), the past habit ("used to", "formerly"), cancellations ("cancelled", "scrapped", "discontinued", "is off"), prohibitions ("on no account", "under no circumstances", "no lorry is permitted"), and questions for information ("do you deliver to"). A request ("can you send it to") is still a trip. Before, only a negation right before the cue counted. New cues: "left", "loaded at", "P/U", "Coll:", "Ex" (origin); "entered", "with you in", "received in", "Del:", "Destination" (destination); "stops in", "got as far as" (via); and Pidgin and Swahili motion words that need no gazetteer ("comot", "don reach", "dey go", "nimetoka", "nitafika"). Two places joined by "to" or "-" at the start of a line or clause are an origin and a destination ("Goaso to Tema."). The pack's pin changes to `arche.place_roles@v2`. The same status rule now applies to a model's proposals under `extract_places(text, propose=...)`: a proposed origin, destination or via in a trip that is not going ahead is downgraded to `unknown`, with the reason in `proposal.downgrades`. On the development half of the place-roles set (140 texts, scored against model labels, not a test): origins, destinations and vias found 42.9% to 69.5%, direction flips 0, trips not going ahead committed 18 to 2 (both requests, which the guide counts as trips). Scored once on 119 held-out texts a person labelled, it did not meet its pass marks: the rules found 41% of origins, destinations and vias, and the rules with a language model proposing 50%, against a target of 90%; 2 of 117 were given the opposite direction. Treat place roles as experimental.
- **`extract_places(text, read=...)`: a language model decides the roles (experimental).** `read` takes any callable from chat messages to the model's text, or an `LLMConfig`. The model reads the whole text and gives each place a role, whether the trip is going ahead, and the words that decided it; the rules and the cue pack are not used. A place not in the text word for word is dropped, a role whose deciding words are not in the text becomes `unknown`, and so does an origin, destination or via on a trip that is not going ahead. Whether the words support the role is the model's judgment. `result.proposal` lists everything dropped or downgraded. Scored once, with `claude-haiku-5-5` reading, on 81 new model-written texts that one person labelled: 94% of origins, destinations and vias right (77 of 82; the rules alone 44%), and 1 of 23 places on trips not going ahead still given a role. 2 of 82 were given the opposite direction, against a pass mark of 2%, so it missed that mark by one place and stays experimental. Both were requests to send a vehicle to a pickup point. The instructions now say that a pickup point is the origin; that wording came after the score and has not been scored on new texts. The default is unchanged: without `read` or `propose`, no model is called.
- **`extract_times(text, anchor=..., read=...)`: a language model says what each time means, code works out the date (experimental).** `read` takes any callable from chat messages to the model's text, or an `LLMConfig`. The model reads the whole text and describes each expression as steps from a closed list ("the coming Friday", "two days after item 1", "the first week of that month"); code applies them to `anchor`. It covers what the rules miss: a clock time whose day stands earlier in the text, "before then", and Yoruba and Hausa. Words not in the text are dropped, a clock time the rules can read is theirs, and a day with two readings stays ambiguous. Without an anchor, a relative expression still gets no date. On texts already used in development, so not a held-out result, with `claude-haiku-5-5`: 88% of expressions found and right against 63% for the rules (420 expressions). The default is unchanged: without `read` or `propose`, no model is called.
- **`GDPR` v1.1: citations checked against the Regulation.** Criminal-record data now maps to `drop` under Art 10; it fell to the default `mask` cited to Art 6. National IDs and passports are mapped explicitly (Art 4(1), and Art 87 for national IDs) instead of reaching the default. A voter card is cited to Art 4(1) and Art 87, not Art 9: it reveals no political opinion. A BVN is cited to Art 4(1), not Art 87: it is not a national identification number. Company numbers cite Recital 14 (GDPR does not cover legal persons) instead of a lawful basis, which presumed they were personal data. Ages and bare places say why they are kept: they can be personal data in context, and masking them is not required. The health rationale now says dropping is arche's choice, not a GDPR requirement. Actions are unchanged except criminal records (`mask` to `drop`).
- **`BASELINE` truncates IP addresses** (`generalize`), as GDPR does; it masked them by default.
- **Address parser: US, Australian, South African and UK address shapes.** Roads ending in `Circle`, `Circuit`, `Loop`, `Ct`, `Pl`, `Ter` and other short forms; a compass letter before or after the road (`W Bench Rd`, `Ajala Ct NW`); numbered streets (`83 Street`, `W 26 St`); house numbers like `2455-B`. A US state written with dots (`N.Y., 11216`), an Australian state and postcode (`Everton Park QLD 4053`), and `za`, `au`, `South Africa` or `Australia` at the end close an address; a US or Australian state with its code settles the country (`Brooklyn, N.Y.` was read as Kenya). South Africa's provinces and Australia's states are read as the region, and so is a UK county before the postcode, including `Cheshire East` (`Liverpool, Merseyside L3 4EN` gave Merseyside as the city). A UK postcode straight after the street or before the town is read. A suburb and its town in one part before a postcode are split when the place list knows the ending as a large town (`Everton Park Brisbane 4053`), never on a two-word town name (`Port Elizabeth`, `Old Westbury`). A building named like a road before the numbered street (`Idas Court, 4-6 Princes Road`) no longer takes the street's place. A postcode's outward code is no longer read as a unit (`RM15 5EE`). On one short line that starts with a number and ends with a postcode, the words before the first comma are the road even without a suffix (`24 Lilac, Irvine 92618`). Numbered highways are roads (`US Highway 431`, `State Route 30`, `US-302`). Units: `Apt. 3A`, `Ste 1`, `#202`, `6th Fl`, `Sixth Floor`, and a unit straight after the street no longer hides the town (`Main St Apt 456 Oakland CA`). A US state with no ZIP closes an address when it follows a comma or is written in capitals (`Canal Rd, Deltona FL`), and a state from the closing code wins over a county (`Seattle, King County, WA 98103`); a P.O. box reads the same endings. In Australia a unit before a slash is a unit (`3/12 Ajala Street` is unit 3 at number 12; elsewhere `213/215` stays a pair), and a large Australian city with a four-digit postcode settles the country, which the postcode alone gave as South Africa. On libpostal's US, GB, AU and ZA test addresses, used here as development data and so not a test, every field right went from 72.1% to 82.9%; on the African development pack it is unchanged (69.5%). Febrl 4, name and address: 3,170 true and 45 false merges, now 3,180 and 48.

### Fixed
- **`LLMConfig(provider="anthropic")` works with current Claude models.** They refuse a `temperature`, which arche always sent, and may answer with a thinking block first, which arche read as the answer. `temperature` is no longer sent to Anthropic.
- **`arche.time`: hours before their day, "last night", and lengths of time.** "between 2 and 4pm today", "from 6 to 10 this morning" and "9 to 5 on Friday" keep both ends; "last night" is the night before, not tonight; "by 8 tonight" is 20:00; "Saturday 5th" uses the number; "the Thursday before" and "the Monday after" count from the date before them; "paid before Monday", "called for Monday", "since Monday" and Swahili past verbs pick the right side of the anchor; "for ten years before" and "lasted two hours" are lengths, not dates. New: "half 3", "in like 2 wks", "the week after next", "late 2028", "end of quarter", "09/2027", "Sep '26", "June to September", "between 3rd and 9th January", "every five days", "every quarter", "monthly on the 1st", "Thursday latest", "no sooner than", Swahili month names, and Hausa "gobe" and "jiya" in mixed text. Then scored once on 299 held-out texts: 84% of expressions found and 78% of those resolved exactly, against pass marks of 90%, deadlines 56%, no relative date resolved without an anchor and no evening read as morning. It does not pass and stays experimental. A local model proposing (`propose=`, `qwen2.5:7b-instruct`) did not improve it. The set's answers had themselves failed a check by a person (10 of 15 matched at first, 12 needed), so the numbers are approximate.
- **A local Ollama model can return more than one place or time.** `extract_places(propose=...)`, `extract_places(read=...)` and `extract_times(propose=...)` asked Ollama for plain JSON, which ends the answer after one object, so every item after the first was lost. They now ask for an array.

## [0.14.0] — 2026-12-12

Not yet scored on held-out text: `extract_times(propose=...)` and the time v2 rules, and the PII detectors added here. Their sealed tests come in a later release.

### Added
- **`arche-embed-org-118m-v2` in the model registry.** v1 plus 1,005 acronym pairs (each used once). Added to TF-IDF top 10 at a fixed budget it found the right company for 0.798 of acronym-led UK company names against TF-IDF top 20's 0.560, and behind word blocking raised recall from 0.824 to 0.877 for 1.6% more pairs (E0l, preregistered, scored once). On a bare acronym alone it missed its bar (+4.5 against +5 over TF-IDF), and its first version failed the privacy test and was never released; the model card lists every attempt. v1 stays the default: choosing v2 changes the weights pinned in decision ids. Published on the Hugging Face Hub as `unpatterned-labs/arche-embed-org-118m-v2` (Apache-2.0), pinned to revision `68c42f9`.
- **`arche.identity`: identity graphs, read before matching (EXPERIMENTAL).** What is already known about who is who: the names an entity is known by (primary, former, acronym, short name, birth name, pseudonym, with source and validity dates), which entity a record is about, and assertions that two records are, or are not, the same. The terms follow Talburt (entity references resolved against an identity knowledge base). One interface, `IdentityGraph`, and one in-memory implementation, `MemoryGraph`, that every adapter reads into, so all stores answer alike and pin by content: `from_duckdb` (three tables or any DuckDB relation), `from_triples` / `from_rdf_file` (RDF: SKOS labels, schema.org names, Wikidata's P1448, P1813, P1477, P742; `owl:sameAs` and `owl:differentFrom` as assertions; any `rdflib.Graph` works), and `from_cypher` (a property graph such as Ladybug, formerly Kùzu, through the caller's own connection; `CYPHER_SCHEMA` gives the shape). No new dependency.
- **`reconcile(..., graph=g)` (EXPERIMENTAL).** Each record finds its entity, by its id or by a name only one entity has, and gains that entity's names through `names_field`; the graph's assertions between records in the two lists join `known=`. The graph's content hash is pinned; `result["identity_graph"]` says how many records it placed and how.
- **`HashedNames` and `reconcile(..., aliases=...)`: links that are personal data, shipped as hashes.** A musician's legal name behind a stage name is public knowledge (Wikidata, MusicBrainz) and still personal data, and a wheel cannot be recalled. `HashedNames` keeps each link as two keyed hashes of normalised names (whole, first and last only, two-word names either way round): given both names it confirms the link; given one it yields opaque hashes, never the other name. Someone holding a stage name and a list of guesses can test them one at a time; the key ships with the package. `bundled_artists()` is the index arche ships, built only from people whose Wikidata record could be checked (sex or gender recorded as exactly male or female), so a birth name that may be a deadname is not included. With `aliases=`, linked names are compared even where blocking did not propose them, scored as if the same, marked `alias`, and held at `review` unless another field agrees at 0.9 or better. The index's hash is pinned.
- **`reconcile(..., initials=True)`: an acronym meets the names whose initials spell it.** No name comparator joins `NPHCDA` to the `National Primary Health Care Development Agency`, and word blocking never proposes the pair; `expand_acronyms` covers only acronyms a checked table lists. With `initials=True`, a name that is wholly 3 to 8 capitals (legal form aside) is paired with every name on the other side whose initials spell it, with or without joining words, at most `initials_cap` (20) per acronym, ranked past the cap by words shared in the other fields. The pair is scored as if the acronym were the other name, carries `initials` (the acronym and the side that wrote it), and is held at `review` unless a field other than the name agrees at 0.9 or better: initials collide (on 31,000 organisation names a 3-letter acronym spelled two or more names' initials 58% of the time), so they never decide a match alone. Two-letter acronyms are not read. Off by default; when on, it is pinned.
- **`reconcile(..., names_field="names")` (EXPERIMENTAL): other names per record.** A body is known by its current name, former names, acronyms and other official spellings. Each name in a record's `names` list (strings, or dicts with `name` and `kind`) is scored as a candidate of its own, with the record's other fields; blocking and `retrieve=` see every name. One edge per record pair is returned, the best, with `matched_name` saying which name on each side matched and its kind. The kind is reported, never scored. "Federal Ministry of Health" now joins the "Federal Ministry of Health and Social Welfare" through its former name, where before it went to review. Pinned; arche engine only. Before this, callers duplicated rows per name and collapsed them afterwards.
- **`reconcile(..., known={"same": [...], "not_same": [...]})` (EXPERIMENTAL): pairs a person or an official source has settled.** A `not_same` pair is held back as far as `no_match`, which no comparator can do; a `same` pair is a `match` and keeps the score the comparators gave it, so a reader sees both. Each edge used carries `known` with its source and who decided. A pair in both lists is an error; pairs naming unknown ids are returned in `result["known"]["unknown_ids"]`. A hash of the pairs is pinned. With neither option, edges and decision ids are unchanged: the benchmark gate and X17's development half give identical results.
- **`expand_acronyms(records)`: a name that is wholly a known acronym becomes the full name, before `reconcile`.** No name comparator can see that `NPHCDA` is the `National Primary Health Care Development Agency`, because they share no word. The knowledge is in checked tables under `resolve/_data/acronyms/`: `global.json` for international bodies (8: `WHO`, `UNICEF`, `UNDP`, `AfDB`, `GIZ` and others) and `ng.json` for Nigeria (47 entries, checked twice). Every entry names the page its name was read on, the body's own site or another official page, and the date; a renamed body gives its current name and its former names with dates (`FIRS` is the Nigeria Revenue Service since 26 June 2025). The global table always applies. Each record's country picks its country table, found in order: `country=`; the record's own `country`; its other fields (a city such as Kano or Abuja, a +234 number, a naira amount, a country or US state name; two countries is no answer); the other records in the call, when all whose country was found agree. With no country found, every table applies and an acronym is expanded only when it means one body across all of them. `acronym["country_from"]` says which, so "REA, Columbus, Ohio" stays REA. An acronym with two meanings (`NCS`: the Customs Service or the Computer Society; `NCC`, `NPC`) is never chosen: the record keeps its name and lists the options. Only a whole name is read, and a lower-case word is never an acronym. Each record read keeps the name it arrived with and carries `acronyms_pin()`. Nothing inside `reconcile` changes.
- **`metrics.explain_misses(result, gold)`: why each true pair was missed.** Every gold pair lands in one bucket: `match`, `review`, `below_floor` (compared, scored under the review floor, no edge) or `never_proposed` (blocking never put the two side by side, so no later step can find it). Each bucket has a different fix. `reconcile(..., truth_pairs=...)` now also returns `blocking["missed"]`, the true pairs blocking never proposed, which this reads; without it the last two are counted together as `not_surfaced`. Edges and decision ids are unchanged.
- **`metrics.blocking_routes(list_a, list_b, gold, routes)`: recall against cost for each candidate route.** Routes are word blocking, TF-IDF top k, an encoder's top k, or pairs from anywhere else. Each is reported alone (recall, pairs, pairs per left record, gold pairs only it found) and added one at a time in order, so a route is chosen at a budget rather than by recall alone.
- **`extract_times(text, anchor=..., propose=...)`: a language model for the time expressions the rules miss, without letting it write a date.** `propose` takes any callable from chat messages to the model's text, or an `LLMConfig`, as `extract_places` does. The rules run first and the model is shown what they found. It answers in a closed form that points at the text: the verbatim span, the numbers in it, a weekday, month or day word, and the words that set the part of day (`tonight`, `pm`, `usiku`) or a deadline (`by`, `before`, `around`). The rules check that every number and word is written in the span and every cue sits next to it, read each cue with their own tables, and compute the date from the anchor. A proposal that fails is dropped; a cue that fails is removed, so a clock time with no word for evening keeps both readings. The rules' mentions stand; a verified proposal is added where they found nothing, or completes one mention with a clock time it lacked on the same day ("by Friday" and "Friday at seven pm" become "by Friday at seven pm", still a deadline). The result is a `TimeMentions` list whose `proposal` holds the model, the prompt digest, and every dropped, downgraded or superseded proposal. Not yet scored: it is arm B of the next sealed time test.
- **`llms.txt` at the documentation site's root**, for language models and agents writing code against arche: the rules that change what correct code looks like (three outcomes, branch on the decision and not the score, no anchor no date, models propose and rules decide) and a short example per task. Its examples run in the docs test.
- **`LLMConfig(seed=...)`, and Ollama settings that were ignored.** `seed` is sent to OpenAI, LiteLLM and Ollama (Anthropic has none). For Ollama, `max_tokens` is now sent (as `num_predict`), `extra={"options": {...}}` reaches the model options and other `extra` keys reach the request; before, `extra` was dropped. With no `base_url`, arche reads `OLLAMA_HOST`, as Ollama's own client does. `LLMConfig` now documents every setting, with an example.
- **`US-STATE-BREACH`, a baseline pack for the US state data-breach laws.** One pack, not fifty: it masks or drops each data element the state laws count (SSN; driver's licence or state ID; account or card number; username or email with password; passport; taxpayer ID; medical and health-insurance information; biometrics; date of birth), citing California, New York, Texas and Florida for the common elements and Arizona, Washington and North Dakota for the rest. Most states exempt redacted or encrypted data, so masking the elements takes a record out of what these laws call personal information. Everything else gets BASELINE's action and cites no statute. The breach window is 30 days, the shortest fixed deadline (California since 1 January 2026, New York, Florida, Washington). `statute_for("US")` now offers `HIPAA-SAFE-HARBOR`, `US-STATE-BREACH`, `BASELINE`.

### Changed
- **Name standardisation writes initials compact.** Initials typed letter by letter, spaced or dotted, become one token: "B.F.D.N." and "B F D N" are "BFDN", "N.P.H.C.D.A" is "NPHCDA", "O.A. Taylor" is "OA Taylor" (it used to become "O A Taylor"). One letter alone ("A Brick Project"), letters beside "&" ("M & S") and initials run into a word ("P.J.MARTINELLI") are left as they are. The initials rule reads acronyms the same way. The `name_standards` table is pinned, so decision ids of the organisation, site and legal-entity packs change; the benchmark gate is unchanged.
- **`GHANA-DPA` v0.2: section numbers checked against the Act.** Special personal data is cited to s.37 and s.96 (v0.1 cited s.20, which is consent). The breach window is now unset: s.31 says "as soon as reasonably practicable", not 72 hours. The Act has no cross-border transfer section, so the pack no longer cites one (it cited s.47, which is registration). Added: payment cards (dropped, as in every other pack; they were masked by default), passport, driver's licence, other national IDs, device IDs, cookies, criminal-record data (s.37), and company numbers (retained: the Act's personal data is about individuals). The effective date is the assent date, 10 May 2012; commencement by ministerial notice could not be confirmed. `arche.jurisdictions.ghana` says the same.
- **South African company numbers (CIPC).** `2015/123456/07` (a year, a six-digit serial, a two-digit enterprise type) and the close corporation's `CK1998/012345/23` are detected as `PII-2-RC`, with the year and, for 06, 07, 08, 21, 23 and 30, the enterprise type as metadata. A date, a one-digit ending or a year before 1900 is not one. `POPIA` maps `PII-2-RC` to `retain`: POPIA protects juristic persons, and a company number is a public-register value; it never becomes a natural person's identifier.
- **South African landlines.** Geographic numbers (011 Johannesburg, 012 Pretoria, 021 Cape Town, 031 Durban, and the rest of 01x to 05x) are phones when the `+27` is written or the text's jurisdiction is `ZA`. A bare ten-digit run starting `0[1-5]` in another country's text is not read as South African, and a number right after a tax label ("SARS tax number:") is left to the tax-reference detector. Every phone detection now says `line_type` (`mobile` or `fixed_line`) in its metadata.
- **South African legal forms**: `SOC Ltd` (state-owned company), `NPC` (non-profit company, and the older "section 21 company"), `CC` (close corporation) and `Inc` (also the US "Incorporated"). "SOC Ltd" is read whole, so it is not `LTD`; a bare "Soc." stays a society.
- **One South African tax-reference rule.** `arche.jurisdictions.south_africa.validate_tax_number` accepted any ten digits; it now uses the detector's rule (ten digits, the first 0, 1, 2, 3 or 9), so `4123456789` is no longer valid there.
- **Legal forms that one South African company can carry no longer refute each other.** "Acme Pty Ltd" and "Acme (Pty) Ltd" (read as `PTY` and `LTD`) scored 0.0 on the legal-form comparator and went to review; they are now consistent. `LTD` and `SOC Ltd`, and a close corporation against a (Pty) Ltd, are convertible (0.5: still a review unless an identifier agrees). The legal-form pin moves, so crosswalk decision ids change; the resolver benchmarks are unchanged.
- **Docstrings follow the NumPy format, and their examples run.** `extract_times`, `TimeMention`, `TimeMentions`, `arche.retrieval.models`, `model_info`, `model_path` and `TextEncoder.from_pretrained` now document every parameter, the return value, what they raise, and examples that are run as doctests. A new test holds every public name to that standard; the names written before it are listed and the list can only shrink. Three `arche.sign` examples that had never run (missing imports, an undefined name, a wrong output) were fixed.
- **The API reference is generated from the docstrings** (mkdocstrings, NumPy style): one page per public module under Reference, with every signature, parameter, return value and example. The hand-written Python API page stays as the overview and links into it. The docs build reads the source without importing it; the names `arche` and `arche.llm` load lazily are added by a small griffe extension in `docs-site/`.
- **`PlaceMention.to_dict()` and `DocumentAddressMention.to_dict()` no longer show the address by default.** With no argument they now give the value-free form the MCP server already returned: offsets, the role, the canonical cue phrase and the *names* of the address parts. The place text, the cue as written and the component values need `reveal=True`. Code that read `to_dict()["text"]` or `["components"]` must pass `reveal=True`. The HTTP `/places` reply is unchanged: the caller sent the text, so it still gets it back.

### Fixed
- **No false "incorrect regex pattern" warning when loading an encoder.** transformers 4.57.3 and later 4.57 releases take any tokenizer saved by those versions for a Mistral one and warn that its regex is wrong; `arche-embed-org-118m-v1` (a SentencePiece Unigram, with no regex) triggered it. `TextEncoder` now passes `fix_mistral_regex=False` on 4.57.x. Tokens are unchanged.
- **`legal_entity` holds two organisation names that each have a word the other lacks.** `Federal Ministry of Health` matched `Federal Ministry of Agriculture` (0.78), and `Federal Ministry of Power` matched `Federal Ministry of Health`. `rival` stays quiet there by design, because it refutes only on words that are rare in the population, and `health`, `agriculture` and `power` are common in organisation names. A new refute-only comparator, `differing_words`, holds such a pair for review when each name has a word of its own. Joining words, legal forms, country words, codes (left to `designator`) and spelling variants (containment, an abbreviation like `intl` for `international`, or Jaro-Winkler 0.85 or more) don't count. It is mutual, so a shorter name that only leaves words out (`Kestrel Dental` against `Kestrel Dental Care Limited`) is not held. On 81 marked pairs of Nigerian contract winners' names, it held 25 of the 27 different-company pairs and none of the 44 same-company pairs. The marks were made by a model, not a person, and it has not been scored on X17. Its vocabulary is pinned in the receipt as `differing_words`.
- **A model's list of proposals is no longer lost in JSON mode.** OpenAI, LiteLLM and Ollama are asked for JSON, which makes most models wrap the list the time and place prompts ask for in an object (`{"times": [...]}`). `extract_times(propose=...)` and `extract_places(propose=...)` read that object as one bad proposal and dropped it, so with an `LLMConfig` the model added nothing. An object holding one list is now read as the list.
- **A limit between a day and its time is that day's limit.** "next tomorrow b4 5pm" was the day after tomorrow and, separately, 5pm on the day the text was written; it is now one mention, `2026-11-27T17:00` with `BEFORE`. The same for `until`, `till`, `latest`, `no later than` and `on or before` ("Friday no later than 4pm", "tomorrow until 6pm") and for a part of the day ("Monday b4 evening").
- **A sentence's full stop is no longer part of a time mention, and no longer hides a short date.** "Come at 5pm." gives `5pm`, not `5pm.`, and the same holds for weekdays, month names and repeats ("every Saturday."). "We meet on 3/12." was not read at all: the short date pattern refused any dot after it, and now refuses only a dot followed by a digit ("3/12.5"). An abbreviation keeps its own dot: `5 p.m.`, `Fri.`, `5 Sept.`.
- **Days with their hours are one range, on those days.** "Monday to Friday 8-5" was two mentions, and the hours fell on the day the text was written. "Mon-Fri" was read as Monday alone, and "Mon to Sat, 9am-6pm" joined Saturday to the opening time and dropped the closing time. Now each is one `range` from the first day at the opening time to the last day at the closing time (`2026-11-30T08:00/2026-12-04T17:00`), and the same holds for one day ("Friday 8-5", "on Friday from 8am to 5pm", "on Friday between 2 and 4pm"). "from" in "from 8am to 5pm" is no longer read as a limit. Hours with no word for morning or evening ("Friday 9-11") keep both readings, with their times. Without an anchor, "Monday to Friday 8-5" was `T08:00/T05:00` and is now `XXXX-WXX-1T08:00/XXXX-WXX-5T17:00`.
- **A repeat keeps its time of day.** "every Saturday morning" was the repeat plus a separate "morning" placed on the day the text was written; it is now one `set`, `XXXX-WXX-6TMO`. The same holds for a clock time ("every Monday at 9am", `XXXX-WXX-1T09:00`; "daily at 6pm", `XXXX-XX-XXT18:00`), hours ("every weekday 8-5") and "every morning at 7". An hour with no word for morning or evening reads as the afternoon from 1 to 6 and the morning from 7 to 12, at confidence 0.6. A day and a time no longer join across a sentence's full stop ("Every Saturday. Morning is busy.").
- **Days listed after a repeat repeat too, and share its time.** "every Tuesday and Thursday at 3pm" gave a repeat for Tuesday with no time and a single Thursday, 26 November, at 15:00. It is now two repeats, `XXXX-WXX-2T15:00` and `XXXX-WXX-4T15:00`, each with its own span; the same for "every Monday, Wednesday and Friday morning", "on Tuesdays and Thursdays at 3pm" and "every Tue & Thu 9-11am". A dated day ("and on Thursday") and the next sentence stay out of the list.

## [0.13.0] — 2026-11-29

### Added
- **`extract_places(text, propose=...)`: one function for place roles, with or without a language model.** `propose` takes any callable from chat messages to the model's text, or an `LLMConfig`. The rules run first and their committed roles always stand; a model proposal only adds a place the rules missed or gives a role to one they left `unknown`, and only when its cue is in the text, next to the place, and mapped to that role by the cue pack. The result is still a list of `PlaceMention`, now a `PlaceMentions` list whose `proposal` holds the model, the prompt digest and every dropped or downgraded proposal.
- **Models by name: `TextEncoder.from_pretrained(name)`, `arche.retrieval.models()`, and `arche models list` / `arche models pull`.** `arche/_data/models.json` lists each model arche publishes with its Hub repo, pinned revision, weights digest, prefix and length. `from_pretrained` finds the files in `ARCHE_MODEL_DIR/<name>`, `~/.cache/arche/models/<name>`, or the Hub at the pinned revision, refuses files that do not digest to the listed value, and sets the prefix and length the model was trained with (passing another `prefix` or `max_length` is an error). First entry: `arche-embed-org-118m-v1`, the organisation-name encoder, published on the Hugging Face Hub as `unpatterned-labs/arche-embed-org-118m-v1` (Apache-2.0) and pinned to revision `bc760ae`. It finds a company under another of its names: on unseen LEI names its recall@10 is 0.775 against 0.675 for character TF-IDF outside Africa, and on renamed UK companies +2.6 points over TF-IDF. It proposes candidates; matching a renamed company end to end did not improve, because the comparators still decide on the names. The model card lists every test, passed and failed.
- **`reconcile(..., retrieve=encoder, retrieve_k=10)`**: an encoder's nearest right records by name are added to arche's own blocking for each left record, for lists where one organisation is written differently and shares no word to block on. The comparators and the gate still decide; an encoder-only pair's edge carries `candidate` (route and cosine, never part of the score), the encoder's pins go into every decision id, and `blocking.strategies.retrieved` counts the added pairs. Refused with `candidate_pairs`, with `block=None`, and on the Splink backend; `backend="auto"` stays on the arche engine when an encoder is given. Docs: "Find organisations by another name".
- **Studio pair review reports its pace and its planted controls**, as Check mode does. Each mark records the seconds its card was open (a new `seconds` column, added in place to existing state files). A pack may carry a `control` column (1 = a pair made wrong on purpose) that never reaches the browser. Export writes `<pack>_review_summary.json` beside the reviewed copy, with the median seconds a pair, how many were under 3 seconds, how many planted pairs were caught or passed as same, and how many calls gave a reason; the page shows the same line.

### Changed
- **`arche.llm.extract_places_llm` is deprecated** in favour of `extract_places(text, propose=...)`. It still returns the model's verified proposals alone, with a `DeprecationWarning`.
- **`arche.time` v2 rules (still experimental), built on a development set only; not yet scored on held-out text.**
  - Tense: the tense marker nearest the date decides its direction, future markers (will, due, planned, booked, estimated, next) count, and a passive "-ed" ("will be dispatched") is no longer read as past. "Last" alone no longer means past.
  - A date with no year and no tense is the nearest occurrence: "18 December", written on 2 December, is this month's.
  - Deadline and start marks: the cue inside a mention counts ("by wednesday"); `due`, `by close of business`, `kabla ya` (Swahili before) and `b4` are read; `since`, `from`, `starting` and `effective` give `AFTER` (TIMEX3), and `START` stays for "early July".
  - A clock time with no am or pm, standing alone, is the next one after the anchor on the anchor's day ("ready at 4:45", written at 16:00, is 16:45), otherwise 1 to 6 o'clock reads as the afternoon; both readings are kept. "till midnight" is the coming midnight. `17h30` and `10ish` are read.
  - Read now: durations without a cue word ("45 mins", "7 hrs 30 mins", "one and a half hours", "a two-week recess"), Swahili durations and repeats ("siku tano", "kila mwezi"), `hourly`, plural weekdays ("on Saturdays"), day ranges ("9-16 Aug", "17th–28th February"), fixed holidays (Christmas, Boxing Day, New Year's Day, Workers' Day, Valentine's Day), `2027/11/18`, "9 August next year", Swahili `alasiri` (afternoon), and Hausa without `language="ha"` when the text has enough Hausa function words, with `da safe`, `da rana`, `da yamma`, `da dare`.
  - "Wednesday 3 June" is one mention, dated by the date. "last Wednesday" gives the most recent one first (both readings kept); "next weekend" and "the end of the week" said on a Sunday give both weeks.
  - Text longer than 20,000 characters is read in parts, cut at a sentence end, instead of stopping at character 20,000.
  On the development half of the time test set: expressions found 86.5% to 96.1%, resolved exactly 76.4% to 90.6%, ambiguity marked 62.5% to 100% (8 items), deadlines 19.0% to 85.7%, evening read as morning 3 to 0. A new sealed set scores it.
- **Scoring is about 2.8 times faster, with identical decisions.** `name_countries` tried all of its country patterns on every name and was half of all scoring time for the organisation packs; it now tries only those whose first word the name contains, in the same order, and caches per name. Jaro-Winkler and the token-sort ratio no longer import their library on every call (1.7M imports for 73,769 pairs), and Jaro-Winkler, unit and designator readings are cached per string. UK Open Supply Hub sites against Companies House: 2.98 s to 1.06 s for 12,566 pairs; CQC providers against Companies House, 40 districts: 19.1 s to 6.7 s for 73,769 pairs. Every edge and decision id is the same before and after on both.
- **CI: a stuck test fails with its stack instead of the job being cancelled.** The test run uses `pytest-timeout` (5 minutes a test, thread method, which works on Windows) and lists the 20 slowest tests.

## [0.12.0] — 2026-11-28

### Added
- **`arche.time.extract_times(text, anchor=...)` (experimental)**: time expressions and what they mean. Relative days, weekdays (`next Friday`, Nigerian `last week Tuesday`, `next tomorrow`), offsets (`two weeks from today`, `10 days ago`), dates counted from another date in the text (`2 days later`, `the day before the wedding on 12 May`), clock times, parts of day, ranges (`Monday to Friday 8-5`, `between 2 and 4pm`), periods (`end of the month`, `this weekend`, `Q3`), business and working days (`ships in 3-5 business days`; weekends skipped, and holidays when given), periods counted from an event (`30 days after invoice` keeps its offset and gives no date unless the text dates the invoice), durations and repeats, Swahili days and Swahili clock time (`saa mbili asubuhi` is 08:00), and Yoruba and Hausa day words. Each `TimeMention` carries a TIMEX3-style value, the interval it covers, a deadline mark (`by` is `ON_OR_BEFORE`) and the cue that set it. Nothing is resolved without an anchor, and every reading of an ambiguous expression (`by 6`, `3/12`, `next Friday`) is returned. Reads the first 20,000 characters of a text; split longer text first. Scored once on a sealed test set of 200 texts written by someone who had not seen the code: 86% of expressions found, 75% resolved exactly, and evening times sometimes read as morning ("tonight at 8"), so it is not yet ready to rely on.
- **Studio check mode** (`arche studio`, Check tab): a person says whether a proposed reading of a text is right (`1` right, `2` wrong with an optional correction, `3` can't tell). Check packs live under `<studio home>/check_packs` (`ARCHE_CHECK_PACKS`). A pack may hold readings made wrong on purpose; which ones never reaches the browser, and the export reports how many were caught, with the seconds spent on each item.
- **`house_number` comparator kind** (`compare_house_numbers`): the house numbers of two addresses on one road, on their own: 1.0 agree, 0.5 one missing, 0.25 a range or a letter apart, 0.0 different, silent otherwise. With weight 0 and `refutes_below` it holds a pair whose address text outvotes its number.
- **`unique_match="name_only"`** on `reconcile` (off by default): holds a match that rests on the names alone when either record has another match, so a record with no address cannot join two branches.
- **`person_typos` pack (experimental), and `near` on the `tftoken` comparator.** With `near` (off by default) a name token spelled alike, at that Jaro-Winkler similarity or better, counts towards the overlap. `person_typos` is `person` with `near` 0.90. On Febrl 4 with name, address and birth date: true matches 4,154 to 4,374 of 5,000, false 5 to 5 (twins and parents aside). `person` and its decision ids do not change.
- **Benchmark: twins and parents** (`datasets/names_dataops/bench_twins.py`), now in the gate. 800 people who share a surname, birth date or address with someone and must not merge. `person` merges 128 of 300 twins, all 300 twins whose first names look like a misspelling, and no parents; `person_typos` the same.
- **Address parser: UK and US addresses that close with a postcode.** A GB postcode or a US state and ZIP is read with or without commas and with no street, and the town before it is found with the place list. A code after the town in a comma part ("Nairobi 00100") is read. Street names may close with a direction, hold an ordinal, and end in Parkway, Trail or Pike; house numbers may have five digits.
- **Address parser: lowercase roads, and where a road name stops.** "Kanyiri road, Temanu town" is read; a road name no longer runs across a landmark word or a building. `compare_addresses` treats two streets as one when the house numbers agree and one only has the preceding line read into it. Recorded Febrl 4, name + address: precision 0.8716 to 0.9357, true merges 3,285 to 3,274, false merges 484 to 225; most of the true merges lost have differing house numbers and now go to review.
- **Place list for the address parser** (`arche.addr.places`, data from GeoNames, CC BY 4.0). Used to decide where to split an address, such as a town with no comma before it. `places.register_places(...)` adds your own names; loads on first use (about 0.5 s, 16 MB).
- **Address parser: text in all capitals or all lowercase** is read; components and `raw` come back as written.
- **Address parser: the town after a landmark, a second road or a P.O. box** is found, and the first such landmark becomes `anchor`.
- **`arche.addr.parse_locality(text)`** reads the places in an address with no street.
- **Address parser: more house-number forms, and units.** Commas after the number, ranges, pairs and layout codes are read; "No 3" and "Plot 3" give `street_number`. New `AddressComponents.unit` and `extract_unit(text)`; `unit` is not used in address comparison. More numbers are found, so pairs whose numbers differ compare lower than before.
- **`legal_entity` pack (experimental)** (`ENTITY_PACKS["legal_entity"]`): the `organisation` pack for a register of companies, without the premises refuter. New `rival` options `mutual`, `shared_overrides` and `ordinary_words`, all off by default.
- **Studio Label mode** (`arche studio`): mark the parts of a text by hand, one item at a time, with no model output shown, and export one row per item. Packs live under `<studio home>/label_packs` (`--labels` or `ARCHE_LABEL_PACKS` to point elsewhere).
- **`arche.resolve.PairDecider`**: loads a decider bundle and returns `match`, `reject` or `review` for pairs the engine holds, with the spec and weights digests in every decision. Needs `[detect2]` unless a `logit_fn` is passed. No bundle is shipped.
- **`arche.retrieval`**: `CharNgramIndex`, `TextEncoder` and `EncoderIndex` propose candidates, and `IndexedReference` pins the retriever into every decision id. Retrieval only proposes: no similarity enters a score.
- **Studio review card:** source ids side by side, and Previous reopens a decided pair. **Fixed:** a pair marked can't tell no longer stays in "Still needs a human".
- **Studio review queue redesigned:** a card with the two records aligned field by field, the engine's evidence beside them, and the calls on keys `1` `2` `3`. *Save labelled copy* is now *Export labelled copy*.
- **`arche.addr.locate`**: `plus_code`, `h3_cell`, `h3_steps` and `locate`. They name a point; they are not evidence that two records are one place.
- **Guide: Fine-tune a retriever** (`docs-site/docs/guides/fine-tune-a-retriever.md`).
- Experiment scripts, results and review packs are no longer kept in this repository.
- **`configure(torch_threads=...)`** caps torch's CPU threads around arche's model calls and restores them after. Automatic by default; `0` never touches torch.
- **`arche review parties SOURCE --out DIR`** (and `arche.doc.review_parties()`): documents to a review queue. Each document's party in one role (`--role customer` by default) and of one kind (`--entity person|organisation`) is paired with every other's and written as a pack `arche studio` opens; `--ledger FILE` records the decisions so Studio's Explain pane can read them. Documents with no such party are listed as skipped, with the reason. Masked unless `--reveal`, and a revealed pack is refused in a `review_packs/` directory, which Studio shows by default.
- **Parties on a document** (`arche.doc.parties(document)`): who a document is from and who it is to. The head of the document is split into blocks at role cues (From, To, Bill To, Sold To, Ship To, Customer, Guest, Passenger, Attn), the letterhead, an addressee line opening with an honorific, and a name alone under the letterhead; `arche.extract` reads the name in each block, and the address is the address-shaped lines straight after it. Each `Party` carries `role` (`customer`, `issuer`, `ship_to`), `kind`, `name`, `address`, `email` and the `cue` that set the role; text in no block yields no party. On the four sample invoices in `data/doc_bench` it gives the right customer on all four (a name-only hotel guest, an airline passenger beside a second traveller, an organisation under `To`, a `Bill To` person), and never the issuer.
- **References and `link()`** (`arche.references`). A *reference* is any list mentions are linked to -- a file you downloaded, a register, a hosted service -- with three members: `name`, `candidates(record, *, limit)` and `pins()`, which must name a `release`. `link(mentions, reference, entity=..., **reconcile_kwargs)` asks the reference for candidates, lets `reconcile` decide, and pins the reference's release into every decision id, so a receipt names the data it was matched against and the same pair against a newer release is visibly a different decision. A reference that does not name its release is refused. A reference only ever sees a projection of each mention (`name`, `admin_path`, `lat`, `lon`, `country` by default), never the document. `FileReference` (records, or a CSV/JSON-lines/JSON/Parquet file; release defaults to the content or file digest) is the one arche ships: candidates share a distinctive name token (type words and the blocking units' own names excluded) and sit within a radius when both have coordinates, else in the same admin unit. Hosted references (Renyi's place search) implement the same protocol in their own package; arche does not depend on them.
- **GLiNER 2.5 on MLX** (`arche.configure(gliner2_runtime="mlx")`): the general extractor runs through mlx-vlm on Apple Silicon, or on Linux/WSL2 with an NVIDIA GPU through MLX's CUDA backend. Measured on WSL2 with an RTX PRO 1000 (8 GB): about 55-85 ms a call after a one-off kernel compile, against about 6 s on MLX's CPU backend; the spans are identical to the torch runtime's and confidences agree within 0.002 (MLX's are rounded to 3 decimals). The model name in receipts carries `@mlx`, so a receipt says which runtime produced its numbers. Upstream GLiNER 2.5 checkpoints were renamed to `Gliner2ForSchemaExtraction` after mlx-vlm's port; arche writes an mlx-ready copy (links to the same weights, the architecture name mlx-vlm expects) under `~/.cache/arche/models/`, never touching the Hugging Face cache. Torch stays the default. GLiNER2-PII is span-architecture, which mlx-vlm does not run, so PII proposals stay on torch whatever the setting.
- **Names on the rules-only path.** 9,163 common South African (Zulu, Xhosa, Sotho, Tswana, Afrikaans), West African and English/US name tokens from the US Census 2010 top-3,000 surnames (public domain) and the repository's Wikidata name pairs (CC0), in `detect/_names/common_names_v1.txt`. Once one word is a name the whole name is masked -- hyphenated parts, particles (`van der`, `du`, `al-`), ALL-CAPS forms (`Pieter van der Merwe`, `MARY-JANE FOTHERINGHAM-SMYTHE`) -- with no `[NAME]-JANE` fragments. Lowercase names count only after a cue (`pt`, `patient`, `customer`, `dear`, `name:`) or as a chat handle. Document and kinship words (Tax, Invoice, Husband) and sentence-initial verbs (See, Note, Call) are never names; words that are also English words or places (Will, Bill, Rose, Mass, Boston, Ogun) count only beside another name or after a title; runs followed by Hospital/Street/State/General/Station, or preceded by St/Port/Mount, are places. Audit-set name recall 0.73 -> 0.92, whole-name 0.38 -> 0.92, precision 0.84 -> 1.00; benchmark NAME recall 0.967 -> 0.983, precision 0.785 -> 0.873.
- South African ID numbers are found in their printed 6-4-3 grouping (`800101 5009 087`).
- **United Kingdom identifier pack** (`arche.detect.gb`), run for `jurisdiction="GB"`: NHS numbers (modulus 11; a label, or the spaced `NNN NNN NNNN` form inside an allocated range), National Insurance numbers (HMRC prefix rules; HMRC's `QQ` example prefix only after a label, flagged), DVLA licence numbers (encoded birth date validated), and passport, UTR and Companies House numbers only after their labels. New `PII-2-NHS` (a person identifier). UK-GDPR maps `PII-2-NHS` and `PII-2-PASSPORT`; company numbers stay retained. Previously a GB pipeline returned every UK identifier in clear.
- **Dates, dates of birth and ages** (`arche.detect.dates`, cross-cutting): `PII-1-DOB` (a date after a birth cue), `PII-1-DATE` (any other calendar date, with an admission/discharge/death/service cue in `metadata["event"]`) and `PII-1-AGE` (`aged 93`, `93-year-old`, `93 y/o`; `metadata["over_89"]`). ISO, numeric (M/D/Y for US, D/M/Y elsewhere, calendar-checked both ways), dotted and written-month formats; two-digit years only after a cue; a document's own date ("Invoice date", "dated") is not emitted. `generalize` now reads detection metadata: any date format keeps only its year, ages over 89 become `90+`, and the birth year of anyone over 89 goes. HIPAA generalises all three; every other pack generalises DOB and explicitly retains plain dates and ages (their default would otherwise mask every appointment date). DOB recall on african_context_v0: 0/60 -> 60/60.
- **Special-category content** (`arche.detect.special`, cross-cutting, precision first): `PII-6-HEALTH`, `-RELIGION`, `-RACE`, `-SEXUAL_ORIENTATION`, `-POLITICAL_AFFILIATION` and the new `PII-6-TRADE_UNION`, from cue-anchored values (`Dx:`, `diagnosed with`, `medications:`, `Religion:`, `Ethnicity:`), membership patterns, and a short list of high-sensitivity terms (HIV, TB, schizophrenia) that count only in a sentence about a person. "Positive feedback", "union of sets", "Christian Street" and "the party arrived" are never emitted. Conditions named without a cue are not found. UK-GDPR maps the Art 9 categories (it mapped none); trade union and political affiliation are mapped in every pack. HIPAA retains all special-category content: Safe Harbor removes identifiers, not clinical information.
- **Record identifiers and URLs** (`arche.detect.records`, cross-cutting): `PII-2-MRN` and the new `PII-2-HEALTH_PLAN_ID` (label-anchored), the new `PII-8-VEHICLE_ID` (VIN, position-9 check digit unless labelled), `PII-8-DEVICE_ID` (labelled serials, Luhn-valid IMEI, MAC addresses), and URLs split into `PII-8-URL` (names or identifies a person) and the new `PII-8-URL_OTHER` (does not) so each pack states its own choice: HIPAA removes every URL; the GDPR-style packs keep a URL that identifies no one.
- **HIPAA Safe Harbor coverage, rules only: 15 of 18** identifiers (was 9 this morning and 5 truly before today); 16 with the model. Only biometrics and full-face photos have no detector.

- **United States detectors** (`arche.detect.us`), run by `Pipeline(jurisdiction="US")`: SSN (`PII-2-SSN`; never-issued ranges and known invalid numbers rejected; a bare nine-digit run only after "SSN"/"social security"), ITIN (`PII-2-ITIN`), EIN (`PII-2-EIN`; IRS-assigned prefixes), NPI (`PII-2-NPI`; Luhn over 80840, label required), NANP phones via the `core` package, and ZIP codes after a state or "ZIP" (`PII-4-ZIP`).
- **HIPAA Safe Harbor 3-digit-ZIP rule:** `generalize` on `PII-4-ZIP` keeps the ZIP3, or writes `000` for the 17 prefixes HHS lists as 20,000 people or fewer (bundled, public domain, `arche/_data/hipaa_restricted_zip3.csv`; checked against a secondary copy, not yet against HHS directly). HIPAA-SAFE-HARBOR maps PII-2-SSN, PII-2-ITIN, PII-2-EIN, PII-2-NPI, PII-4-ZIP and PII-1-DOB, and states its 18-identifier coverage as data (`safe_harbor_identifiers`): 9 of 18 by rules, 11 with the model (5 really worked before; the header claimed about 10).
- **`tests/test_statute_coverage.py`:** every pack's governed categories must be rule-detectable for its jurisdiction or explicitly listed as model-only or undetected; an allowance that stops being true fails too.
- **South Africa admin paths and boundaries.** `arche.jurisdictions.south_africa.admin_path(province, district, municipality, ward)` keyed on Municipal Demarcation Board codes (province names, codes and spellings unified; a code is kept as the code, a name folded with its unit word dropped); `nigeria.admin_path` now shares the folding in `jurisdictions/_admin.py`. `arche.resolve._geo.admin_index_from_files` builds an `AdminIndex` from boundary files the user downloaded (GeoJSON or GeoJSON-lines, gzipped or not) and returns a digest per layer for the run's pins; arche ships no boundaries. Containment scores an `admin4` (a ward under a South African municipality) at 0.9.
- **Facility types refute, by type group.** The `health_facility` pack's type comparator now refutes (demotes to review) when two names state types of different *kinds* -- a clinic and the hospital of the same town -- and stays silent within one kind, because Nigerian lists call one facility a PHC, a health clinic or a health centre. Groups are declared in `type_tokens.yaml` (`group:`), compared with `"compare": "group"`, and digested into the vocabulary pin. New South African types: community health centre (CHC), satellite clinic, and the district / regional / provincial tertiary / national central hospital tiers.
- **`health_facility_za` pack** -- `health_facility` with any facility-tier difference refuting: South Africa names its tiers officially, so `Ngangelizwe CHC` and `Ngangelizwe Clinic` are two facilities. On the WHO/KEMRI ZA list against OSM it held 122 of 653 coordinate matches, read to be overwhelmingly clinic/hospital pairs.
- **`reconcile(unique_match=True)`** — a `match` stands only when it is the only plausible (match-or-review) candidate for its left record and for its right record; otherwise it becomes `review` and the edge records `ambiguous` (the competitor count). Demotes only; pinned when on; honoured by the Splink backend; decision ids are computed after the pass. For lists with no location to tell siblings apart: on 3,000 Nigerian facilities matched by state + LGA + name with coordinates withheld, it removed every case where the name lane chose a different facility from the coordinate lane.
- **Ward level and Nigeria's admin path.** `arche.jurisdictions.nigeria.admin_path(state, lga, ward)` gives the `{admin1, admin2, admin3}` that `containment` reads, folding case and punctuation, dropping State/LGA/L.G.A/Ward suffixes and unifying FCT/Abuja and Nassarawa; `is_state()`. A containment spec may declare `levels`; the `health_facility` pack walks state → LGA → ward → settlement (ward agreement 0.8; a ward disagreement stops at the LGA and never refutes). `place` is unchanged.

- **Compass words are designators.** `North`/`South`/`East`/`West` and Hausa `arewa`/`kudu`/`gabas`/`yamma`, Yoruba `ariwa`/`guusu`: `Sarkin Yamma Health Post` (west) and `Sarkin Kudu Health Post` (south) are held, not merged; silent unless both names carry one. The designator vocabulary is now pinned in `data_assets` (`designator_markers@…`), which moves the frozen crosswalk id (edge byte-identical).

- **The ledger can un-merge.** Membership is now recomputed from the evidence whenever it changes, so a false merge can be undone. People's judgements are first-class: `assert_same` / `assert_different` / `assert_cannot_tell` / `retract` (append-only `arche_assertions`), with precedence asserted different > asserted same > computed match. A component holding a `different_from` pair is split by a minimum cut (computed edges weighted by score, asserted `same_as` never cut); when people's assertions contradict, the entity is left whole and listed by `contested()`. Superseding the decision that held an entity together (`observe`) now splits it. Entity ids are a keyed hash of the founding record: a merge keeps the id founded first, the part of a split holding the founding record keeps the id, and existing ids are kept. Every change writes a lineage event (`lineage(entity_id)`) and a membership-history row, so `entity(id, at=...)` answers what an entity was at a past time; `rebuild()` recomputes everything and reports differences (expected: none). Decisions `resolve` withheld stay withheld across re-partitions. `entity()` and `graph()` now count only active decisions and agree. A 3,000-edge batch records in ~1.3 s (was ~0.9 s). Spec invariants I1–I5 and I7 are tested, including on 40 random graphs.

- **Bank and card details on the rules-only path (`financial` detector package, in the default set).** Every statute pack governs `PII-5-BANK_ACCOUNT` and `PII-5-CARD`, but only a model proposed them, so `backend="basic"` returned UK account numbers, sort codes, IBANs and cards in the clear. `arche.detect.financial` finds IBANs (mod-97 checked), cards (Luhn checked), sort codes after "sort code", and 8–18 digit account numbers only after a label ("account", "a/c", "NUBAN"); never a bare digit run, an invoice or an order number. A labelled Nigerian NUBAN is now a bank account, not a phone: `detect_phones` skips a number straight after an account, sort code, IBAN or BVN label.
- **UK phone numbers.** `detect_phones` reads 07 mobiles, 01/02/03 numbers and `+44` forms (11 national digits) when the jurisdiction is GB or the text has `+44`; the African prefix tables didn't hold them, so a British text kept its phones.
- **A name after a title.** `detect_names` takes one to three capitalised words after Mr, Mrs, Ms, Dr, Chief, Alhaji and other titles as a name (`rule:names_title`), so a surname the lexicon lacks no longer stays in clear beside a masked first name.
- **`arche.credentials` (experimental)** — a reconcile edge as a W3C Verifiable Credential 2.0, secured as a JWS (`typ: vc+jwt`) with the existing Ed25519 signing. Three claim types (`SiteIdentityCredential`, `OperatorCredential`, `NonIdentityCredential`) and three levels: `machine` (a `match` edge, nobody looked), `adjudicated` (a reviewer's signed label is embedded and checked), `attested` (needs a resolvable, non-`did:key` issuer and reference snapshot dates). The edge (ids and numeric evidence only) and pins travel inside, so `verify_credential` recomputes the decision id; it also refuses a level the contents do not support, a label for another decision or criterion, a subject that is not the decided pair, and expiry. Trust comes only from keys the verifier supplies. No status lists or `did:web` resolution yet; the arche `@context` URL is provisional.
- **`site` entity pack** — the `organisation` pack plus a refute-only postcode (`refutes_below` 0.3). For a production site or establishment named after the business that runs it (an Open Supply Hub facility, a retailer's supplier-site list): a different postcode district demotes `match` to `review`; the same district with another unit, or a missing postcode, says nothing; it never creates a match. Supply `postcode` as its own field. On the Co-op Food Tier 1 list against Open Supply Hub it changed 19 matches to review and created none; read pair by pair, 17 were one company's different sites and 2 the same site behind a mistyped postcode. Not added to `organisation`, where a registered office is legitimately elsewhere.

- **`designator` and `country` comparators** — refute-only discriminators for names. `designator` reads unit labels (`A102`, `P4`, `LON01`, roman numerals as digits, `D 2` = `D2`) and refutes only when each name states a unit the other does not, after shared ones are set aside: `Cody Park A102` against `A103`, `Building 1` against `Building 2`, but not `Factory 1 & 2` against `Factory 2`. `country` reads country names, demonyms and common abbreviations (from the shipped restcountries snapshot, minus names that are ordinary words or brands — `Iceland`, `Malta`, `Jersey`, `Turkey` …) and refutes `Birds Eye UK` against `Birds Eye Ireland`. Both are `None` unless both names state one, carry weight 0, and can only demote a match to review. The country lexicon is pinned as `data_assets["country_markers"]`.
- **The `organisation` pack declares both.** Its frozen receipt fixture moved (pins only; the edge is byte-identical), recorded in the fixture.
- **A `health_facility` pack**: `place` plus refute-only `rival` (names compared with facility-type words stripped, and transliterated spellings tolerated via `near`) and `designator`, shipped together on its first release so that `place`'s published numbers do not move. `place` itself is unchanged.
- **Specialty facility types** in the `health_facility` vocabulary: eye, dental, laboratory, orthopaedic, psychiatric. In the shipped place table built mostly from primary-care names, `eye` and `vision` looked distinctive; `Impro Vision Eye Clinic` matched `Dupsnl Vision Eye Clinic` at 0.741.
- **`rival(..., near=)`** — opt-in Jaro-Winkler floor under which an unshared token that is a near spelling of one on the other side is not a rival. Off by default; product packs unchanged.
- **`reconcile(..., relation="operated_by")`** — a run that links sites to the organisations that run them. Pinned as `relation`; the ledger records its matches as `operated_by` with action `relate` and never unions the two records. Honoured by the Splink backend too, which previously would have swallowed it in `**_ignored`.

Measured effect on the 18 Nov UK and Nigeria runs: 45 decisions moved match → review, none created or dropped; read pair by pair, ~40 correct holds, 1 ambiguous, 3 held for a spurious reason in a lane that should declare `operated_by`. Not an accuracy figure.

- **`arche.ids.edge_decision_id` and `EDGE_SCHEMA`** — the reconcile edge id contract as one function. The engine (both backends), `sign_edges`, `verify-decisions` and Studio's Verify each carried their own copy of the hash; they now share this one, so an issuer and a verifier cannot disagree about what an id covers. Ids are unchanged.

- **`rerank` and a non-default `distinctive_kinds` are pinned.** Both change verdicts and neither appeared in the pins. Each is pinned only when it departs from the default, so runs that never touched them keep their ids.

- **A `runtime` block beside the pins** — Python, the Unicode database, `arche-core`, `jellyfish` and `rapidfuzz` versions — on `reconcile` results and in pack manifests. Recorded, deliberately **not** hashed: hashing it would move every id on every upgrade and orphan every review mark keyed by `decision_id`. A verifier can see that two runs ran in different environments without the ids churning.

### Changed
- **Organisation names are standardised before they are compared** (`organisation`, `legal_entity`, `site`; new comparator key `standardise`, table `resolve/_data/name_standards.yaml`, pinned as `name_standards`). `&` between two words is `and` (`Marks & Spencer` / `Marks and Spencer`), a dotted legal form is joined (`P.L.C.` is `PLC`), other dotted initials are read as letters (`O.A.` is `O A`), and `Co`, `Bros`, `Intl`, `Mfg` and a few others are written out. Initials around `&` (`M & S`, `M&M`) and hyphenated words (`Co-operative`) are left as they are. `MARKS & SPENCER PLC` against `MARKS AND SPENCER P.L.C.` went from review at 0.686 to a match at 1.0. On CQC providers against Companies House (dev districts) no match changed; on UK Open Supply Hub sites against Companies House, 11 matches were gained and 2 lost. Decision ids of every organisation-pack pair change, because the comparators and the pins do.
- **`compare_addresses` holds two units of one building apart.** When both addresses name a room, unit, flat, suite, shop, office, block or building of the same kind and the two differ ("Room 3" / "Room 4", "Block C" / "Block D", "Unit 2A" / "Unit 2B"), the score is at most 0.65. "Room 3" / "Room 4" scored 1.0, "Unit 5" / "Unit 6" 0.81. A unit on one side only, a floor, or a unit written another way ("Shop No. 14" / "Shop 14") does not lower it.
- **`compare_addresses` reads place words.** Two addresses with no parsed field in common are compared by the place words they share, not by letter similarity, which scores unrelated text highly. With no street, number or postcode in common the place words are added to the parsed fields. Scores and decisions on such pairs change: Febrl 4, name + address, precision 0.9357 to 0.9861, true merges 3,275 to 3,192, false merges 225 to 45. Most of the true merges lost go to review.
- **`compare_addresses` never reads a house number that does not agree as the same address.** On one road, a number that is different, missing on one side, only inside the other's range, or differs by a letter holds the score at 0.65. 124 and 128 on one road at one postcode scored 0.77. "48 - 52", "48 to 52" and "48-52" are one number, and a word before the number or a floor between it and the street no longer hides it. Febrl 4, name + address: true merges 3,192 to 3,170, false merges 45 to 45; the 22 have no house number on one side and go to review.
- **`compare_addresses` reads named buildings.** With no street, number or postcode in common, two addresses that name one building ("Ashgrove House") and contradict each other nowhere score at least 0.8, however much more one of them says.
- **`legal_entity` holds companies of one group apart** (new refute-only comparator kind `group_words`): names that differ in a word such as Holdings, Services or Properties, or in a closing letter, go to review. On CQC providers against Companies House, dev districts: wrong matches 872 to 325, right matches 8,534 to 8,525. `organisation`, whose lists hold trading names, does not carry it.

- **A name alone no longer links two people in `reconcile` or `Ledger.resolve()`.** The person pack declares `needs_support: 0.5` on its name comparators: another weighted field (date of birth, id, phone, email, address) must agree at 0.5 or better, or the pair is held at `review` with `uncorroborated: 1` on the edge. Two person records sharing nothing but a name scored 1.0 and auto-linked, while `arche.compare()` held the same pair. The rule is part of the pack, so **every person `reconcile` decision id changes** (`comparators_sha256`). Declarations accept `needs_support` on a field. Organisation and place packs are unchanged. Parrish: 265 true / 1 false linked becomes 258 true / 0 false (recall 0.9014 to 0.8776, precision 0.9962 to 1.0000); the 7 held true pairs are in review, not lost.

- **Crosswalk decision ids that pin shipped data assets move again.** The `data_assets` digests (type-token vocabulary, legal-form tables) and the `code_tf` digests were truncated to 16 hex characters — 64 bits, fine against accident and not against anyone who wants two vocabularies to pin identically, which is why `comparators_sha256` was already full length. They are now full SHA-256. Checked on the frozen receipt fixture: the edge itself (score, decision, evidence) is byte-identical; only the pin strings grew. The superseded id is recorded in the fixture's comment. The engine pin stays `crosswalk.v1`.

- **The gate decides on the values the receipt records.** `reconcile` compared unrounded scores against `threshold` and `distinctive_floor`, then wrote rounded ones into the edge. A score within half a rounding step of a threshold could therefore be decided differently on two machines while both receipts showed the same number, and a reader could not confirm the verdict from the receipt. Scores are rounded first (4 places; `distinctive_max` 3) and the gate reads those.

- **Equal-length synonyms resolve by text, not by file order.** The vocabulary digest is taken over the sorted entries, but matching took the first of two equal-length synonyms in file order, so reordering `type_tokens.yaml` could change a verdict without changing the pin. Ties now break on the synonym text, so the vocabulary behaves as the set its digest names.

- **`extra_pins` can add provenance but no longer overwrite it.** Passing `engine`, `threshold`, `comparators_sha256` or any other key the engine sets now raises `ValueError`, in both the arche and Splink backends. Previously a caller could make a receipt cite a configuration that never ran. Naming a provided frequency table under `tf` is still allowed, because it says more than the engine's `provided`.

### Fixed
- **Studio check mode keeps a note on any answer.** The note box was sent only with "wrong", so a note written on an item marked right or can't tell was dropped on save. The box is now always shown and saved with every answer; Enter saves the answer already chosen.

- **The address parser read "Lagos State" as the city.** A last part ending in State, Region, County or Province is now the region. "Ikeja, Lagos" is unchanged.
- **The `place` Splink recipe stopped on lists written in different cases** (now `place/name-coords-v2`). When one list writes names in capitals and the other does not, both are case-folded first, and the pins record it. Decision ids from Splink place runs change. New: `recipes.align_case`, `Recipe.align_case`.
- **The HIPAA pack claimed biometric and face identifiers as "detected" and US phones as covered**; no detector emitted them. Corrected.
- **`arche.coverage` did not declare the `financial` detector**, so PII-5-BANK_ACCOUNT and PII-5-CARD were reported uncovered under every pack; a new country pack was also counted into the "africa" union.
- **`ledger.entity()` no longer crashes when linked records disagree on a dict-valued field** (`TypeError: unhashable type: 'dict'`): a mention's `admin_path` without a ward against a reference's with one. Values are compared by content, so a dict written with its keys in another order is one value. Found by the end-to-end demo notebook.
- **`arche-core[detect2]` declares `protobuf`.** `transformers` 4.x (what this repository's lockfile pins) needs it to convert GLiNER's DeBERTa-v3 tokenizer and does not declare it, so a repository checkout failed to load GLiNER 2.5 while a fresh install (which gets `transformers` 5.x) did not.
- **`method=` no longer overrides what a statute keeps.** `method="mask"|"token"|"drop"` changes how a removal is rendered, not whether: a category the statute retains or audits (a company number, a city) stays in place. `Company RC 1234567 in Kano` was masked under NDPA while citing the provision that keeps it.
- **HIPAA no longer drops clinical content** (`PII-6-HEALTH` was `drop`, citing §164.514(b)); it is retained, citing (b)(2).
- **The coverage note states detector-calibration mismatches at full coverage too.** A GB pipeline reported "every category UK-GDPR governs has a detector installed" without saying the name, location and phone detectors were built for somewhere else.
- **PII fixes from the 20 Nov audit** (each pinned by its failing input in `tests/test_pii_audit_fixes.py`):
  - A Nigerian NIN after its label is masked even when it starts like a mobile (`nin 08724385469` leaked) or is spaced (`NIN 4829 173 6451`); BVN likewise. New label-anchored `NG_NIN_LABELLED` / `NG_BVN_LABELLED` run before the bare-digit patterns.
  - IPv6 addresses with more than one group after `::` (`2001:db8:85a3::8a2e:370:7334`, `fe80::1:2:3`) are detected; a lone `::`, times and MAC addresses still are not.
  - The South African ID validator requires a real calendar date (30 February was accepted) and a citizenship digit of 0, 1 or 2.
  - A payment card needs an issuer range and length as well as Luhn (16/19 digits starting 2-6, Amex 15, Diners 14; 13-digit Visa only after a card word) and no `order`/`invoice`/`ref`/`IMEI`/`serial` just before it. Every SA ID had also been tagged a CARD and, under GDPR, dropped citing PCI-DSS.
  - The ZA passport pattern is cue-anchored (`Model A12345678` was a passport); the ZA tax-reference cue no longer reaches across `invoice`/`order` (`TAX INVOICE INV-0012345678`).
  - Statute packs: BASELINE's `PII-2-NATIONAL-ID` key (never matched; the national id silently fell to the default tier) is `PII-2-NATIONAL_ID`; POPIA cites an ID number as an identifying number (s.1, s.19), not biometric information (s.26), and drops payment cards like every other pack; UK GDPR generalises IP addresses (Art 4(1), Recital 30) instead of falling to the Art 6 default.
- **Decision ids no longer depend on `PYTHONHASHSEED`.** When two shared name phrases were equally rare, `name_phrase` was the first a set yielded, so the same pair could carry a different phrase -- and a different decision id -- in a verifier's process than in the issuer's. Ties are now broken by the phrase itself; a test compares ids across four hash seeds.
- **Containment never scores a deeper agreement below a shallower one.** A level the score table did not name (e.g. a ward declared as `admin4`) scored 0.3, below the 0.6 already earned at `admin2`.
- **Receipts are no longer rewritten.** Superseding a decision updated `superseded_by` on the decision's own row; it now appends to `arche_supersessions`, and reads go through the `arche_decisions_v` view. Values already in the legacy column are still read.
- **`resolve` no longer updates a record after writing it.** The source text a record was read from is stored with it on first write. `arche_records` rows now change only through `forget`. `arche_memberships` is documented as what it is: a projection, updated in place on merge, with history in `events` and `decisions`.

- **Studio's Verify recomputes reconcile edge ids.** It applied only the pairwise contract (`dec:`), so every signed reconcile edge (`xwd:`) — including the one its own "Sign one to try" makes — was reported as "cannot be recomputed", although the signed payload carries exactly what the id is hashed over. The check that catches an id lifted from a more favourable decision never ran on the decisions people sign. It now runs, and says which contract it applied.

### Security
- **Ledger record ids are keyed.** A record id was an unkeyed SHA-256 of the raw input, so an id shared in a receipt or credential could be brute-forced back to a low-entropy value (a national id). New ledgers now compute `rec:hmac-sha256:` ids under a key generated on creation and stored in the new `arche_meta` table, or supplied with `attach(uri, record_key=...)` (one per tenant, for example), in which case only a fingerprint is stored and the key must be given on every attach. A wrong or missing key is refused, not silently re-minted. Ledgers that already hold records keep their `rec:sha256:` ids, because re-keying would orphan their decisions; they cannot take a `record_key`.
- **`Ledger.forget(record_id, reason=)`** erases a record's attributes, text and caller id and keeps its id, its decisions and its history: the erasure path. The forgotten record's decisions stay listable and verifiable by id; they can no longer be replayed. Logged as `record_forgotten`, without content.

- **Masking tokens are keyed and 128-bit; every token changes.** `tokenize` (the action NDPA applies to phone numbers, and `method="token"`) wrote `blake2b(salt + value)` at **32 bits**, with `salt` defaulting to empty. With no salt a tokenised phone number or NIN was reversible by hashing the value space, and at 32 bits two different values collide by the birthday bound at tens of thousands of distinct values — while `Deidentified.record()` links redacted copies **on token equality**, so a collision could link two people. Tokens are now keyed BLAKE2b (a MAC, not a prefix) at 128 bits. With no `salt`, a random per-process key is used: tokens agree within a run and are unlinkable outside it, rather than reversible. **Treat `salt` as a secret key.** Tokens minted before this release will not match tokens minted after it; re-tokenise both sides of any join.

- **The salt is no longer stored in the ledger.** `deidentify(..., store=)` wrote it into the decision's stored call in plaintext. It is now left out. Replay is unaffected: the decision id never depended on the key (which spans, which actions), so a replay reproduces the decision with an ephemeral key.

## [0.11.0] — 2026-11-09

### Changed

- **Every decision id issued before this version will not re-derive.** Read this first if you have stored any.

  A `decision_id` is a content hash over a decision's rounded evidence *and the pins that name what produced it*. Two shipped data assets reached a comparator and appeared in no pin: the type-token vocabulary (`type_tokens.yaml`) and the legal-form relation table (`legal_form_compat.yaml`). Measured: flipping every relation in the compat table moved `Zenith Bank Plc` against `Zenith Bank Limited` from `review` (0.9444) to `match` (0.9989) **with byte-identical pins**. The address moved, because the evidence is hashed, so nothing could be altered silently and keep its address — but the provenance record could not tell two runs apart, and neither could be reproduced from its pins.

  Four shipped frequency tables had the same gap in a different form. `_shipped_tf_pin` already appended a content version when a table carried one, but `artist`, `english`, `name` and `organisation` declared none, so a rebuilt table pinned identically to the one it replaced — and a token table is a **blocking key** as well as a comparator input, so a rebuild changes which pairs are proposed before any of them is scored.

  Both are fixed. Pins now carry `data_assets`, scoped to the assets the declared comparators actually read, so an unrelated edit cannot move an unrelated run's pin. Tables that declare no version derive one from their content at load time; a declared version still wins, so `place` (`sha256:c94f20a1c2dfba18`) and `organisation_gb` (`sha256:505fce72d9fa6d5f`) are untouched and nothing scored against them moves. `shipped:organisation` became `shipped:organisation@sha256:9237285651c88bcf`.

  **An address cannot start covering an input without changing**, so this was unavoidable, and the frozen receipt fixture is what caught it. Both superseded ids are recorded in its comment. The engine pin stays `crosswalk.v1`: the wire names did not change, only what the hash covers.

- **No evidence value is a string any more.** `share_artifact` masks every string inside the evidence, and the evidence is hashed into the decision id, so a string there cost a shared pack its verifiability the moment it was sent. The legal-form lane had briefly recorded `form_a` and `form_b` verbatim, and the identifier that overrode a form conflict by name. The forms are recoverable from the two names a working pack shows in full, and a masked pack is not adjudicated, so they are gone; the override marker is numeric. A test now fails if any evidence value is a string.

- **`backend="auto"` can route a register with no postal address.** Previously it could not, and fell back to arche's own engine without the caller having asked. See *Fixed*.

### Added

- **`PERSON_REGISTER` (`person/identity-register-v1`)** — a `person` recipe for identity registers with no postal address: the name pair, an ISO date of birth, sex and one administrative unit. `input_columns` requires only the name pair and the date of birth, so a register missing sex or an admin unit still gets the handoff. Every blocking rule carries a second key, because a patronymic surname block alone reached 24,149 records — roughly 2 billion pairs — and ran DuckDB out of memory at 1M in the Sanov scale run.

  **Its settings and blocking rules have been measured once, on one synthetic world.** They have not been through the benchmark gate `person/febrl-v1` passed, and its `benchmark=` field points at a script in another repository rather than a committed one. Treat it as the better of two options for this data, not as a tuned configuration.

- **`RECIPE_CHAIN`** — the recipes to try for an entity, in order, taking the first whose columns the records carry. One entity had exactly one recipe until now, which is why a register that did not match Febrl's schema got no handoff at all rather than one built for its own shape. The chosen recipe's name goes in the pins, and the explicit `backend="splink"` path now uses the recipe `auto` fitted rather than the entity's first one.

- **`Recipe.operating_point(false_merge_cost)`** and **`reconcile(..., false_merge_cost=...)`** — a threshold derived from a declared cost instead of swept against labels. With one wrong merge costing `c` missed duplicates and a calibrated posterior `p`, merging is the cheaper action when `p > c/(1+c)`: 1 gives 0.5, 10 gives 0.9091, 100 gives 0.9901. This is the Bayes decision rule for asymmetric costs — Tepping (1968), and Verykios, Moustakides & Elfeky (2003) — cited, not claimed. A declared cost changes verdicts, so it is pinned as `cost_policy`.

  **It is only as good as the calibration of `p`.** On the identity world a declared cost of 10 reached 1,205 where a threshold swept against truth reached 845; that 360 is the price of not having labels, and it says the posterior is not well calibrated there. Measured on DBLP-ACM's review band, the same shape: AUROC 0.8856 with an expected calibration error of 0.5993, where merging at 0.90 promised a 10% error rate and delivered 100%. Sweep against labels when you have them.

- **A calibrated monitor.** `Calibration` fits a monotone map by pool-adjacent-violators with no new dependency, and `CalibratedMonitor` wraps any monitor, rewriting the probability on the questions a probability applies to and leaving a `choice` distribution alone. The pin carries the map's digest, so two monitors fitted on different splits cannot share one. Calibration is not free: isotonic regression is monotone but not strictly so, and on DBLP-ACM's review band the ties moved AUROC 0.8856 to 0.8605 and the best achievable queue cut 86.4% to 71.6%, while the calibration error went 0.5993 to 0.0001.

- **The legal-form lane.** `legal_form_compat.yaml` says what it means when two records declare different legal forms, and the `organisation` pack reads it as a discriminator: `Zenith Bank Plc` against `Zenith Bank Limited` goes to `review` rather than merging at 1.0, and an exactly agreeing registration number outranks the conflict. Agreement on a form is neutral, not evidence — nearly every UK company is a Ltd, so a shared form says nothing about *which* one.

- **`arche review verify-decisions`** and `review.verify_decision_ids` — recompute every decision id in a pack from the pack and the pins in its manifest, with no source records, no network and no contact with whoever produced it. Shared packs now carry the pins (they did not, which made the only artifact safe to send the only one that could not be checked) and a `HOW_TO_VERIFY.txt` naming the command. `decision_ids_verifiable` says when recomputation is impossible — masking an evidence value changes what the id was computed over — so a recipient does not discover it by failing.

### Fixed

- **A register with no postcode could not reach Splink.** `Recipe.check` requires every column a recipe reads, and the only shipped `person` recipe was Splink's published **Febrl** configuration, which reads `postcode` and `street_number`. Febrl is a synthetic Australian dataset; a Nigerian national identity register has neither field, so the handoff was structurally unreachable and arche's own engine ran instead — at a cost of 3,730 against Splink's 840 on the same world, under a 10:1 false-merge policy.

  Relaxing the check would have been the wrong fix: Splink would then compare NULL against NULL on the missing columns and score that as agreement, which is the exact failure the check exists to stop. With `PERSON_REGISTER` and `RECIPE_CHAIN` the cost falls to 1,273 with zero false merges, and to 1,205 with a declared cost of 10.

- - **`resolve()` dropped a record's membership when another comparison had produced the same evidence, then died reading the entity it had not created.** A decision id is deliberately a pure function of the rounded evidence and the pins, which is what makes an edge citable: hold the same inputs and you recompute the same address. It is therefore *not* unique per record pair, and `record_batch` was using it as the idempotency key for **linking**. So when a record's only matching comparison scored the same rounded evidence as an edge already on file, the link was treated as already made, and it had been made for the other record. `resolve()` then reported `found` for a record in no entity and raised `KeyError: no entity None`.

  Linking now follows the records named by *this* batch rather than whether the receipt is new. Re-linking is safe: the union-find writes nothing when a pair is already together. The receipt is still shared, because the comparison genuinely is the same one.

  Found by the synthetic supplier benchmark at 150 suppliers, where two suppliers one digit apart in their address, `29 Zaria Road, Ogui, Enugu` and `23 Zaria Road, Ogui, Enugu`, scored identical rounded evidence against a third record. It had blocked the incremental arms there since generator 0.0.6, which is why that benchmark's paired ledger-versus-batch result is unpublished. `arche/ledger` now completes: precision 0.991, recall 0.775, one false-merge cluster on 445 records.

  `resolve()` also states the invariant it relies on instead of assuming it. A verdict of `found` is what instructs the batch to link, so a `found` record with no entity is a defect in the ledger, and the error now says that and names the record rather than failing on a null id.

### Note on the version

A minor bump rather than a patch, for one reason above the others: **stored decision ids will not re-derive.** A patch says nothing you depend on changed, and the address of every decision changed. The package is still pre-1.0 and still makes no compatibility promise — 1.0 waits for somebody outside this project to depend on it — but that is the version where this discipline starts to matter, not where it starts to apply.

## [0.10.0] — 2026-09-27

**This was cut as 1.0.0 and deliberately is not.** The code is what a 1.0 would
have shipped: the surface is reviewed and held to the documentation by a test,
the deprecations are gone, the benchmark gate passes. What is missing is the only
thing that makes a 1.0 mean anything, which is somebody depending on it. A major
version is a promise to users, and this package does not yet know who its users
are or which parts of the surface they lean on. Freezing now would freeze
guesses.

**1.0.0 when two things are true**: somebody outside this project confirms they
are running arche on their own data, and the parts they lean on have been through
at least one release without moving. Until then the surface is *stable in
practice and not promised in writing*, which is an honest position and a
different one.

**What that means if you are using 0.10.0.** The 23 names in `arche.__all__` are
the recommended surface and the ones under test; treat anything else as internal.
A breaking change to those names would be a minor-version event with a changelog
entry naming what moved and why, and there is no plan for one. `arche.addr.request`
is the exception worth knowing about: the verb `resolve_place_request` is settled,
but the dataclass fields around it moved twice on 2026-09-19 and the lane is one
world old, so read `decision_id`, `status` and the question and expect the rest
to change.

**Numbers are not an interface** either. The benchmarks page is a measurement;
rows move when the data or the engine does, and the gate exists so they move
deliberately rather than quietly.

### The surface, frozen

**`arche.__all__` is 23 names, and every one of them is on the site's Python API page.** A test holds the two lists together in both directions, so the recommended surface and the documented surface cannot drift apart. That correspondence is what a future 1.0 will promise; today it is what makes the surface *reviewable*, which is the step before promising it. A name that is importable but not in `__all__` is not recommended, and this release moved eight names into that category rather than holding up a surface nobody could read.

- **Six comparator helpers moved to `arche.resolve`**: `compare_geo`, `compare_place_qualifiers`, `load_type_vocab`, `normalize_type_token`, `split_place_name`, `to_match_record`. They are the pieces a comparator is made of, useful when you write your own and meaningless otherwise, and they sat in the package's front door beside the four verbs. `from arche import compare_geo` still works and is unchanged; `from arche.resolve import compare_geo` is the documented path, and the API page's *Comparator helpers* section is where they are written down.
- **`resolve_places` and `list_places` left the recommended surface.** They are the v0.1 directory lane: fixtures only, so on a plain install they answer with an empty report and a hardcoded `uk_gdpr_v0_hardcoded` policy. Recommending a verb that cannot do its job on a plain install is a promise the package does not keep. Both still import and behave exactly as before. For places you hold yourself, `resolve_place_request` is the lane that is promised.

### Added

- **Three caches on the incremental path, and no number moved.** `resolve()` needs every stored record of its type on every call, so a loop over arriving records re-read and re-parsed the whole stored world once per record: O(n^2) JSON for O(n) of data. It now caches the parse and validates it against the row count, which is sound because `arche_records` is append-only. Two pure functions in the comparison core were memoised at the same time, `_norm_tokens` (196,652 calls over a few thousand distinct strings on a 444-record run) and `TokenFrequencyTable.distinctiveness` (1,626,352 calls over a vocabulary of a few thousand). Measured on the synthetic supplier benchmark: the incremental arms 114 s to 97 s and 151 s to 100 s, the whole seven-arm run 281 s to 213 s, **with every reported number byte-identical**, which is how it was checked. The profile also corrected the diagnosis it started from: re-parsing was 8% of the cost, not the 90% that had been assumed, and 80% is the comparison itself.

- **An attested MCP answer names who asked, over HTTP.** `arche mcp --transport streamable-http` reads `X-Arche-Caller` from the request and puts it in the attestation's `caller`, the same header and the same meaning as `arche serve`, so one authenticating proxy answers for both surfaces. Over stdio there is no such thing as a caller: the client is the process that started the server, and `caller` stays null rather than inventing a name. The header is transport, not argument: it is not hashed into `inputs_sha256`, so an auditor recomputing that hash from the agent's transcript still gets a match.

### Removed

- **The synthetic data generator left the repository, and arche keeps a fixture instead.** `data/synthetic/` held a copy of `arche-synthetic`, which is developed in its own repository; the two had drifted in *both* directions at once, which is worse than either being behind. The other copy had gained nine modules this one never had while losing things this one has, because several were rewritten from scratch rather than ported. Also removed: the six `test_synthetic_*` modules, which tested another repository's generator rather than arche; `datasets/artists_dataops/`, which imported it; and four notebooks that opened its worlds. Nothing is lost, all of it is in this repository's history.

  **What replaced it is a 60 KB committed fixture**, `packages/arche-core/tests/fixtures/ng_supplier_fixture/`, exported through the file contract rather than an import: Parquet plus a manifest, read with `pyarrow` and nothing of the generator's. That is deliberate rather than convenient. The generator's repository is private and it is not on PyPI, and a public repository whose tests need a private package is broken for every contributor and for CI, so the dependency could not exist; the file contract is also the path somebody else's matcher takes, so exercising it is worth more than an import would be. The fixture carries the generator version and source commit, because a fixture whose provenance is unknown cannot tell you whether a changed number means the matcher moved or the data did.

  **arche keeps the thing the generator was for.** `test_labelled_cause_fixture.py` scores the organisation pack against a world where every disagreement is labelled `change`, `representation` or `error`, and asserts the ordering that matters: a legitimately changed attribute is harder to link than a re-spelling, because anything that compares the attribute reads the change as evidence against identity. It also checks that `coverage` exceeds `recall`, which is where arche's third answer shows up in a measurement. The floors are loose on purpose: 60 organisations is a regression fixture, not a benchmark, and the file beside it says so.

- **65 documentation pages left the repository.** They were excluded from the site and tracked anyway, which is the worst of both: nobody could read them on the site and everybody got them in a clone. Several described `arche.graph`, `arche.credentials` and `arche.adapters`, modules removed in 0.8.0. Every URL still answers, through the redirect map; the pages moved to the repository's own gitignored working directory. `exclude_docs` is down to one entry.
- **`arche.CoReferenceDecision`**, an alias of `arche.resolve.coreference.Receipt` that has warned since 0.7. `_DEPRECATED` is now empty, and a test fails if a name lands in it without a removal version in this changelog.
- **The v0.1 extra names `gliner`, `pii` and `splink`.** They had been aliases of `[detect]`, `[presidio]` and `[resolve]` since v0.3 and nothing in the documentation used them. An install command that names one now fails at resolution rather than quietly installing something else.

### Kept, and removed no earlier than 1.0

`arche.resolve.crosswalk` and `arche.resolve.pairwise` (each warns and forwards to `reconcile` and `compare`), `backend="regex"` as a spelling of `"basic"`, the `detect` and `runtime` extras, and the `arche-mcp` console script. Each has a replacement that does the same job and each is quiet enough to leave alone. The horizon used to read "removed at 2.0", which presumed a 1.0 that has been held: they stay until 1.0 at the earliest, and the release that removes them will say so in this file first.

### Fixed

- **The documentation site's configuration lost five blocks and a strict build did not notice.** A regex rewriting one comment in `mkdocs.yml` matched to end of file and took `extra_css`, `plugins`, `markdown_extensions`, `nav` and `extra` with it: the site lost its design system, every redirect from a pre-1.0 URL, code copy and admonitions, the curated sidebar and the social links, and `mkdocs build --strict` still passed, because MkDocs requires none of them. Restored, and there are now tests that fail when a block goes missing and when a retired page loses its redirect.
- **`replay` hands back what the decision produced**, not only a verdict on it. `replay(id).now["text"]` is the masked copy a redaction makes, `now["question"]` the question a place endpoint asks; both were recomputed and discarded, so a caller who wanted the copy had to run `deidentify` again themselves. `arche replay` prints it too. The direction is worth stating: the ledger keeps the original and the copy is re-derived from it, because `[NIN]` does not contain a national id.
- **`arche explain ID` answers for every verb.** It assumed a pairwise decision and read `why["shared"]` unconditionally, so a `red:` id died with `KeyError: 'shared'` and a `plc:` id with `KeyError: 'explanation'`. Both are ids `arche redact --store` and `resolve_place_request(store=)` hand you, so the one command that gives you an id led to a traceback. A redaction now prints its spans with the section each fell under, a place endpoint prints its question and the candidates it weighed, and a pairwise decision prints what it always did.
- `arche.detect` and `arche.resolve` are in `__all__` and now resolve from a bare `import arche`; before, they raised `AttributeError` until something else had imported the subpackage.
- `extract(backend="auto")` repeats what actually failed when GLiNER 2 is installed but cannot import (a missing protobuf, a torch build that does not load) instead of saying it is not installed.
- `arche resolve-documents --extraction-backend` offers `auto` and `basic`; `regex`, the 0.8 name, is still accepted and no longer advertised.
- User-facing strings no longer carry em-dashes: the `compare --demo` summary, the report titles, `replay` output, the argparse description, the jurisdiction inference reasons, the BASELINE statute citation, the entity-pack purposes and the detector descriptions.
- The `AUTO_SPLINK_FLOOR` comment claimed the engine runs within 3x of Splink everywhere; the result file says 52 s against 9 s at 3,081 records, and the comment now says that.

### Removed

- Repository material that no longer described the package or was not reproducible from it: the `tools/arche-studio` shim (the studio is `arche studio`), four notebooks that needed private corpora or personal documents, the 0.4.0a3 notebook run log, generated crosswalk CSVs, five one-off scripts, the 15 MB Gutenberg cache (the builder fetches it), a duplicate review pack, and the Copilot agent prompts and instructions that named modules removed in 0.8.0.

### Docs

- **The documentation site was rebuilt.** One landing page with the real command and its real output, then four sections: Get started, Guides (one job per page), How it works, Reference, and the essays under Writing. Every Python example on a published page is executed against the installed package before it is published, and two more rules are tests now: no em-dashes, and a task page shows its first example on the first screen. The look is the project's own (paper, ink, one accent used as a mark, Source Serif 4 and JetBrains Mono, no dark mode). Every URL that was published before still answers; sixty-odd older pages stay in the repository as working material and are not built.

## [0.9.0] — 2026-09-20

**Find the personal data, make a copy you can hand on, a model that proposes -- and the place a sentence means, with a receipt. Splink underneath when it should be. One image, one package, one compose file.**

### Added

- **`arche.resolve_place_request(text, action=, sources=)`: from a sentence to verified endpoints, one question, or a refusal.** *"Send it tomorrow from 123 Maple Street to the blue gate behind Elim Pharmacy, 124 Elim Streat"* becomes an origin, a destination and a time window. `spatial_mentions` reads each endpoint's role, relation (`behind`, `opposite`, `next to`), reference (`Elim Pharmacy`, with the area after its comma as `reference_qualifier`), access hint (`the blue gate`) and address, typo-tolerantly. A `PlaceSource` turns a mention into candidates with evidence: `MasterSheet` is the caller's own list and needs nothing; `Nominatim` is opt-in and empty under `ARCHE_OFFLINE`. `Policy` (0.85 / 0.15 / 0.40, a typo-tolerant match is a question) turns candidates into `verified`, `clarification_required` -- one short question, `confirm` (*is it this one?*) or `number` (*which number on Awolowo Way?*) -- `refused`, or `missing`. The action is blocked until every endpoint the policy requires is verified. `POST /places` and the `extract_places` MCP tool return the roles; the request module is provisional in 0.9 and its fields may still move.
- **A place decision is a decision.** Every `Endpoint` carries a `decision_id` (`plc:sha256:…`) over the reading, the candidates shown, the policy, the status and pinned sources -- a master sheet pins as a content hash of its rows, a live geocoder as `live` and unreplayable by declaration. `resolve_place_request(..., store=ledger)` records each endpoint with verb `place`; `explain` and `replay` answer for it like any other. Engine pin `place_request.v2`.
- **The relation is used, not only read.** A landmark row may carry `front_bearing`, the side it faces; `behind` then favours the far side and counts the front against (`relation geometry agrees` / `disagrees`, ±0.15). Without it the relation proves proximity only, as before. Measured on the `places_v1` twin: the right door first in a landmark-only question 42% -> 75%.
- **`backend="auto"` and shipped recipes.** `reconcile(..., backend="auto")` -- the default -- hands the pair scoring to Splink when it is installed, a shipped `Recipe` says so, the records carry its columns, and the batch is at or above `AUTO_SPLINK_FLOOR` (1,000); otherwise arche's engine, exactly as before. The choice is on `result["backend"]`, not in the pins, so frozen decision ids do not move. `arche.resolve.recipes` ships `PERSON` (Febrl: 4,761 true / 0 false @0.99), `PLACE` (England schools: 278 / 3 @0.9, `auto=True`) and `PRODUCT` (Abt-Buy, title withheld: 732 / 49 @0.5, `auto=False`); each names the columns it reads, the settings it trains, the threshold and the benchmark it was held to, and `benchmark_gate.py` holds them there. Why the floor: below it the engine is the safer scorer (39 false merges at 1,215 records vs Splink's 47), above it Splink is (917 vs 103 at 6,144).
- **`arche.monitor`: a protocol for a trusted monitor.** `Question`, `Answer`, `Verdict`, `Monitor` -- a non-generative validator that scores a proposed decision and cannot be talked into anything, because there is no free-text field to talk into. `EngineMonitor` is the first implementation and the persuasion test is the contract.
- **`POST /documents`** on `arche serve`: files in (multipart), one resolved record per document out, masked unless `reveal=true`; parse, detect under the document's own jurisdiction, extract, resolve each against the others. `POST /places`, `POST /extract`, `--warm` / `ARCHE_WARM=1` and `/livez` reporting `warm`.
- **`arche mcp`, in the package.** The MCP server was a second package, `arche-mcp`, with its own release, changelog and a closed pin on `arche-core` that had to be moved by hand every minor. It was one module and an optional import. It is `arche.mcp` now, behind the `mcp` extra (`pip install "arche-core[mcp]"`), run as `arche mcp`; the `arche-mcp` command remains for configs written against the old name. Its tests run with the core's, so a core change is checked against the server before merge, which was the whole reason it shared a workspace. New: `arche mcp --transport streamable-http --host --port --path` serves the same tools over the network, with no authentication of its own -- put a proxy in front, as `deploy/` does.
- **One image, published.** `ghcr.io/unpatterned-labs/arche-core`: every parser, both models and the MCP server, warmed at build (the build fails if a model does not load), non-root, `arche` as the entrypoint so `docker run … mcp` is the server on stdio and the default is `serve`. `:edge` and `:sha-…` on main, `:<version>` and `:latest` on release tags; CI proves the entrypoint, the MCP handshake and that nothing local leaked into a layer. A dev image (`.devcontainer/`) carries every extra, the tests and the benchmarks.
- **`deploy/`**: a compose file with the service, the MCP server over streamable HTTP and a Caddy proxy that authenticates and sets `X-Arche-Caller`; the smallest arrangement that is honest about auth. Not a platform.
- **`data/synthetic`: worlds with a cause column.** `ng_supplier_v0`/`v1`, `africa_supplier_v1`, `artists_v0` (a Wikidata truth against a MusicBrainz variant list: what a name list is worth, priced by Splink at +10.7 bits) and `places_v0`/`v1` (a master sheet, requests that name it, every endpoint labelled with how the sentence rendered it). `places_v1` measured the typo rule -- off at `verified_at=0.7`, 34 wrong doors per 1,000 endpoints for eight points of automatic verification -- and found, on first contact, seven defects in the request module that are fixed in this release.
- **Performance.** The engine re-normalised its type vocabulary on every pair. Six small caches: 444 records 341 s -> 5 s, 6,144 records nine hours -> 70 s, identical decisions. The document path is 0.02 s warm without models and 0.86 s with.

- **`arche.detect_pii(text, jurisdiction=)`** and **`arche.deidentify(text, jurisdiction=)`**: the personal data in a text with the statute section each span falls under, and the copy the statute permits. Both are `Pipeline` with the choices made, in two names a reader already knows. The jurisdiction is inferred from the text when not given and the call **refuses** (`JurisdictionRequiredError`) when the evidence is thin, because a redaction under the wrong law looks finished and is not; a country no pack covers gets the baseline floor and says so. `method="mask" | "token" | "drop"` overrides the rendering for every span while the citations stay the statute's.
- **A redaction is a decision.** `Deidentified.decision_id` (`red:sha256:…`) is a content hash over the spans, their actions and citations, and the pins -- detectors, model, statute and version, method. `deidentify(..., store=ledger)` records it beside the matches; `ledger.explain(id)` gives the spans by category with their citations and never a value; `ledger.replay(id)` runs the detectors again over the stored text and reports whether the same spans would be found today.
- **Linkable after masking.** `Deidentified.record()` gathers the tokens of a `method="token"` copy by field -- `national_id`, `phone`, `email`, `name`, `address` -- so two masked notes about one person still `compare` to `same_entity` on equal tokens, without either side holding the value. Masked (`[NIN]`) and dropped spans carry no identity and are left out, which is what makes `token` the method for a copy that has to stay comparable.
- **A model in the detection path.** `Pipeline(backend=...)` -- and through it `detect_pii`, `deidentify`, `resolve_documents` and the studio -- accepts `basic` (default: the rule packages alone, no model, no download, unchanged output), `gliner2-pii` (GLiNER2-PII, `arche-core[detect2]`, raises if absent) and `auto` (the model when installed, a one-line notice when not). The model **proposes**: its 42 labels map onto `PII-*` categories so the statute assigns the action and the citation as for any rule detection; a proposal overlapping a validated detection loses to it; a whole name proposed by the model absorbs the lexicon's per-token names; labels arche has no category for are dropped and named (`arche.detect.model.UNMAPPED`). `Result.metadata["model"]` says what ran.
- **`arche redact FILE | --text T`**: the masked text to stdout or `--out`, the value-free span report to `--json`, `--method`, `--salt`, `--store`. Reads `.txt`, `.md`, `.pdf`, `.docx`.
- `arche.extract(text, backend="gliner2-pii")` for the PII model as an entity extractor.
- **`arche studio`** is in the wheel. The local reading tool moved from `tools/arche-studio/` to `arche._studio` -- the standard library's `http.server` and one HTML file, so the base install carries it at no cost -- and `pip install arche-core` is now the whole install. `--port`, `--packs DIR`, `--no-browser`; review packs and the reviewer's state are read from `./data` inside a checkout and `~/.arche/studio` elsewhere (`ARCHE_STUDIO_HOME` overrides). `python tools/arche-studio/serve.py` still runs from a checkout.
- **Explain by id, in the studio.** `arche studio --ledger FILE` (or `ARCHE_LEDGER`) gives the studio a ledger to read, and the new *Explain* pane takes a decision id -- `dec:`, `xwd:` or `red:` -- and shows on one screen what `arche decision`, `arche explain` and `arche replay` say: the verdict and its sentence, the fields sorted into supporting / refuting / missing with their bars, the shared values and the two records (masked until *show values* is ticked), and whether the engine installed now reproduces the id byte for byte or, if not, what moved. A redaction shows its spans by category with the section each fell under and never a value. `?explain=ID` in the URL opens straight onto a decision, so a CLI or service response can carry a link. `GET /api/explain?id=` and `/api/ledger` are the endpoints behind it.
- **Attested answers** (`arche.attest`). With a signing key -- `arche attest keygen FILE`, then `ARCHE_SIGNING_KEY` or `arche serve --signing-key` -- every answer over HTTP and over MCP carries an `attestation`: an Ed25519 JWS by the installation over the tool, a sha256 of the inputs as received, a sha256 of the answer, the caller (the `X-Arche-Caller` header behind an auth proxy, else the client address; `null` on stdio) and every decision id in the answer. `verify_attestation(envelope, inputs=, response=, public_key=)` and `arche attest verify` re-check it, keeping *valid* (unchanged since signing) apart from *trusted* (the verifier supplied the key) the way `arche.sign.verify` does; an edited answer, edited inputs, or a plain field rewritten around the JWS each fail by name. Nothing in the envelope is a value. `capabilities` names the signer. Spec on the *Attested answers* reference page.
- **`arche serve`**: the same verbs over HTTP, behind FastAPI (`arche-core[service]`). `POST /detect` returns offsets, categories and citations and never a value; `POST /deidentify` the masked copy with its `decision_id`; `POST /compare` the receipt; `GET /decision|explain|replay/{id}` read the ledger named by `--ledger` or `ARCHE_LEDGER`. Binds `127.0.0.1`, has no authentication, and the guide says so.
- **`arche.schema(...)` and `arche.extract(text, schema=)`: your fields, once.** A declaration -- a YAML path, a dict, or a `Declaration` -- is now also the extraction schema: `Declaration.labels()` turns the declared fields and descriptions into what GLiNER 2.5 is asked for, so a model proposes straight into the caller's field names (`vessel_id` with its description returns the IMO number, not the quota code beside it); `Declaration.model()` is the typed pydantic record it fills. The declared `kind` says which source outranks which: a phone, email, address or an identifier family arche has a validator for is taken from the validated detection first; a family it has no validator for is the model's to propose, and the evidence on the field says so. Two declared fields of one kind are never both filled with the same generic entity -- both stay unresolved instead. `Extraction.record`, `.reference(record_id)` (the canonical form under the declaration's roles) and `.pins()` (backend, model, declaration pin, `reproducible`) carry it into `compare`; `schema=` is accepted by `compare`, `reconcile`, `dedupe` and `find` as the caller's word for `decl=`. `arche.doc.extract` takes a `Declaration` beside a pydantic class and is the one implementation.

- **Abt-Buy joins the benchmark gate.** `data/scripts/benchmark_gate.py` now runs the `product_electronics` pack on Abt-Buy names (recorded in `data/er_bench/benchmark_abt_buy_result.json`: 741 true merges, 22 false, precision 0.9712) beside DBLP-ACM and Febrl 4, and checks two invariants the product pack's documentation relies on — the `spec` refutation is neutral on that corpus and the stop list is inert on it. Either breaking fails the build in its own right. The three unit tests that used to assert this (`TestBenchmarkContract`) are gone from the suite, which is 190 seconds faster for it; the small-catalogue stop-list test stays.

- **A detection benchmark.** `data/scripts/benchmark_pii.py` runs `Pipeline` over a set with exact spans and reports recall per category, false positives with the negative each landed on, and nested detections, per backend. The first set, `data/pii_bench/african_context_v0.jsonl` (CC-BY-4.0, constructed by `build_african_context_v0.py`: 240 texts, 908 spans, 540 negatives, every identifier validator-checked at build time, names split into lexicon and held-out pools), gives the first numbers the detectors have ever had: `basic` 0.818 recall at 4 ms a text, `gliner2-pii` 0.986 at ~0.8 s, false positives entirely on order numbers and bare ten-digit references — 35 read as phones, 25 as Kenyan ids, 8 as driving licences — which is the cue-gate audit with a count against each pattern. The data card names what the set is not (text from the wild) and why ai4privacy's 300k was not used (academic-only, no derivatives). Results on the benchmarks page under *Detection*.

### Fixed

- **The cue-gate audit**, each row with the count the detection benchmark put against it (240 texts, 540 negatives). A bare run of eight digits was a phone number somewhere in Africa (35 order numbers): the phone parser's every-prefix fallback now runs only for a number written with its trunk zero. Seven or eight bare digits were a Kenyan national id or NHIF number (25): both patterns are cue-anchored like Huduma — `ID No.`, `national ID`, `NHIF` — at 0.85 instead of 0.40–0.45 bare. `INV-3702838222` was a driving licence from a state called INV (8): a three-letter document prefix is not a state code. The model's ten-digit passports (18) and eight-digit phones (17) were shapes that cannot be what they were labelled: a passport carries a letter, a phone a trunk zero, a plus, or nine digits. `basic` goes from 28 false positives per 100 texts to 3, the model from 55 to 24, and recall does not move on either.
- The PII model is now asked for `city`, `state_or_region`, `postal_code` and `country` beside `address`. Asked for `address` alone it found none of 548 city/state/country/postcode spans on a European sample; asked for the four it recovered 0.81 of them at 0.81 precision, and name precision did not move. Found by the detection benchmark, on a set that could not be used for anything but finding it.
- *Given*, *Best*, *Holder*, *Law* were names. The lexicon holds them as surnames; in English prose they are *given name:*, *best regards*, *account holder* — 30 of 91 name false positives on 300 texts. They join the stop list with *say*, *family*, *person*, *immediate*.
- *Next of kin* was a location. The gazetteer alias *Kin* (Kinshasa) matched case-insensitively, 32 times in 240 benchmark texts. A lowercase gazetteer match shorter than five characters is now treated as a word; *Kano* and *lagos* are still found.

### Changed

- **`GuardDenied` is `GuardDeniedError`.** The old name is an alias of the same class and stays through 1.x, so `except GuardDenied` still catches it; new code should use the new one.
- **`backend="regex"` is now `backend="basic"`** everywhere -- `extract`, `compare`, `resolve_documents(extraction_backend=)`, `Pipeline`, the CLI. The old name said how the extractor worked; the new one says what it is: the lexicon, the validators and the patterns, no model. `regex` is accepted as an alias for one minor version.
- `extract(backend="auto")` is now GLiNER 2.5 plus `basic`, and the warning when the model is absent names `arche-core[detect2]`.
- `_extract_gliner2` and `get_gliner2` were each defined three times (a bad merge); once now, and both read one GLiNER 2 response reader, `arche.detect._gliner2.propose`.

### Removed

- **The `arche-mcp` package** (`packages/arche-mcp`, never published). Its code is `arche.mcp`, its tests are the core's, its changelog is this one. `pip install arche-mcp` was never a thing that worked; `pip install "arche-core[mcp]"` is.
- **GLiNER v1** (`urchade/gliner_multi_pii-v1`, the `gliner` package, `onnxruntime`): `backend="gliner"`, `arche._models.get_gliner`, `config.gliner_model`, `gliner_fallback_model`, `gliner_threshold`. GLiNER 2.5 and GLiNER2-PII are better on every axis that matters here and 7 packages lighter to install. `backend="gliner"` raises naming `gliner2`; the `[detect]` extra is kept as an alias of `[detect2]` so an existing install line resolves.

## [0.8.0] — 2026-09-05

**A local store for decisions, and a reset of what sits on top of it.**

The `vnext` line set out to give a decision somewhere to live. It grew a 24-method runtime engine, thirteen tables, ten `arche case` subcommands and a SOLID Pod export before any of that was reachable from `compare()` or `reconcile()`. This release keeps the store and removes the ceremony.

It is also the first release without an alpha suffix. Not because the API is frozen — it is pre-1.0 and minor versions may still move it — but because the surface is now small enough to be stated on one page and every claim on that page is executed by the test suite. The `4 - Beta` classifier says the same thing. The short form of the reasoning is that a supplier-assurance user needs *match, remember, replay, add evidence*, and everything removed here was infrastructure for a product that had not asked for it.

### Added

- **`arche.attach("duckdb:///...")` opens a `Ledger`**, and every verb — `compare`, `reconcile`, `dedupe`, `find`, `resolve_documents` — takes `store=ledger`. The receipt is unchanged; it is additionally recorded with the inputs it was made from. The optional `arche-core[ledger]` extra installs DuckDB (`[runtime]` still works and means the same thing).
- `ledger.decision(id)` returns the receipt as recorded; `ledger.explain(id)` splits it into supporting, refuting and missing fields with the agreed values; `ledger.replay(id)` makes the decision again under the installed engine and reports `reproduced`, or names every factor and pin that moved; `ledger.history(record_id)` lists what touched a record.
- Linked decisions build entities: `ledger.entities()` shows which records the verdicts hold together, the attributes they all agree on and the ones they disagree about. Three texts that pairwise say `same_entity` (two of them `hold`) become one person sharing a national id with a conflicting email. Entities merge when a later decision links them; nothing is deleted.
- `ledger.cases()` lists pairs still at `review` with what would settle them; `ledger.observe(record_id, {...})` adds evidence about a record, re-decides its open pairs and records which decision each new receipt supersedes. That is the plan → act → observe → update loop, with the caller choosing the action.
- **Names are read offline.** The 13,342-name lexicon of African given and family names (CC-BY-4.0, Wikidata/ParaNames-derived) now ships in the wheel as `arche/_data/african_names_v1.jsonl.gz` (55 KB). `pip install arche-core` used to detect 118 names; *Adesola Okonkwo* was not among them. `detect_names` matches lexicon names token by token when capitalised; the new `person_spans()` merges adjacent name tokens (an initial allowed between them) into one span and requires at least two; the `regex` extractor emits `PERSON` from it. A text-derived person record therefore carries a name, which corroborates a shared id: the three-text example moves from `same_entity / hold` to `same_entity / merge`. The lexicon holds Anglo names common in Africa (*Jane*, *Smith*, *Grace*), so the `names` pack is no longer "African-only"; the calibration test's negative example is now *Björn Svensson*. The lexicon loader also stopped depending on the working directory, which was the actual cause of a `names` test that passed from the repository root and failed from `packages/arche-core`.
- `EntityView.held_together_by` says whether an entity is `direct` (every pair of members itself decided the same) or `transitive` (linked only through a third record), the word `dedupe()` already used for its clusters; `weak_links` names the records whose removal would split a transitive entity and `bridges` the decisions that would. Measured on DBLP-ACM and Febrl 4 with complete truth: every cross-cluster merge on DBLP-ACM and 184 of 195 on Febrl are transitive, so `direct` is a usable guarantee. `data/scripts/benchmark_entity_formation.py`; numbers on the benchmarks page.
- **Association analysis.** `ledger.path(record_a, record_b)` returns the chain of decisions that makes two records one entity — the explanation for a transitive link, the pair a user looks at and asks *why*; `ledger.graph()` is the association graph as a `networkx.Graph`; `arche path A B` from the shell. The guide *Association analysis* walks a four-record name-and-address change end to end. `decision_id` is the handle to all of it: `decision`, `explain`, `replay`, `path`, `history`, `events` each give back a step of the reasoning by id.
- **Transitive matching.** `ledger.resolve(record, entity_type=...)` resolves a new record — a dict, or text for the person pack — against the entities the ledger already holds: compared with every stored record of its type, grouped by entity, decided at the entity level. `found` links it; `review` opens the nearest pairs as cases; `ambiguous` (members of two entities matched) and `conflict` (contradicts an identifier the entity agrees on — `kind: id` fields only, never an email or address) record the decisions but withhold the link and say so in an event; `not_found` stores it alone. `entity_evidence` compares the record with the entity as a whole, built only from attributes its members do not dispute. `arche resolve --text|--record` from the shell; the `resolve` tool in `arche-mcp`.
- **Benchmark gate.** `data/scripts/benchmark_gate.py` runs DBLP-ACM (year refutes) and Febrl 4 (name + address) and compares them with the committed result files; `.github/workflows/arche-core-benchmarks.yml` runs it on every change to the resolver. A precision drop over 0.5 points or a true-merge drop over 0.5% fails; an improvement is reported so the baseline is raised on purpose with `--update`.
- **Febrl 4 drift, bisected.** The name-and-address run records 484 false merges where 282 were recorded on 2026-08-17; true merges are identical. One commit, `e9cc9a8` (0.5.0a1, conjunction blocking), nearly doubled candidate pairs on Febrl without adding a true pair, and the scorer merged 202 of the newcomers — identical common names with 0.7-ish addresses. Recorded on the benchmarks page and in `bench_febrl_result.json`; not reverted, because the same change recovered 27,055 true pairs on `historical_50k`. The scorer, not the blocker, owes the fix.
- `ledger.read(source)` returns rows from a table in the ledger's DuckDB file, a `.csv` / `.parquet` / `.json` path, or a `SELECT`, ready for a verb — attaching is the door to the data as well as to the decisions.
- `would_resolve(..., threshold=)` recognises a pair held at `review` because its score fell short — one shared rare word and nothing else — instead of misreading it as a hard-constraint conflict and listing no fields. `ledger.cases()` passes the run's threshold, so an open organisation case now says `registration_id, entity_class, address, lat + lon` rather than nothing.
- `Ledger.record_batch` writes in bulk: one existence query and one multi-row insert per table, memberships resolved by an in-memory union-find. 3,000 edges record in 2.4 s where the per-edge path took 21–28 s (0.8 ms an edge, from 9).
- `Ledger.observe` re-decides a batch edge through the pack's pair engine (the new receipt's pins say so), and reuses the untouched side's stored record instead of minting a second one under a different content address — which had made the re-decided pair a new entity rather than joining the one it came from.
- `resolve_documents(..., candidates=...)` and `arche resolve-documents` compare document-derived records with explicitly identified caller-owned candidates under a 1,000-pair default cap. `DocumentReport.review()` is the masked hand-off; `unlinked()` names the documents no verdict tied to anything; `--store FILE.duckdb` records everything in a ledger and adds a value-free entity summary to the JSON.
- `resolve_documents(..., extraction_backend="regex")` and `entity_backend="regex"` give a deterministic, model-free extraction path; `arche resolve-documents` defaults to it so a first run does not begin with a model download.
- `compare(text1, text2, entity="person", jurisdiction="NG", backend="regex")` compares two pieces of text directly; `examples/quick_text_resolution.py` is the runnable form. `detect_pii(text, backend="regex")` no longer initialises Presidio for a deterministic request.
- **The ledger from the shell.** `arche compare --text A B [--store FILE | --record]` asks the pairwise question of two pieces of text and can record the receipt; `arche decision`, `explain`, `replay`, `entities`, `cases` read a ledger and `arche observe RECORD_ID --evidence '{...}'` adds evidence and re-decides. `--store` also lands on the file form of `arche compare`. `ARCHE_LEDGER` names the default file; values are masked unless `--reveal`; `--json` everywhere.
- `arche version`, `arche list`, `arche datasets` and `arche review template` make the command surface, installed version, benchmark truth coverage and a value-free adjudication sheet discoverable without reading record values.
- `data/scripts/benchmark_opensanctions_pairs.py` evaluates a locally downloaded OpenSanctions Pairs sample without adding a runtime dependency.

### Fixed

- `extract` dropped an ISBN-10 when its ten digits also fit the South African tax-reference format. Both readings were emitted over the same span by the regex pass -- the ISBN with its check digit verified at 0.95, the tax reference format-only at 0.50 -- and the merge, which trusts `source="african"` unconditionally, kept the weaker one. A span already claimed by a validated non-phone entity now keeps it. Found by `examples/identity_knowledge_graph.py`, which showed one ISBN where the text has two.
- The South African tax-reference detector is **cue-anchored**, the way the Kenyan Huduma detector already was: it fires only when `tax`, `SARS` or `income tax` appears within forty characters before the ten digits, at confidence 0.80 rather than 0.50. A bare ten-digit run starting 0/1/2/3/9 -- an order number, an account number, a UK mobile without its leading zero -- is no longer read as a `NATIONAL_ID`. The Nigerian TIN detector had the identical shape and took over the same false positives the moment the ZA one was gated, so it is cue-anchored the same way (`TIN`, `tax`, `FIRS`). `detect_south_african_ids`, `detect_nigerian_ids` and `detect_african_ids` all carry the change; the profile validators in `arche.jurisdictions` are unchanged.

### Removed

The v0.1 surface. Nothing on the 0.8.0 path -- the four verbs, `resolve_documents`, the ledger, the CLI, `arche-mcp`, the studio -- imported any of it; the only callers left were its own tests. Each name below still had a lazy entry in `arche.__init__`, which is how a library keeps eight ways to ask three questions. The names, with what replaced them where something did:

- `arche.workflow.pipeline`: `ArchePipeline`, `resolve(text)`, `detect(text)`, `link`, `IdentityGraph`, `ResolutionResult`. `Pipeline(jurisdiction=...).process(text)` is the detection primitive; `arche.extract.extract(text)` is the entity extractor `detect()` wrapped. The callable-module trick that made `arche.detect(text)` work is gone with it; `arche.detect` is the detector package.
- `arche.resolve.classical`: `resolve_entities`, `resolve_identity_records`, `ResolvedEntity`, and `canonical.Entity.from_resolved`. `dedupe()` answers the one-list question over records; `Reference.from_mentions` turns extracted mentions into one.
- `arche.protect` (`detect_pii`, `redact`, `PIIDetection`), the v0.1 Presidio wrapper. `Pipeline` runs the detectors and applies the statute; the `[presidio]` extra still installs the recogniser plugin under `arche.detect.presidio`.
- `arche.ensemble` (`extract_identity_evidence`, `detect_sensitive_spans`, `format_tagged_text`), `arche.types` (`IdentityEvidence`, `IdentityRecord`, `MatchDecision`, `SensitiveSpan`, `JurisdictionProfile`) and `arche.models`, the v0.1 dataclass/pydantic pair. `JurisdictionProfileModel`, the one thing the country packs read, moved to `arche.jurisdictions._profile`.
- `arche.audit` (the in-memory `AuditLog`), `arche.graph` (the networkx identity graph and the SQLite `graph.audit.AuditLog`), `arche.locate`. The association graph a user actually asks for is `ledger.graph()`, built from decisions rather than mentions.
- `arche.attest` and `arche.credentials` (JWS and SD-JWT attestations of a receipt). `arche.sign` stays: `sign_edges` signs a result and `arche.sign.verify` checks it, which is what the README and the studio use.
- `arche.governance` (`assess_compliance`), `arche.adapters` (the Nominatim verifier), `arche.resolve._relate`, `arche.workflow._review` (`ReviewQueue`), `arche.workflow._format` (the eleven `to_csv`/`to_html`/`format_table` formatters over `ResolutionResult`) and `report()`, the verb that dispatched over them; `arche.report` keeps `crosswalk_report`, `review_pack` and `pack_content_digest`.
- `arche.workflow.dsar` and its letter templates (`DSARWorkflow`, `DSARRequestor`, `DSAROrganization`, `DSARDraft`, `DSARResult`), the citizen-side Data Subject Access Request drafter. `arche.workflow` now exports `Pipeline`, `Result` and `Detection` only.
- `arche.ingest.from_url`, the SSRF-guarded web fetch, and with it **`httpx` as a dependency** -- it had no other caller. `extract_text` (files to text) is unchanged and still reachable as `arche.extract_text`.
- `tools/review_log/`, the Streamlit adjudication app the studio replaced.
- `examples/03_dsar_workflow.py`, `examples/04_sd_jwt_credential.py`, `examples/05_audit_log.py`, and 20 test files that tested only the above. `examples/identity_knowledge_graph.py` stays, rewritten on `extract` and networkx directly. The suite runs in under four minutes where it ran in six and a half.

### Removed before release

None of the following shipped in a tagged version; they existed only on the `vnext` branch and are listed so their absence is not mistaken for an oversight.

- The `arche.export.solid` JSON-LD assertion, `SolidPodClient`, `SolidPublicationApproval`, `arche.runtime.pod_simulation` and `arche case export-solid`. SOLID Pods return only when two independently administered parties need a privacy-preserving exchange and a threat model has been written.
- The approval bureaucracy: `PinnedResolutionMethodExecutor`, `PolicyDecisionExecutor`, `ResolutionMethodApproval`, `ResolutionDecisionPolicy`, `ProposalAcceptancePolicy`, reviewed-artifact adapters, `BenchmarkResultBundle` qualification gates, `AgentPlanAdvice`, `CaseProgress`, `reassess_case`, `HttpEvidenceConnector`, `DeterministicResolutionPlanner`, claim and relation proposals. The caller, human or agent, holds authority over what to run and what to release; the store records what happened.
- `arche case open/plan/ingest/evidence/review-action/propose-tea/registry-lookup/progress/review`, `report.case_review_pane`, `DocumentReport.persist()`, and the `arche.runtime` / `arche.store` packages (24-method engine, thirteen tables) that `arche.ledger` replaces with one class and five tables.
- Notebooks 23 and 24 and `examples/two_pod_review.py`, which demonstrated the removed surface.

## [0.7.0a1] — 2026-08-31

**Four verbs, one noun, and a receipt that says which vocabulary it was issued under.**

The minor moved because the public surface changed shape. Seven names are new — `compare`, `reconcile`, `dedupe`, `find`, `describe`, `report`, `Receipt` — three older spellings now warn, and eleven formatters collapsed into one. A patch bump would have described that as a fix.

Alongside it, a **`receipt_schema`** pin enters the hashed provenance block. It is worth being precise about what that does and does not change.

Receipt ids were *already* version-specific: the pins carry `engine: arche-core@<version>`, so every release has always changed every `decision_id`. That is deliberate — a decision is only reproducible against the code that made it — and it is not new here.

What `receipt_schema` adds is a statement the engine pin cannot make. Reading `arche-core@0.6.0a1` tells you which code ran; it does not tell you whether `factors` was keyed `name` or `name_similarity`. The schema number is a direct claim about the **key vocabulary**, independent of version, so two releases sharing schema 1 have compatible receipt shapes and a future rename bumps to 2 rather than silently changing what the same key means.

`tests/test_receipt_schema.py` freezes an id computed over a **fixed** pins block for exactly that reason: freezing a live one would fail on every version bump, and a guard that cries wolf each release is one somebody eventually re-freezes without reading.

### Changed — the surface asks four questions instead of offering eight ways to ask three

`arche.resolve` had eight verbs answering three questions — `pairwise`, `match`, `crosswalk`, `link`, `resolve_entities`, `resolve_places`, `resolve_identity_records`, `group_by_identity` — and nothing in their names said which to reach for. That is a problem for a person and a blocker for an agent, which cannot ask.

The rule now, stated so it can be applied to a name invented in six months:

> **Verbs are the question you ask. Nouns are the thing you get back. A verb is never named after one of its possible outcomes.**

The second clause does the work. It rules out `match`, which can return `no_match`, and `link`, which can return `review`. It is why `pairwise` (the shape of the algorithm) and `crosswalk` (the artifact handed back) are now the older spellings.

| verb | question |
|---|---|
| `compare(a, b)` | are these two the same thing? |
| `reconcile(list_a, list_b)` | which of these are the same as those? |
| `dedupe(records)` | which of these are the same thing? |
| `find(query, within)` | which of these is this one? |

`describe()` returns the catalogue — verbs, packs, comparator notes, the three outcomes — as JSON, because the caller that needs it most is an agent. `report(obj, format=...)` replaces eleven formatters that were never eleven jobs, only a matrix Python has no overloading to express.

**`crosswalk` and the engine `reconcile` are one function now**, not two names for one question. Handed the same comparators they produced byte-identical output, `decision_id` included; `comparators` stays positional so the fifteen existing engine-style call sites keep working untouched.

**276 call sites across 68 files were migrated** before the aliases began warning, in that order deliberately: a `DeprecationWarning` that fires hundreds of times in a passing test run is one people learn to filter, and then the next real deprecation goes unnoticed.

The word `crosswalk` survives where it was always right. The wire format is still `arche.crosswalk_edge.v1` and stays that way, because those strings are hashed into every edge ever signed. **A crosswalk is the artifact; reconcile is the question.**

### Changed — `CoReferenceDecision` is `Receipt`

Named after the linguistics term for the relation it encodes rather than after the thing a caller is handed. `CoReferenceDecision` remains as a plain alias — not a subclass, so `isinstance` checks written against either spelling keep agreeing — and warns once, naming the replacement.

### Added — `compare` answers the pairwise question for every entity, and takes the records you already have

`pairwise(a, b, entity="organisation")` used to raise `NotImplementedError: person only` and tell the caller to build two single-item lists and call the batch verb. The two verbs also disagreed about input: one took `Reference`s and strings and rejected dicts, the other required dicts.

The cause was structural rather than incidental — `coreference.py` carries a hardcoded person schema (`name`, `phone`, `national_id`, `email`, `address`, `dob`, `geo`) while the pack engine is configuration-driven. Rather than teach the person engine about packs, `compare` routes: `person` to Fellegi-Sunter with its jurisdiction priors, every other pack to the engine `reconcile` already uses, and returns one type either way.

**The two scores are not comparable** — one sums log-odds, the other takes a weighted mean over a pack — so `pins` records which engine decided, and `describe()` says so in prose.

Two decisions visible in the result. Blocking is **off** for an explicitly named pair: measured, `block="union"` gave `candidate_pairs=0` on a dissimilar pair (never compared) against `1` with blocking off (compared, scored low), and only the second answers the question asked. And a pair below the surfacing floor returns `different` with `score=0.0` rather than having thresholds bent to force an edge out — a receipt whose id addresses a different claim than the receipt makes is worse than no receipt.

### Added — `dedupe`, and the cluster field that catches the failure

`reconcile(records, records)` is not deduplication. Joined to itself a list yields *n* self-pairs — every record matching itself at 1.000 — plus a mirrored edge for every real pair; on three records that is five edges where one is true.

Clusters are the transitive closure over `match` edges only; `review` never merges, or the third outcome would be decorative. Every cluster declares **`held_together_by`**:

- `direct` — every member pair was compared and matched, a clique, nothing taken on trust;
- `transitive` — A matched B and B matched C, but A and C were never judged the same.

Every deduplication tool computes that closure. Doing it silently is how two different businesses become one record and nobody notices for a year. On a 555,681-row supplier ledger the field is what showed a threshold of 0.75 chaining unrelated operators in one city, and 0.90 reducing transitive clusters to 182 of 26,350 — 0.7% — while the review queue *shrank*.

### Added — `find`, and refusing to guess between two equal candidates

The lookup question: one record against a list. The shortcut people reach for is `reconcile([query], master)["matches"][0]` — take the top row — and it is a false merge waiting to happen. `reconcile` scores each pair independently, so 0.85 and 0.84 are two records the evidence **cannot separate**, not a winner and a runner-up.

`find` returns `found` / `ambiguous` / `not_found`. `ambiguous` is not a match: it reports the tied candidates and the fields that would break the tie — fields on which the candidates *disagree* and which the query does not state. `not_found` is kept distinct because the two call for opposite actions: create a new entity, versus go and look.

### Added — `fingerprint` and `FingerprintIndex`

A fingerprint is a cheap precomputed key with one property: two records that could be the same share at least one. Sharing one is an invitation to compare and nothing more.

Measured on a real 555,681-record supplier ledger: indexed in 7.8 seconds, cutting 154 billion candidate pairs to 59.5 million — a 2,593× reduction.

`stats()` reports what the index **cannot** reach, because recall is capped by the keys rather than by the comparators, and a recall cost you cannot see is one nobody believes later. On that ledger, 38,991 records were reachable under no key: their name tokens were all over the cost bound, `t:tours` alone being carried by 84,297 rows — 15% of the file. Two thirds of the stranded records were load-test accounts, which the index quarantines for the same reason the matcher refuses to merge on them.

### Added — `arche.doc.assess_residence`, proof of address as it is actually performed

Four questions over a bundle of documents, and a verdict of `verified` / `insufficient` / `contradicted`.

Only the first is what document extraction usually answers, and the other three each have a specific failure:

**Which address on the document is the subject's?** Every document has at least two parties. On a real energy statement the *supplier's* registered-office postcode appeared four times and the customer's three — so both obvious heuristics, most-frequent and first-on-page, return the supplier's head office. Addresses are cue-anchored: `Supply address:` and `Bill to` are the document stating whose address follows, with name adjacency as the fallback and `unanchored` reported honestly when nothing tied a postcode to anybody.

**Is the subject named, when the document names two?** A joint utility account reads `A & B`, and an exact-name comparison fails on precisely the document a bank most wants to see.

**How old is it?** Recency is the point of the exercise. Dates are cue-anchored too, and `date_anchored` says whether a cue named the date or whether it was inferred.

**How many independent sources is that?** Three invoices from one vendor are one source. Bank policies are written as *"two documents from different issuers"* for exactly this reason, and counting documents is how a bundle looks stronger than it is.

A conflicting document contradicts the claim **only if it is newer** than the supporting evidence. An older document at a different address is a previous address — treating that as a contradiction fails every honest applicant who has moved house, which at the moment somebody opens an account is a large fraction of them.

### Changed — `arche-core[pdf]` installs a permissively-licensed reader

`pdf` was `pymupdf`, which is **AGPL-3.0**. It is now `pypdf`, which is
**BSD-3-Clause**; the AGPL reader keeps a name that says what it is,
`arche-core[pdf-mupdf]`.

Both read a text layer well enough for what this library does with one, so the
tie is broken on the licence a user acquires. Copyleft is a thing to choose on
purpose, not to inherit from an extra called `pdf` — and
`arche.doc.read_metadata` already ordered its readers this way, trying
`pypdfium2` before `pymupdf`. This makes text extraction agree with metadata
extraction.

`_extract_pdf` prefers `pypdf` and falls back to `pymupdf`, so an existing
`arche-core[pdf]` environment keeps working unchanged. It simply stops being
the install that pulls copyleft. With neither present, the error names both
extras and their licences rather than only the one that used to be there.

### Added — `pyproject.toml` is now parsed by the suite

Two tests read `pyproject.toml` the way a build backend does: one parses it
with `tomllib`, which rejects duplicate keys outright, and the other asserts
every extra is declared exactly once, because "your TOML is broken" is a worse
error message than "`detect2` is declared more than once".

Nothing in the suite read the file with a strict parser before this, so a
malformed `[project.optional-dependencies]` could sit in a working tree
through a green run and only fail at `uv build`. The guard is cheap and the
failure it prevents is a wheel that cannot be produced.

### Fixed — plain text no longer needs a 92-package document converter

`parse()` sent every input to docling, so reading a `.txt` file cost the
`arche-core[doc]` install — torch, transformers, scipy and the rest — to do
the work of `read_text()`. A folder of plain text was unreadable on a base
install, and `resolve_documents` raised rather than returning records.

`.txt`, `.text`, `.md` and `.markdown` are now read directly. The list is
deliberately short: these are formats whose bytes *are* the text, so a
converter can only add a dependency and a chance to disagree. Anything with
structure to recover — PDF, DOCX, HTML — is still docling's job and still
raises `DoclingNotInstalledError` without the extra.

Two details are load-bearing. The provenance records `parser: "text"`, not
`parser: "docling"`, because a decision that does not name its parser cannot
explain why it differs from the same decision made last year. And the path is
unconditional rather than a fallback for when docling is missing: a parse that
changed with the installed extras would make `parser` a description of the
machine rather than of the extraction. A `.txt` that is not UTF-8 falls
through to docling instead of guessing an encoding, because a silent mojibake
rendering under a signature is worse than an error.

This surfaced through the published example below, which ran here and failed
on a runner. The suite now covers the difference directly.

### Fixed — a published example imported the PDF reader it no longer had

`reference/how-arche-works.md` authored two demo PDFs with `fitz` so that its
`resolve_documents` example had something to read. Moving `arche-core[pdf]`
from pymupdf to pypdf left that import unsatisfiable, and CI failed on it.

It failed *only* in CI, which is the honest part: this machine still had
pymupdf installed from the old extra, so the page ran locally throughout. A
green local run said nothing about a clean install.

Creating the fixture was scaffolding and never the subject — a page about
resolving documents should not depend on a PDF *writer*. The example now writes
plain text, which needs no dependency at all and produces the identical result
(`[('same_entity', 1.0)]` either way), and says plainly that a folder of PDFs
behaves the same and needs a reader.

No other page imports a reader directly. Verified afterwards by running the
whole documentation gate with `fitz` and `pymupdf` blocked at import, which is
what CI sees.

### Changed — the documentation teaches the new verbs

42 tracked files carried 127 uses of the old spellings, and shipping public
docs that teach names emitting `DeprecationWarning` would have been its own
kind of wrong.

The migration was not a rename, because `crosswalk` names two things and only
one of them moved:

| | | |
|---|---|---|
| the **verb** | `crosswalk(list_a, list_b)` | -> `reconcile(...)` |
| the **artifact** | a crosswalk, crosswalk edges, crosswalk output | unchanged |
| the **wire format** | `arche.crosswalk_edge.v1`, `crosswalk.v1` | unchanged, and must never move |

So calls, dotted symbol paths and backticked function references were rewritten
in two passes; artifact phrases, `crosswalk_report` and the wire strings
were protected. A blind rename would have moved the wire format and
invalidated every signed edge.

One filename moved and one did not, on the same rule. `api/crosswalk.md`
documents the **verb**, so it is now `api/reconcile.md`; the page had no
public URL to break -- `api/` is excluded from the published site -- and its
three inbound links were updated. `how-to/read-crosswalk-output.md`
describes the **artifact**, so its name is still right even though its
examples now call `reconcile()`.

Six sentences needed repair rather than substitution, because the merge made
them **false** rather than merely dated — "what `pairwise`, `crosswalk` and
`reconcile` return" listed three things that are now two, and one section
described a facade sitting over an engine that no longer exists separately.

Checked afterwards rather than assumed: **209 of 212 python blocks parse**
(the three that do not were already broken before the migration — a JSON
illustration inside a `python` fence, an unclosed fence, and an indented
fragment), and **all 101 documented arche symbols resolve**.

### Added — `reference/optional-dependencies.md`, with the numbers measured

Every extra, what it installs, what it costs and under what licence. The counts
are resolved from scratch with `uv pip compile` rather than estimated, and the
page carries the script so they can be re-checked when a dependency moves — a
number in a document is a claim about the world, and this one goes stale on
somebody else's release schedule.

The base wheel is **20 packages**. Two figures in the table were surprising
enough to be worth stating outright:

- **`[doc]` adds 92 packages**, more than quintupling the install, because
  `docling` pulls `torch` and `transformers`. Reading a scanned table properly
  is a machine-learning problem; the point is knowing when you need one.
- **`[detect2]` is lighter than `[detect]`** — 24 added against 31 — because
  GLiNER 2.5 does not pull `onnxruntime`. The newer model is the smaller
  install.

Four extras pull `torch`: `detect`, `detect2`, `doc`, `doc-ocr`. Everything
else — record resolution, blocking, addresses, proof of address, Splink —
stays reachable without it.

### Fixed — a missing document parser reported itself as an empty folder

`resolve_documents` treats a bad file as non-fatal, which is right: one
unreadable scan in a folder of twenty should not cost the other nineteen.

Without `docling` installed, every document failed identically and the report
came back with **zero records and N copies of one install error** — the
message itself perfectly clear, and buried per-document under a summary that
read `records: 0`. From outside, "the parser is not installed" was
indistinguishable from "these documents contain nothing", which is the failure
mode this library exists to refuse.

`DoclingNotInstalledError` now propagates instead of being collected. No later
document will fare better, so saying it once and loudly beats saying it *n*
times quietly. Every other per-document failure is unchanged and still
non-fatal, and a test holds both halves.

### Changed — `assess_residence` takes a folder

It required a mapping of label to already-extracted text. Callers arrive with a
folder of PDFs, and making them wire a reader first is how a check that works
ends up not being run.

It now accepts a directory, a list of paths, or the mapping as before, reading
through `arche.extract_text` so the PDF backend, its licence ordering and its
error message are decided in one place. A file that cannot be read becomes an
empty entry rather than an exception — a bundle is a pile of things somebody
emailed you, and one corrupt attachment should cost that document's evidence
rather than the whole assessment. It still appears in the per-document table,
because dropping it silently would make the bundle look smaller than it is.

### Added — GLiNER 2.5 as an extraction backend

`extract(text, backend="gliner2")`, behind `arche-core[detect2]`. Its response shape differs from v1 in a way that is easy to get wrong: v1 returns a flat list of spans each carrying its own label, 2.5 returns spans grouped **by** label.

The extra is `gliner2[local]`, and the marker is load-bearing. Bare `gliner2` installs an API client that posts text to a hosted service; declaring it without `[local]` would ship a code path that looks exactly like on-device extraction while sending customer text off the machine. A test asserts it. GLiNER stays an extra permanently — `torch` never enters the core wheel.

### Fixed — `arche.extract` was callable or not depending on unrelated imports

```python
from arche import extract
extract(text)                      # fine

from arche.extract import Entity   # anywhere in the process
extract(text)                      # TypeError: 'module' object is not callable
```

`arche/extract.py` is a module and `arche.extract` is a verb, and importing any name out of the submodule rebinds the package attribute from the lazily-resolved function to the module object. Two files in this repo's own test suite did that, which is how it was found: tests that passed alone failed in the suite.

Fixed with the pattern `arche.detect` already uses and documents — the module itself is callable, so it stops mattering which of the two the name resolved to first.

### Fixed — `_LAZY` did two jobs under a comment describing one

Its comment called it "the v0.1 surface … removal targeted for v0.4", but most of what sat in it was current API placed there for deferred import speed. Thirteen names were in `_LAZY` **and** `__all__` simultaneously — recommended by autocomplete, described in the source as scheduled for deletion, and emitting no warning either way.

Split: `_LAZY` defers an import and claims nothing about a name's future; `_DEPRECATED` names a replacement and warns once. A name in `_DEPRECATED` must not be in `__all__`, and a test enforces it.

`_DEPRECATED` is deliberately small. `arche.match` is **not** listed: it resolves to `arche.resolve._matcher.match`, a different engine from `compare`, and telling people to swap before that is measured would be a guess. A test also checks every named replacement actually imports — advice that raises `ImportError` makes the next warning less trusted.

### Added — the public surface is frozen by a test

`__all__` is pinned as an exact set, so **adding** a name fails as loudly as removing one. It is what IDE autocomplete offers and what `from arche import *` binds, and a name arriving by accident is how a library ends up with eight ways to ask three questions. Changing the set is expected; doing it without noticing is not.

### Added — external candidate providers

- `resolve.reconcile(..., candidate_pairs=..., candidate_pins=...)` accepts
  candidates from an external retrieval system while arche retains comparison,
  decision and review policy. Retrieval route, score and pinned index
  provenance are included in each resulting decision. (Carried from Unreleased;
  the verb was `crosswalk` when it landed.)

## [0.6.0a1] — 2026-08-23

**The guard learned to say what it cannot see, jurisdiction learned to explain itself, and `arche-mcp` got the public API it needed to exist.**

The minor moved for two reasons. Five names that did not exist are now public API — `arche.coverage`, `arche.policy.statute_for`, `arche.resolve.compare_names`, `arche.review.read_records`, `Pipeline.effective_detectors` — and the egress guard gained a fifth refusal, which changes behaviour rather than adding to it. A patch bump would have described that as a fix.

It is also the release `arche-mcp` pins against. Every one of those five names is imported by the MCP server, so publishing `arche-mcp` against 0.5.0a1 would have shipped a package that fails on import.

The thread running through most of it: **a system that cannot find something and a system that found nothing look identical from outside, and the difference is the whole value of the answer.** That was true of the guard, of jurisdiction inference, of detector calibration, and of the anchor extractor that could not read a lowercase landmark. Each one is fixed by saying so rather than by detecting more.

### Changed — `PlaceEntity` is `PlaceReference`, because it never held an entity

`concepts/drafts/place-identity.md` states the model plainly: *"A place reference is not the place … `Karfi Health Post` and `Karfi Primary Health Centre` are two references whose disagreement is history, not noise."*

`arche/resolve/places.py` contradicted it in the first type a reader meets. Look at the fields:

```python
class PlaceEntity:      # a span, the text at it, a confidence
    span: tuple[int, int]
    text: str
    kind: PlaceKind
    confidence: float
```

No identity, no coordinates, no source, nothing that could distinguish this facility from another with the same name. That is a *reference*, wearing the name of the thing it refers to. A name that teaches the opposite of the model is expensive, because nobody reads the draft first.

`reference` rather than `mention` for two reasons: it is the term of art in the entity-resolution literature the drafts cite (Talburt's *entity reference*), and `PlaceMention` is already taken by `arche.addr.roles.PlaceMention`, which is a different thing — a span that additionally carries a spatial role and the cue that decided it.

**`PlaceEntity` still resolves**, through a module-level `__getattr__`, with a `DeprecationWarning` naming the replacement and the reason. It was the documented import and arche-core is on PyPI, so removing it outright would break somebody's code to fix somebody else's confusion. Removal no earlier than 0.8.0. A plain alias would have been silent; the point is that a caller learns there is a better name rather than keeping the old one forever.

**`PlaceRecord` keeps its name and loses a wrong docstring.** It said *"A resolved place"*, which promises the facility itself. Its fields say otherwise — `source` and `raw_redacted` are there precisely because this is what *one registry* asserted, and two registries disagree about the same facility routinely. That disagreement is the input to resolution, not a defect in it.

**There is still deliberately no `Place` type**, and a test now says so. The moment one exists it promises a registry, and `Karfi Health Post` becoming `Karfi Primary Health Centre` turns into a merge conflict instead of what it is: an upgrade, with a date.

The module also gains an `__all__`. It had none, so its public surface was whatever happened to sit at module scope — which is part of how a documented name and its own docstring drifted apart with nothing noticing. It had no tests at all; it has 14 now, and 10 of them fail against the old naming.

### Added — `arche.policy.statute_for`, and the EU row that was missing

`arche.jurisdictions.infer` could name a country with confidence 1.0 that no statute pack covered. What happened next was a refusal reading *"no statute configured on the pipeline"*, which describes arche's internal state rather than the caller's situation and reads as a bug. An agent following the detect-jurisdiction flow hit that wall on any US or EU document.

Two different problems wore that one message.

**EU was a missing row.** `GDPR.yaml` ships, every EU-27 and EEA member state maps to it, and `"EU"` itself mapped to nothing — because `"EU"` is an ISO 3166-1 *exceptional reservation* rather than an alpha-2 country code, so it never arrived with the member states. The inferrer emits it from a VAT number or a euro amount. Now `EU -> GDPR`.

**US is a fact about the world.** The United States has no omnibus federal privacy statute; there is nothing to pack. It still refuses, and now says so:

```python
statute_for("US").reason
# 'the United States has no omnibus federal privacy statute, so there is no
#  single pack to apply. This is a fact about US law rather than a gap in arche'
statute_for("US").alternatives      # ('HIPAA-SAFE-HARBOR', 'BASELINE')
```

`STATUTE_FOR_JURISDICTION` moved from a `Pipeline` class attribute to `arche.policy`, because it is policy data rather than pipeline mechanics and because callers outside the pipeline need it. `Pipeline._STATUTE_FOR_JURISDICTION` now references it, so there is one copy. A test asserts they are the same object.

The guard's first tooth carries the reason and points at the escape hatch. A test pins that every country the inferrer can emit gets an answer, so adding a signal for a new country fails there first and forces a decision about what governs it.

### Added — detector calibration, the layer below coverage

Coverage answers *"is there a detector for this category?"*. It left the level below untouched: a detector can be installed, run, report its category as covered, and find nothing because it was built for somewhere else.

That is what the original UK example actually hit. Three detectors ran on `"Jane Smith lives in Manchester, SW1A 1AA, tel 07700 900123."` and all three are African-calibrated. Measured, not assumed, and two were surprises:

| pack | finds | misses |
| --- | --- | --- |
| `names` | `Adaeze Okonkwo` | `Jane Smith` |
| `locations` | `Kano State` | `Manchester`, `Munich` |
| `core` | `+2348031234567` | `+447700900123`, `+4915112345678` |

`core` sounds like a general phone parser and is not. `locations` sounds like a gazetteer and is African.

So for `GB`: 6 categories have no detector, **3 have one built elsewhere**, and 4 are genuinely covered. Only the first number was previously visible.

```python
coverage(Pipeline(jurisdiction="GB"))["degraded_categories"]
# ['PII-1-NAME', 'PII-3-PHONE', 'PII-4-LOCATION']
```

Degraded categories stay in `covered` and are named separately rather than moved to `uncovered`. A lexicon built in Lagos still matches a name that happens to be in it, so calling it absent would claim more than is known. Reported, never denied — turning a degraded signal into a refusal is a judgement this layer has no basis for making.

Also fixed: the no-statute branch of the coverage report omitted the calibration keys entirely, so `report["calibration_mismatch"]` was a `KeyError` for some jurisdictions and not others. Every branch now returns the same shape.

### Added — `arche.resolve.compare_names` and `arche.review.read_records`

Both promoted out of private modules because `arche-mcp` imported them, and publishing freezes whatever you import — a version pin does not help, since a *patch* release can rename a private name.

`compare_names` was already public-shaped and only its address was private; re-exporting it is the whole change.

`_load_records` could not be re-exported: it raises `SystemExit` on bad input, which is right for a command a person typed and wrong for a library, where it cannot be caught by anything reasonable and terminates a server. The general reader already inside `arche.review` was promoted instead. It reads CSV, JSONL, JSON and parquet, and raises a catchable `PackError`.

### Added — `Pipeline.effective_detectors()`

The packages that will actually run, rather than the ones requested. African ID packs are stripped at run time for a non-African jurisdiction, so the two lists differ, and `_run_detectors` and `arche.coverage` now share one implementation of that rule instead of two that can disagree.

### Fixed — the egress guard could not tell "nothing here" from "nothing I can see"

`EgressGuard` had four fail-closed teeth and all four passed on this:

```python
EgressGuard(Pipeline(jurisdiction="GB"), key=...).guarded(
    "Jane Smith lives in Manchester, SW1A 1AA, tel 07700 900123.")
```

Text returned verbatim, `fields == []`, UK-GDPR cited, and the personal data forwarded to the model. The teeth check the **boundary** — is there a policy, is the provider allowed, is the transfer permitted, did anything raise. None asked the prior question: *could this pipeline have found what the statute governs?*

Outside Africa it often cannot, deliberately. `_default_detectors` runs cross-cutting detectors only for a non-African jurisdiction, because an African ID regex would confidently mislabel a foreign identifier as `PII-2-NIN` in a signed audit log. That decision is right and was already documented where it happens. What was missing is that its *result* was indistinguishable from a clean document.

**`arche.coverage` compares the two sets, both of which are exactly knowable:** the categories a statute maps, and the categories the detector packages that will actually run can emit. Every `GuardedProjection` now carries the difference.

```python
projection.complete            # False
projection.coverage["verdict"] # "partial"
projection.coverage["uncovered"]
# ['PII-2-DRIVERS_LICENCE', 'PII-2-NIN', 'PII-2-RC', 'PII-2-TIN',
#  'PII-5-BANK_ACCOUNT', 'PII-5-CARD']
```

UK-GDPR governs a National Insurance number and nothing installed can find one. That is now on the record instead of implied.

**A fifth tooth denies when coverage is zero**, and only then. A pipeline that cannot find a single category its statute governs returns the input unchanged with a citation attached; emitting that is not a protection decision, it is the absence of one. `partial` is **not** denied, because partial is the normal answer — including for Nigeria, where NDPA-2023 governs health, religion, biometric and device categories arche ships no detector for. A report that said "full" for Nigeria and "partial" for Britain would be flattering rather than true.

**Category lists are derived, not declared.** The per-country sets come from the detector packages' own pattern tables (`NG_PATTERNS` and siblings) through the same `PII-2-{id_type}` construction the pipeline uses, so adding an identifier cannot desync them. The seven cross-cutting packages are declared and a test probes each one, failing if it emits a category the map does not claim.

**`Pipeline.effective_detectors()`** is new and is the reason the report cannot overstate. `detector_packages` is what was *requested*; African ID packs are stripped at run time outside Africa, so the two differ. The first implementation read the requested list and reported Nigerian ID coverage for a British pipeline that had already discarded that pack — claiming protection that was not there, which is the exact failure this work exists to expose. `_run_detectors` and `coverage` now share one implementation of that rule.

**What this does not claim.** Coverage is capability, not recall. `PII-1-NAME` reads as covered for `GB` because a name detector ran; that detector is calibrated on West African names and still misses "Jane Smith". Category coverage is a floor on honesty, not a completeness guarantee, and a test pins the distinction so it cannot quietly be read as more.

### Fixed — "behind the mosque" was not an address

`arche-direction-and-5-year-vision.md` §2 explains the moat by listing what a generic parser does not know, and one of the four items is that *"behind the mosque" is an address*. That exact string returned `None`.

The vocabulary was not at fault. `_classify_anchor` already knew `mosque` is religious; it was never reached, because the landmark had to begin with a capital letter. `behind Central Mosque` parsed and `behind the central mosque` did not, and informal addresses are written the second way.

The fix could not be to drop the capital requirement. `_ANCHOR_PREPOSITIONS` contains `after` and `before`, which are ordinary English, so admitting any lowercase words after them turns "after the meeting" into an address. A lowercase landmark is accepted only when it **ends** in a word naming a kind of place, drawn from the vocabulary `_classify_anchor` already keys on rather than a second list that could drift from it.

A trailing lookahead requires that noun to end the phrase; without it "after the bank holiday" matches on `bank`. The cost is that a trailing modifier is not absorbed, so "behind the big market square" does not match unless `square` joins the vocabulary. That is the right way round: a missed landmark is recoverable, a sentence misread as an address is not.

Measured: 10 of 10 real landmarks parse, 10 of 10 ordinary-English phrases still rejected.

## [0.5.0a1] — 2026-08-21

**A Splink backend, a date comparator in the `person` pack, honest pins, and a review lane that reads any format, masks what it shares, and gets shorter as you work it.**

Prepared as `0.4.0a5` and released as `0.5.0a1`. `0.4.0a5` was never published, so nothing points at it. The minor version moved because `crosswalk` gained a replaceable scorer, which changes what the library is rather than only what it scores: arche now has a matcher it does not own, and says so.

### Added — `crosswalk(backend="splink")`, an adapter and not a better matcher

Splink beats arche's own matcher, so `crosswalk` can now hand the scoring to it and keep everything arche puts around a score: evidence, refusal, pins, decision ids, and the review pack. The result shape is unchanged, so `review_pack`, `crosswalk_report` and arche studio work against a Splink run without knowing.

```python
crosswalk(register, survey, backend="splink",
          splink_settings=my_settings,   # a SettingsCreator you wrote
          threshold=0.99)
```

**Both arguments are required, and that is the whole design.** An earlier version inferred a Splink configuration from an arche comparator pack. It was measured on three datasets and was wrong in a different way on each: no `datetime_format`, so the date comparison trained nothing; blocking rules added without costing them, so `occupation` alone put 639M pairs in one block and the run was killed by the operating system; coordinates coerced to strings, so DuckDB refused `radians(VARCHAR)`.

Fixing all three left the deeper problem. A derived configuration **orders pairs about as well as a hand-written one and cannot calibrate them**. Calibration comes from `probability_two_random_records_match`, a prior about how many true matches the corpus holds, and nothing in a list of records states it. On Febrl 4 one derived run measures recall 0.8952 at `p >= 0.5` and 0.5448 at `p >= 0.99`, either side of arche's own engine at 0.8382, with the same edges in the same order. Without labels you cannot know which threshold you are on.

So arche does not invent a configuration. `splink_settings="derive"` still reaches the old path, warns, and says why.

`threshold=` is required for the same reason: a Splink probability has no portable scale. At `p >= 0.99` the hand-written Nigerian recipe merges nothing at all, while Febrl 4 merges 4,765 true pairs. Splink's own `predict()` has no default either.

**What the adapter is worth, stated as a fidelity result rather than a win:**

| Febrl 4, no `soc_sec_id` | true | false | precision | recall |
| --- | ---: | ---: | ---: | ---: |
| arche's own engine | 4,191 | 42 | 0.9901 | 0.8382 |
| adapter, `p >= 0.99` | 4,765 | 0 | 1.0000 | 0.9530 |
| the same recipe run directly | 4,767 / 4,764 | 0 | 1.0000 | 0.9534 / 0.9528 |

On the Nigerian school register the adapter and the hand recipe both reach 190 true of 200 at 0 false of 400, against arche's 146 and 2. The adapter costs nothing and gains nothing against the recipe it wraps. That is the claim: it is the same scorer, with a decision layer attached.

**Pins.** A trained scorer is a function of the data it saw and the settings it was given, so both are named: `model_sha256`, `corpus_sha256`, `blocking_sha256`, `lambda` (the prior that sets the probability scale), `settings` (`caller` or `derived`), `training` (`caller` or `default`), and the Splink and DuckDB versions. No `tf` pin, because Splink applies term frequency inside its own comparisons and naming one would claim an input the decision never used.

**The gate is off by default here.** It consumes per-comparator evidence and Splink emits one probability, so turning it on recomputes arche's name evidence to overrule a model that already priced name evidence. That is two correlated rules and it has not been measured. `gate=True` is available.

**Failures raise.** `SplinkBackendError`, never a quiet fall back to another algorithm.

### Added — `share_artifact`, because a reviewed pack was revealed and stayed revealed

A review pack is written with `reveal=True` in practice, because a masked one cannot be adjudicated: nobody can say whether two people are the same when both names are redacted. Every path downstream of a review therefore copied real names — the studio's save button wrote a `_reviewed.csv` verbatim, and that file is the one people attach to things.

`arche.review.share_artifact` derives the other document. It is a projection of a pack, not an edit to one:

```python
from arche.review import share_artifact

share_artifact("data/review_packs/register_x_survey",
               "data/review_packs/register_x_survey_shared",
               adjudication=adjudication)
```

Also `arche review share <pack> <out> [--adjudication PATH]`.

Record values go through the same masking allowlist `review_pack` uses, so *masked* has one implementation rather than two that can drift. What survives is the decision machinery — `decision_id`, `decision`, `score`, `distinctive_max`, `evidence` and the join ids — because a score is not somebody's data and a reader cannot see what the matcher did without it.

Three decisions in it are worth stating.

**Reviewer reasons are dropped by default.** *Same person, spoke to Amara's mother* names the person the rest of the row just masked. A detector over free text would catch most and miss the rest quietly, and quiet is the failure mode that matters; `include_reasons=True` keeps them when you know what is in them.

**The artifact is computed, not redacted in place.** It carries its own `content_sha256` over its own rows and `source_pack_content_sha256` pointing back. Masking the original would leave its manifest describing a file that no longer exists. Sign this one, not the source — the digest worth attesting is the one over what you actually sent.

**Hot ids are refused, not laundered.** A masked pack still carries its join keys, so ids matching the national-identifier shape raise rather than being written; `id_columns=` names a surrogate instead. Same rule `review_pack` applies in masked mode.

**The studio now writes both files on every save** and names them separately in the confirmation — *your copy* and *safe to share*. A redaction step you have to remember is a redaction step that does not happen.

### Added — a pack can be parquet, JSONL or JSON, and the studio stopped parsing files

`read_pack` was CSV-only, which pushed every other format onto the caller. The
studio wrote its own `csv.DictReader` and could not open a parquet pack at all;
anybody whose pipeline ends in parquet — most of them — had to convert before
they could review.

```python
read_pack("data/decisions.parquet")     # or .jsonl, .json, .csv
```

**The formats agree on the content digest**, which is what makes this safe
rather than merely possible: the same pack written three ways hashes the same,
so an adjudication made against the parquet copy verifies against the CSV copy.
That needs the typed formats narrowed to the untyped one on read — a parquet
`1.0` and a CSV `"1.0"` have to hash identically, and evidence written as a
nested object has to hash the same as evidence written as a JSON string. The
types are lost deliberately: a pack is a document to be adjudicated, not a frame
to compute on.

Parquet needs `arche-core[parquet]`; the rest is standard library. A format with
no reader is refused rather than sniffed, because a pack is re-read months later
and a file whose format was guessed cannot be re-read reproducibly.

The studio now asks the library for all of it, including which columns belong to
which side. Two implementations of "what is a pack" is one too many, and the
second one was also miscounting rows for any quoted field holding a newline.

### Added — `effective_decision`, and a review queue that gets shorter

A pack carried `decision` from the matcher and `review_outcome` from the human
in two columns that never met. Nothing combined them, so a row somebody had
settled still read `review` everywhere it was displayed, the studio's
needs-a-human filter kept showing it, and the queue was exactly as long after an
hour's work as before it. Marks were persisting correctly the whole time — the
store is append-only and the HTTP path was sound — but nothing on screen ever
changed, which a reviewer reasonably reads as "it didn't save".

```python
effective_decision({"decision": "review"}, "same_entity")   # -> "match"
effective_decision({"decision": "match"},  "unresolved")    # -> "review"
```

The vocabularies stay separate on purpose — `same_entity` is a claim about the
world, `match` is a claim about what the system will do — so the mapping is
written once instead of at each display site. *Cannot tell* maps to `review`
because it is a finding and not the absence of one.

`write_reviewed_csv` adds `effective_decision` beside `decision` rather than
overwriting it: what the matcher said is the thing being audited.

In the studio the queue now drops rows as they are settled, shows how many still
need a human, marks a human's call as a human's call rather than letting it read
like an engine decision, and takes `1` `2` `3` to decide and `j` `k` to move.

### Added — `describe_pack`, so a pack says which columns it reads

*Will it use my `occupation` column?* had no answer anywhere, and the answer
matters: a field the pack does not name is **ignored, not rejected** — no error,
no warning, no change to the score. Correct behaviour, and silent, which is how
somebody spends an afternoon wondering why a column changed nothing.

Derived from `ENTITY_PACKS` rather than written out, because prose goes stale:
`person` gained a date comparator in this release and any hand-written field
list was wrong the day it landed. The compare tab now lists what the chosen pack
reads and strikes through field names it will not.

### Added — a Documents tab

Two or more documents at once. Every entity found, everything identifying hidden,
and the action and statute section that decided it shown beside each one. Then
the matcher runs across the documents, because one document tells you a person is
mentioned and two tell you whether it is the *same* person.

Three decisions worth stating.

**`uncovered` is not permission.** Under NDPA-2023 a person's name draws no rule
at all. It is hidden here anyway and labelled as the tool's choice rather than a
statute's; showing it because no statute objected would turn a gap in coverage
into a permission. The first implementation showed the pipeline's `redacted_text`
beside an entity list that hid the name — so it printed the name anyway, which is
worse than not masking at all because it looks masked.

**Reveal is a display control, honestly built as one.** The Redact tab holds the
line that a detected value is never returned to the page, and that stays; there
the point is to show what a compliant pipeline emits. Here the documents came off
the user's own disk. The values are not in the response unless asked for, so a
page that has not asked cannot leak what it never received — rather than sending
everything and hiding it in CSS, which would make "redacted" a claim about
styling.

**The matcher always sees the real values.** Comparing `[PERSON]` against
`[PERSON]` scores the placeholder, and every masked mention of a type is
byte-identical to every other. So the engine reads the names, the page does not,
and the judgement is readable without them.

### Fixed — the studio's tests were writing to the reviewer's database

`test_studio_loads.py` patched the pack directory and nothing else, and `STATE`
is a module-level `Store` bound at import. Fourteen marks keyed to the test
fixture's own pack name reached a real `data/_studio/state.sqlite3` before
anyone noticed. Every piece of studio state is now redirected per test, by an
autouse fixture, because remembering to ask for it is the thing that failed.

Also fixed: saving a review of a pack outside the checkout raised a subpath
error, because `relative_to` raises rather than falling back.

### Fixed — four ways `arche studio` did not mean what it said

An outside review of the studio, which had never had one. It is not in the wheel and you get it by cloning this repository, so none of this reached a released artifact, but all four were live for anyone running it.

**`GET /api/pack?id=_studio_key.pem` returned the signing key.** The key and the SQLite state both lived in `data/review_packs/`, which is the directory that endpoint serves, and the loader accepted any extension. It parsed the PEM as CSV and handed back its lines as rows. Both now live in `data/_studio/`, outside anything served, and the loader takes `.csv` only.

**The containment check did not contain.** `str(path).startswith(str(PACKS.resolve()))` passes for a sibling directory named `review_packs_evil`. It is `is_relative_to` now, and a pack id additionally has to be one `_packs()` actually offered, so a client cannot name a file the server never listed.

**`verify_adjudication` never looked at the signature.** It recomputed the ledger digest and compared it against a field in the same unsigned document, so replacing both the ledger and that field gave `outcomes_match=True`. A function named verify that ignores the signature is worse than no function. It now checks three things in order, because a later one is meaningless if an earlier one fails: does the JWS verify and against whose key, is the manifest inside the signature the manifest in front of us, and does the ledger still hash to what that signature covers. `valid` and `trusted` mean what they mean everywhere else in arche.

**A mark was about whatever decision the client said it was.** `/api/mark` took `pack`, `pack_digest` and `decision_id` from the request and believed all three, so a mark could be recorded against a decision the pack does not contain, under a digest that does not describe it, and `sign_pack` would then sign it. The pack is now loaded server-side, the decision has to be in it, and the digest is computed here rather than accepted.

**Why this was possible.** Nothing anywhere imported the studio, so its whole surface was untested and a `NameError` on the main path shipped without a single failing test: `_load_pack` referenced an undefined `ids` and every pack failed to load, which is what an empty review queue looks like. `test_studio_loads.py` now covers the contract between the library and the tool, and against the broken loader four of its tests fail.

**What is still true.** The studio has no authentication, no CSRF protection and no origin checking, and binding to `127.0.0.1` is not an isolation boundary once there is a container with a published port, a port-forward, or a page that can induce a browser to call it. Its README says so. It is a local tool for the machine holding the data, and it should not be exposed without an auth proxy in front of it.

### Added — `arche.review`, so a pack can be worked without cloning the repository

`review_pack` shipped in the wheel and nothing that could read a pack did. A caller who exported their own data got a CSV, a manifest, and no supported way to work them: the only consumer was a local web tool you get by cloning this repository, which is a strange thing to require of somebody who installed a library.

The choice made here is that arche supplies the **artifact protocol** and not the reviewing.

```sh
arche review validate  data/review_packs/register_x_survey
arche review apply     data/review_packs/register_x_survey outcomes.csv --out adjudication.json
arche review verify    adjudication.json data/review_packs/register_x_survey
```

`read_pack` and `validate_pack` answer one question: is this the pack the matcher wrote? Content digest, row count against the manifest, every `decision_id` present and unique. `validate_pack` never raises and returns a machine-readable report, so it works as a pipeline step; the CLI exits non-zero when the pack is wrong.

`apply_outcomes` binds a file of outcomes to a pack and returns an immutable adjudication. The outcomes file is CSV, JSONL or JSON carrying `decision_id`, `outcome` and `reviewer`, with `reason` and `reviewed_at` optional and extra columns ignored, because a reviewer's own spreadsheet will have some. **A pack exported with `reveal=True` and filled in directly is already an outcomes file**: its four review columns are this schema, and `review_outcome` is accepted as an alias for `outcome`.

Two rules are enforced rather than suggested. Every outcome must name a reviewer, the same rule the studio applies at its save button, because an unattributed adjudication cannot be audited. And a pack that does not match its manifest is refused by default, because an adjudication built on it would attest to a document nobody can identify.

`verify_adjudication` re-checks two things that fail separately: whether the ledger still hashes to what the artifact claims, which catches an edited or swapped ledger, and whether the pack in front of you is the one it was made against, which catches an adjudication read beside the wrong file. `write_reviewed_csv` fills a pack's review columns from an adjudication into a new file, never the original.

**Why this rather than shipping the studio.** A `http.server` inside a pip-installable package is a security surface nobody asked for: localhost is not an isolation boundary once there is a container with a published port, a port-forward, or a browser that can be induced to call it. And a library that acquires a reviewer database acquires concurrency, identity, retention and migration obligations that belong to a workflow product. The artifact protocol makes a spreadsheet, a notebook, an internal queue or the studio equally first-class, and leaves the choice where it belongs.

**What this still does not establish is who reviewed.** `reviewer` is a string somebody typed. The digests prove the artifact has not changed since it was made. They do not prove the names in it are real people.

### Fixed — two integrity claims that were weaker than their wording

Both found by an outside review of the review path, and both are the same shape as the pin faults above: the code did something narrower than the sentence describing it.

**A review pack's digest covered its decision ids and nothing else.** `decision_ids_sha256` notices a row added or a row dropped, and misses every edit inside a row. Every name in a pack could be rewritten, a decision flipped, the evidence rewritten, and the digest still matched, while the guide beside it said an edited pack is visible.

The manifest now also carries `content_sha256` over every column the matcher wrote, computed by `arche.report.pack_content_digest` and recomputable from the CSV alone, which is the point: a reviewer who was not there can read the pack and check it. The four review columns are excluded deliberately, because a reviewer filling them in is the pack being used rather than altered, and a digest that moved when somebody did their job would be checked once and then ignored. Rows are sorted first, so re-sorting a pack in a spreadsheet is not an alarm.

`decision_ids_sha256` stays, named for what it is. Membership and content are different questions and both are worth answering.

**A signed pack proved how many of each outcome, not which.** `sign_pack_manifest` signed the pack digest, the row count, and a tally: `{"same_entity": 180, "different": 180}`. Two adjudications that disagree on every single decision produce identical counts, so they produced an identical signed payload and an identical signature. It attested that somebody marked 180 rows one way without saying which 180.

`sign_adjudication` replaces it. The thing hashed is a ledger, one row per decision id carrying the outcome, the reviewer and the reason, sorted by decision id, and its `outcomes_sha256` goes inside the signed body. That is what binds a decision to its outcome. The ledger is returned in full alongside, so `verify_adjudication` can recompute the digest and catch a swapped ledger under a valid signature.

It signs the content digest rather than the id digest, so a pack whose names were edited after signing no longer verifies.

**What this still does not establish is who reviewed.** `reviewer` is a string somebody typed and `marked_at` comes from the local clock. The signature proves the ledger has not changed since it was signed, by the holder of one key. It does not prove the names in it are real people or that the times are true, and the studio README says so where it talks about putting the tool behind an auth proxy.

### Fixed — `blocking_sha256` identified nothing

It hashed `str()` of the Splink rule objects, which yields `<...BlockingRule object at 0x7f...>`. The pin therefore changed on every run and matched nothing, including itself. It now comes from the saved model's SQL, with a regression test that runs the same input twice.

### Fixed — two pins that claimed more reproducibility than they delivered

Both found by an outside review of the resolve lane, and both are the same fault: the code states a rule in its own comments and then does not follow it.

**`comparators_sha256` was truncated to 16 hex characters.** Sixty-four bits is fine against accident and not fine against anyone who wants two comparator sets to pin identically, and the field is named for a digest it was not holding. A pin exists so a third party can check which configuration produced a decision, and a pin that can be collided on purpose cannot do that. It is now the full digest.

**A self-calibrated table pinned as the word `self-calibrated`.** This is the one that matters, because self-calibration is the default for `person` and for any pack without a shipped table: the table is built *from the two lists being linked*, so the same pair scored in two different batches is scored against two different vocabularies.

That is not a bug. It is what self-calibration means, and the docstring says so. The bug was that the pin did not admit it. Measured on one pair, `Ngozi Adeyemi` against `Ngozi Adeyemi Bello`:

| batch | tftoken | score | decision |
| --- | ---: | ---: | --- |
| among twelve unrelated names | 0.627 | 0.7135 | `match` |
| among twelve other Adeyemis | 0.522 | 0.6608 | `review` |

Same records, same comparators, different answer, and before this fix **both runs pinned identically**. `decision_id` is derived from the pins, so it asserted that two decisions which disagreed were the same decision.

The pin is now `self-calibrated@sha256:...` over the table's canonical form. The batch dependence is unchanged and still real; it is now visible. Two decisions carrying different tf digests were scored against different vocabularies and were never expected to agree.

**A caller's own token-frequency table pinned as the word `provided`.** A frequency table decides which tokens are rare, and rarity is both a comparator input and a blocking key, so two different tables reach different verdicts on the same pair. `reconcile.py` already says exactly this, and follows it for shipped tables, which pin as `shipped:place@sha256:...`. A supplied table got one word, so two runs that could not agree pinned identically. It now pins as `provided@sha256:...` over the table's canonical form, or `provided@<version>` when it carries one. A table that cannot be serialised still pins as `provided`, which reads as what it is: not identified.

**Decision ids move for every `crosswalk` call**, because both values are inputs to the id. Nothing about how a pair is scored changed.

### Changed — the Splink backend no longer fails quietly

`resolve_entities(use_splink=True)` caught bare `Exception` and returned fuzzy results in the same shape, with nothing in the return value saying the algorithm had changed. For a library whose claim is auditable decisions that is the worst available behaviour: the caller cannot see it, and the output cannot be distinguished from a run that went as intended.

A missing Splink install still falls back, because not installing an optional extra is a configuration choice rather than a failure, and it now says so at `INFO` rather than silently. Every other error propagates. A caller who wants fuzzy matching asks for it with `use_splink=False`.

### Fixed — a record whose tokens are all common now gets a blocking key

The rare-token blocker skipped any token whose occurrences would cost more than `pair_cap` pairs. That is right on its own: nobody wants to block on `clinic`. But a record whose tokens were **all** over the bound then received no key at all, and was never compared with anything.

Measured on Splink's `historical_50k`, 50,578 records of real UK people: arche generated 246,903 candidate pairs and missed 155,692 true ones. **27,055 of the misses had character-for-character identical names** — `nicholas jackson` against `nicholas jackson`, same date of birth, never proposed, because `nicholas` and `jackson` are each too common to block on. The rare-token blocker was discarding the common-name case the rest of the engine exists to adjudicate.

Records whose tokens are all over the bound are now also keyed on **pairs** of those tokens. Two common tokens together are not common, which is why every mature blocking scheme keys on conjunctions. The same cost bound applies to the pair key, so nothing unbounded is admitted.

On `historical_50k` the recall ceiling, the best any threshold could reach, goes **0.4878 to 0.5699** for 12.8% more candidate pairs. Splink's ceiling on the same data is 0.6593, so this closes about half the gap and does not close it.

**It moves a published number.** Abt-Buy goes from TP 728 / FP 22 to **TP 741 / FP 22**: thirteen more true matches and not one more false one, so precision is 0.9707 to 0.9712 and recall 0.6636 to 0.6755. The figures in the `0.4.0a1` section below were true for that release and are left as they were.

Blocking is slower for it. On the 50k dedupe, 109s to 218s.

### Fixed — `orthography` now reaches `crosswalk`

An orthography pack describes how one language spells one name several ways, so `Muhammadu` and `Muhammad` count as one token rather than two rare ones. It was opt-in on `shared_name_distinctiveness` and `TokenFrequencyTable.weighted_token_sim` and defaulted to `None` on both, and nothing threaded it through `reconcile`. No pack ever reached a `crosswalk` call, so the gain measured in the place benchmark came from binding the comparator by hand and the shipped path did not have it.

Declare it on the comparator, alongside `strip_type` and `strip_qualifier`:

```python
{"field": "name", "kind": "tftoken", "weight": 2.0, "orthography": "hausa"}
```

It reaches both places that consult it: the token similarity, and the distinctive-signal gate. On `Muhammadu Bello Clinic` against `Muhammad Bello Clinic` that moves the token score from 0.380 to 0.645 and the decision from `review` to `match`.

**No shipped pack declares it**, and there is a test asserting that. Every published pack number was measured without it, and turning it on for a pack is a separate decision with its own measurement. Nothing moves unless you ask.

### Added — `arche.report.review_pack`, a crosswalk result as an adjudication pack

`crosswalk_report` produces an artifact to read. This produces one to work: the two files `tools/arche-studio` opens, from any `crosswalk` result.

```python
from arche.report import review_pack

review_pack(result, records_a, records_b,
            out_dir="data/review_packs/register_x_survey",
            sides=("register", "survey"), entity="person", reveal=True)
```

Writes `pack.csv` and `manifest.json`. Columns are `decision_id`, `decision`, `score`, `distinctive_max`, an optional `distance_km`, then each side under its own prefix, then `evidence` as JSON, then the four columns a reviewer fills. The prefixes are how the studio works out which fields belong to which record without being configured, so a prefix containing an underscore is refused rather than silently mis-splitting every column.

Only `match` and `review` rows are written by default. A queue of pairs the engine already rejected is not a queue; pass `decisions=` to include them.

**Masked by default, like the report it sits beside.** Values pass through the masking allowlist and record ids shaped like national identifiers are refused outright. A masked pack is also close to useless for the thing a pack is for, since nobody can judge two people whose names are both redacted, so `reveal=True` is the normal call and the manifest records which one you produced. The point is that revealing is a decision somebody made rather than a default nobody saw.

The manifest carries the engine `pins`, so a pack opened months later still says which comparator set produced its decisions, and `decision_ids_sha256`, which is what the studio's integrity digest is checked against.

### Changed — the `person` pack can now see a date of birth

`ENTITY_PACKS["person"]` declared name, a token-frequency view of the name, `national_id`, `phone`, `email` and `address`. It did not declare a date of birth, which is close to the most common identifier in person linkage. On any source without an id, phone, email or address, the pack was therefore a name-only matcher, and it was not looking at a birth date even when handed one.

Reproducing [Jared Parrish's R `RecordLinkage` tutorial](https://rstudio-pubs-static.s3.amazonaws.com/1203076_6c678b417f564183a8708e3b4720c6c0.html) made the cost visible. Against 294 true pairs and 8 true non-matches, the shipped pack scored **219 true and 14 false**, less precise than the deterministic exact match it was being compared with. Every one of those 14 was two different children sharing a name and holding different birthdays.

The pack now declares `{"field": "birth_date", "kind": "date", "weight": 2.0}`. On the same set that is **265 true and 1 false**, precision 0.9399 to 0.9962, recall 0.7449 to 0.9014.

Weighted like a name rather than like `national_id`, because a birthday is strongly identifying without being unique. Weight 3.0 scored better again (274 true, recall 0.9320) and was not taken: tuning a shipped default until it peaks on one synthetic benchmark is how a number stops surviving real data.

**No refutation.** A date is exactly the asymmetric signal `refutes_below` was built for, and declaring it here measured precision 1.0000 against 0.9962. It is still not declared. `test_discriminator_veto.py` guards established packs against acquiring refutation as a side effect of some other change, and this is some other change. Callers who want it pass `comparators=` with `"refutes_below": 0.5`.

### Changed — `compare_dates` reads dates instead of comparing digits

The old implementation stripped non-digits and tested equality, so `6/28/2016` scored **0.0** against `2016-06-28`: the same day, written the way two different systems write it. Any pack refuting on that would have refuted every true pair between two sources that disagreed about date order, which is most pairs of real sources. That had to be fixed before the pack could carry a date at all.

Reading is anchored on the four-digit year, the only component that identifies itself; the other two are month and day in whichever order makes a real date. So `2016-06-28`, `6/28/2016`, `28/6/2016` and `2016-28-06` all read as one day with nobody declaring a locale.

Where a date is genuinely ambiguous both readings are kept, and agreement on either is agreement. `6/7/2016` against `7/6/2016` scores 1.0, because the strings do not say which is meant and inventing a disagreement is worse than withholding one. A date with no four-digit year is unreadable on purpose: `03/04/05` has six meanings.

Precision is part of the reading. A bare `1994` is a date known to the year, not a broken date, and comparing it against `1994-03-02` at day precision would manufacture a disagreement out of a difference in what each source recorded. Comparison happens at the coarser of the two precisions, which is what keeps the DBLP-ACM publication-year discriminator behaving as it did.

One keying slip now scores 0.35 rather than 0.0: within one day, or exactly one of year/month/day different. Of the 12 true pairs whose dates disagree in the Parrish set, the shapes are the ones you would predict, `2017-01-01` against `2016-12-31` and `2018-11-19` against `2018-11-29`. A flat 0.0 dropped those pairs below the candidate threshold and out of the result, where a reviewer could not see them; 0.35 keeps them visible without letting them confirm.

**This grading has a cost, and it is visible in the one false merge left.** `JORGE TORRES 2016-02-23` matched a different `JORGE TORRES 2016-10-23`: one component out, so 0.35 rather than 0.0, so the pair stayed above the threshold instead of vanishing. Under the old digit comparison it would have scored 0.0 and been dropped. Grading near misses means some of them are near misses between two different people, and this is the trade being made rather than a bug. The pack's true match for that record is a register row reading `GORGE`.

**Unreadable is not disagreement.** `compare_dates` still returns 0.0 for an unparseable string, because two callers pre-check both sides and need a float. The `date` comparator *kind* returns `None` instead, so it drops out of the weighted mean and cannot fire `refutes_below`. A record is not punished for a format nobody promised.

**Decision ids.** The `person` pack gained a comparator, so its `comparators_sha256` moves from `b412742f3b961d45` to `8d1e03d23fa6b8a6` and every person decision id changes. Packs that do not declare a `date` comparator are unaffected. The `pairwise` path also sees the new grading, so a pair whose dates are one slip apart scores differently there too.

## [0.4.0a4] — 2026-08-19

**Benchmarks, documentation, and one change to how places are matched.**

`0.4.0a3` was prepared and never shipped. It was scoped and written up as a documentation release, and then a matching change landed in the same tree. Its changelog would have been false, so the version was skipped rather than rewritten. It was never published and never tagged, so nothing points at it.

### Changed — administrative disagreement is now weighed against distance

`compare_containment` treated a state-level disagreement as total refutation however far apart the two records were. That is right in the interior of a country and wrong at every border, where boundary files carry 100 m to 1 km of positional error and one school can be recorded on either side of a line.

Disagreement at the coarsest level now returns a neutral score discounted by distance: it falls linearly from a small positive value at zero separation to exactly zero at `BOUNDARY_UNCERTAINTY_KM`, defaulting to **1.0 km**. Beyond the band nothing changes. The default comes from the stated positional accuracy of national boundary layers (GADM, OSM relations, COD-AB), not from any pair this was tested on.

The ramp is linear with a hard floor rather than an exponential decay, because `_score_pair` raises its conflict flag on exactly `0.0`. An exponential never reaches zero, so there would be no distance at which prior behaviour resumed.

A new `postcode` comparator applies the same reasoning to postal codes, with a 0.1 km band sized for a UK unit postcode. It is **not in any shipped pack** and refutes only through the existing `refutes_below` mechanism.

**What this cannot do:** the discount can withhold refutation, never manufacture a merge. The distinctive-signal gate is untouched, and the discounted value sits below the score a genuinely shared `admin1` earns, so a discounted disagreement can never read as agreement.

**Decision ids.** The shipped `place` pack is unchanged, so `comparators_sha256` is stable and unaffected decisions keep their ids. Ids move only where a containment comparator applies, the coarsest level disagrees, both sides carry coordinates, and the separation is inside the band.

**Measured, including where it costs.** On 400 same-name cross-state Nigerian school pairs, the change costs one false merge (0 to 1) at the 720 m pair the benchmark's own labels cannot adjudicate, and leaves the Enugu reconciliation untouched at 436 matches either way. It is a correctness claim, not a metric win, and the numbers are in `data/nigeria_school_false_merges_result.json`.

**Separately worth knowing:** supplying `admin_path` at all costs 81 of 517 Enugu matches, a 15.7% drop, from LGA-level disagreements dragging the weighted mean. That is existing behaviour rather than a regression, and it is recorded here because anyone adding admin data expecting a free precision gain should see it first.

Every published accuracy number was audited against something that runs. Three of the five did not survive contact with their own evidence, one is now known to be unverifiable, and the corrections are below.

Compared member by member against the published `0.4.0a2` wheel, three source files differ: `_version.py`, and the two below. No matching logic changed, so the same inputs still produce the same `decision_id`.

### Changed — two user-visible strings that contained an em-dash

Both are cosmetic and both are listed because they are visible to users, which makes "no behaviour changed" the wrong description however small they are.

- `doc/_documents.py` printed an em-dash in the extracted-records table where a field was empty. It now prints a hyphen. The four pages that show that table were updated in the same change, because the alternative was documentation that no longer matched the output.
- `sign/jws.py` had an em-dash inside the "no trusted key available" hint. The sentence is reworded; the guidance is identical.

`0.4.0a2` went to the index carrying an uncorrected frequency claim. That is why this release exists: a PyPI long description cannot be edited in place, and the front page of the package was the last place the old number still stood.

### Changed — a results row that claimed more than it had earned

The name-frequency row in the README is now labelled **an ablation, not a benchmark**. It reports 40% false merges falling to 0% against the same engine with the frequency signal switched off. That self-ablation is the cleanest baseline in the table and the weakest evidence in it, for one reason: the 60 negatives were built around the exact failure the signal exists to fix, so passing is close to guaranteed by construction. It shows the signal is wired up, not that it generalises.

It is also the only row that cannot be re-run from this repository. The organisation lane ships `bench_organisation.py` and the result file it produced, so anyone can check the 0.9493 themselves. The ablation ships neither the set nor the script, and the document the research notes cite for it does not exist in this repo or in its history.

The table header changed from `Benchmark` to `What`, because it was listing an internal ablation alongside public benchmarks under a word only some of them had earned.

This correction missed `0.4.0a2`, which had already been published. A PyPI long description cannot be edited in place, so the uncorrected row stays on the index under that version until the next release supersedes it.

### Added — `datasets/names_dataops/bench_name_frequency.py`

The frequency claim is now re-runnable, and re-running it changed every number in it. The benchmark links two lists drawn from the North Carolina voter register: **1,114 observed negatives** (real people sharing a surname, differing in first name and birth year, so duplicate registrations cannot be mislabelled) and 1,500 constructed positives. Three arms — the `person` pack without its `tftoken` comparator, the shipped default, and the pack with the population table loaded explicitly. Deterministic under a fixed seed; the register is fetched at run time and never vendored, because it holds real names and addresses.

| arm | false merges | precision | recall | F1 |
|---|---|---|---|---|
| frequency-blind | 7,705 | 0.162 | 0.990 | 0.278 |
| shipped default | 41 | 0.946 | 0.480 | 0.637 |
| population table | 24 | 0.963 | 0.412 | 0.577 |

The old claim was wrong in both directions. The benefit is far larger than 40% → 0% suggested: a frequency-blind matcher run across two lists does not confuse the occasional pair, it links nearly everything to nearly everything. And "recall held at 1.00" was simply false — measured on same-person pairs differing only by a dropped middle name, recall is **0.480**.

The run **fails one of its three pre-declared criteria** and is published that way. The failing criterion asks the frequency-aware arm to stay within 10 points of the blind arm's recall, which is a bad criterion, because the blind arm reaches 0.990 recall at 0.162 precision by merging almost everything. The criterion is left failing rather than rewritten into a pass; the recall cost it points at is real either way.

### Known — the `person` pack does not load its shipped population table

`_PACK_TF_DOMAIN` maps `artist`, `place` and `organisation` to shipped frequency tables. `person` is absent, so `crosswalk(entity="person")` self- calibrates over the two lists being linked and never reads `name_frequencies.json.gz`, despite that table shipping in the wheel and reporting `population_scale=True`. This is the same defect the `organisation` pack was given a map entry to fix.

It is recorded rather than fixed because the benchmark does not support calling it a regression: the self-calibrated default scores **F1 0.637** against the population table's **0.577** on this data, trading 1.7 points of precision for 7 points of recall. Changing the mapping would change `decision_id` values for every person-pack decision, so it needs its own evidence rather than an assumption.

### Added — `datasets/names_dataops/bench_febrl.py`

The Febrl 4 claim — precision 1.0, 87.7% auto-resolved, 96.2% surfaced, carried since v0.1 — now runs. It reproduces **exactly**: all three figures land on the published values.

What it reproduces is the point. Febrl ships `soc_sec_id`, a near-unique synthetic identifier, and with that field in play the engine is substantially joining on a key rather than resolving names. Withhold it and the same pipeline scores precision **0.921** with 282 false merges, auto-resolving 65.7% instead of 87.7%. The number was never wrong. The configuration simply stopped travelling with it, while the prose around it described a representation engine working at scale.

The script declares the name-and-address configuration as its headline and **fails two of its three pre-declared criteria**, published that way, because those criteria asked the harder configuration to hit the easier one's figures.

### Changed — Leipzig 0.9506 is not the out-of-the-box number

`data/scripts/benchmark_leipzig.py` now writes a committed result file, and it records both configurations. Out of the box the pipeline scores precision **0.8500** with 391 false merges. The published **0.9506** requires the caller to declare `refutes_below` on `year`. Both are real; only one was quoted, with an em dash in the baseline column implying there was nothing to compare against.

### Known — the multilingual result cannot be re-run

`47/48` against Presidio's `37/48` has been quoted since v0.2. The 48-case set is not in this repository and nothing here computes the number. It is now labelled unverified in the README and in `the-whole-picture` rather than left sitting beside four figures that can be checked. The same applies to the 58-pair name-equivalence set.

Rebuilding it is tracked work. Until then it is an assertion, and it is marked as one.

### Changed — the README's documentation links now point only at pages that will survive

The docs are being reorganised along the lines Splink uses: a user guide that answers questions people have *while using the tool*, with the essays about what identity is moving to a personal site where they belong. Several concept pages will not survive that move.

A PyPI long description cannot be edited in place, so any link baked into this release is permanent. Three of the six pointed at pages scheduled to move (`sameness-and-similarity`, `arche-in-practice`, `entities`) and have been repointed at Quickstart, How it works, and Re-verify a decision, which are staying and are more useful on a package front page anyway. Every remaining doc link in this wheel's metadata resolves to a page that survives the reorganisation.

---

## [0.4.0a2] — 2026-08-16

**Metadata only. No behaviour changed.**

That is stated first because it is checkable and because a version bump usually implies otherwise. A fresh build was compared member by member against the published `0.4.0a1` wheel, with newlines normalised so a Windows build could be compared against a Linux one. Of 151 files, exactly two differ: `METADATA`, and `_version.py`, which holds the version string and therefore cannot not change in a version bump. Every other code and data file is byte-identical.

The bump exists because a package description, its keywords and its long description are part of what PyPI serves and cannot be corrected in place once a version is published.

### Changed — how the package describes itself

The project is positioned as what it is: entity resolution for messy data from sources that never agreed on identifiers, covering people, places, organisations and products, and reading documents as well as records. Africa is described as where the calibration is deepest rather than as the limit of where the engine runs, because the organisation frequency table is built from company registrations across 65 jurisdictions and the product work is benchmarked on US retail catalogues.

The README now covers work that shipped in `0.4.0a1` and went undocumented on the front page: the five entity packs, `resolve_documents` as a first-class entry point, extraction provenance, and how a third party re-checks a signed decision. It also corrects a figure that would have been wrong in public, where the Leipzig DBLP–ACM result was about to be quoted as an F1 when 0.9506 is the **precision** (recall 0.9960, 115 false merges visible under a complete mapping).

### Removed — a keyword advertising software that does not exist

`MCP` was listed among the package keywords. There is no MCP server in this package and none in the wheel. The roadmap had already corrected the same claim elsewhere; the index entry was the last place it survived.

---

## [0.4.0a1] — 2026-08-15

The document lane, the product lane, and the `EgressGuard` security fix that `0.3.0a2` was going to carry before it was superseded.


### Added — an experimental organisation entity lane

`ENTITY_PACKS["organisation"]` (`"organization"` accepted for the same pack) — companies, cooperatives, unions and institutional bodies. Built for cross-party supplier reconciliation in cocoa, coffee and tea chains, where the aggregation node differs by commodity (society, washing station, factory or estate) but its shape does not: a named site, operated by a legal entity, aggregating from many smallholders.

**Identity contract:** the legal or institutional party, as it would be named on a document evidencing a transaction. Sameness of *site*, membership, ownership, management, certificate or payment destination is **not** sameness of party — each of those is a relationship, and belongs in an edge rather than a merge.

**First accuracy number, on a public labelled set with pre-declared criteria.** Measured on ER_Magellan Fodors-Zagats (946 labelled pairs, 110 positives) — business listings from two restaurant guides, the closest organisation-shaped task in a public, baselined entity-matching suite:

| | precision | recall | F1 | false merges | missed |
|---|---|---|---|---|---|
| **`organisation` pack** | 0.9626 | 0.9364 | **0.9493** | **4** | 7 |
| `person` pack | 0.9863 | 0.6545 | 0.7869 | 1 | 38 |
| token-sort baseline | 0.8333 | 0.9545 | 0.8898 | 21 | 5 |

The three criteria were written down before the run and all pass: **+0.1624** F1 over the `person` pack (needed +0.10), **+0.0595** over token-sort (needed +0.05), and **4 false merges against token-sort's 21**. The token-sort comparison is the meaningful one — a fivefold reduction in false merges while gaining F1 — because "beats the person pack on organisations" only establishes the pack is genuinely calibrated rather than renamed. The margin on criterion 2 is thin and is reported as such.

**What this number is not.** 946 pairs is small; the set is near-saturated (published learned baselines report ~100 F1); and it is Anglophone US restaurant listings. **It says nothing whatever about African organisation names** and must never be cited as if it did. The benchmark that would settle that is OpenSanctions Pairs — 755,540 analyst-labelled pairs, 31 countries, cross-script names — which is CC-BY-NC and requires a purchased licence for commercial use.

The benchmark data is fetched, never vendored: neither Magellan nor DeepMatcher states redistribution terms for the data (the code is BSD), so `datasets/organisations_dataops/bench_organisation.py` ships and the data does not.

**A population frequency table ships with it**, closing the gap the first draft of this entry declared open. Built from GLEIF LEI Level 1 data (**CC0 1.0**, a public domain dedication) — 52,875 organisation name forms across a census of 20 African jurisdictions plus a shallow sample of 45 more. `Central Cooperative Society` in two districts now scores `distinctive_max` 0.138 and routes to review, where it previously merged at 1.0; a genuinely rare shared name (`Kuapa Kokoo Farmers Union`) still matches at 0.808, so this discriminates on rarity rather than merely becoming more conservative.

**The table has two halves, and the curated one is where African calibration lives.** `_data/organisation_tokens.yaml` is hand-editable and applied last, so a curated entry always beats a measured count — the same mechanism as `place_tokens.yaml`, for the same reason. It is not a convenience: GLEIF counts `farmers` **once** in 52,875 organisation names, because LEI registration follows financial-market participation and cooperatives do not register LEIs. Measured alone the table concludes `farmers` is a rare, identifying token, which would let two unrelated `X Farmers Cooperative Society` records clear the distinctiveness gate on that word. No larger pull fixes it; someone who has read a supplier list has to assert it. Editing the YAML is a data change, and rebuilding reuses a cached corpus, so it takes seconds and no network.

The one rule the file must obey, enforced by tests in both directions: never mark a distinctive proper name generic. `kuapa`, `sefwi`, `gicherori` and `kericho` are exactly the tokens that must stay rare — they are what tells one cooperative from another. A commodity word (`cocoa`) is generic; a place word (`sefwi`) is not.

Stated plainly because it bounds what may be claimed: this table knows **corporate** naming and knows **nothing** about West African cooperative naming — LEI lists 51 entities for Côte d'Ivoire, the world's largest cocoa producer. It must never be cited as evidence for a claim about African organisation names. See `datasets/organisations_dataops/SOURCES.md` for the full licence comparison, including why Open Food Facts (ODbL, share-alike propagates to derived databases) cannot be vendored while Trase (CC BY, attribution only) can and is the planned second table.

Two supporting primitives, both additive and opt-in, so no existing pack's published numbers move:

- **`kind: "category"`** — a closed-vocabulary categorical comparator (normalised exact match). Deliberately **not** a distinctive kind: two records agreeing they are both a `SITE` is not evidence they are the *same* site. Its purpose is the site-versus-operator discriminator, the largest false-merge risk in supply-chain data — `Nyeri Hill Factory` and `Nyeri Hill Tea Factory Co Ltd` share a name *and* a coordinate, so name, token and geo signals all point the wrong way at once, and only a declared `entity_class` refutes them.
- **`strip_type: "<domain>"`** on a comparator spec — removes recognised type tokens before comparison, so a name comparator judges `Kuapa Kokoo` rather than letting a shared `Cooperative Union Ltd` carry the score. Unlike `normalize_type_token`, it strips *every* recognised form rather than the longest one, because organisation names stack them where facility names do not.

The `organization` type vocabulary grows from 4 forms to 21, covering cooperative/union/SACCO/licensed-buying-company/estate/factory/washing-station/mill plus European legal forms, so a counterparty's own records normalise on the same footing as the African ones they are joined to.

### Added — extraction provenance on document decisions

A decision derived from a document now records what produced it — `artifact_sha256`, `parser`, `parser_version`, `text_sha256`, `ocr` — on `ParsedDocument.provenance` and `DocumentReport.provenance`. These enter the pins **before** `decision_id` is hashed, so the id moves when the input bytes, the parser version, the rendering, or the OCR setting moves.

Previously such a decision could be *re-run approximately but never re-verified*: the signature covered the verdict while saying nothing about the extraction behind it. A signed wrong merge with opaque extraction provenance is worse than an unsigned heuristic, because it lends institutional legitimacy to something the reader cannot inspect.

`artifact_sha256` and `text_sha256` are **full, untruncated** SHA-256 digests in lowercase hex, so `sha256sum` / `shasum -a 256` / `Get-FileHash` reproduce them exactly. (A pre-release build truncated them to 32 hex chars, which made the standard tools disagree with a field named `sha256` — the one wrong answer it must never give.) This changes `decision_id` for every document-derived decision relative to that build.

New guide: [Re-verify a decision](https://unpatterned-labs.github.io/arche/how-to/re-verify-a-decision/), covering all three lanes and what a recipient of a signed decision should check.

### Added — an experimental electronics product lane

`ENTITY_PACKS["product_electronics"]`, plus the primitives it is built from. One call, no setup:

```python
from arche.resolve import crosswalk
crosswalk(abt, buy, entity="product_electronics", id_field="id")
```

Measured on [Leipzig Abt-Buy](https://dbs.uni-leipzig.de/research/projects/benchmark-datasets-for-entity-resolution) (1,081 x 1,092, 1,097 true pairs, complete ground truth so false merges are visible):

| | baseline, name only | `product_electronics` |
|---|---|---|
| precision | 0.7954 | **0.9707** |
| recall | 0.2197 | **0.6636** |
| F1 | 0.3443 | **0.7883** |
| false merges | 62 | **22** |

**The signal is rarity, and two mechanisms produce it.** With the rules that actually ship, code-blocking alone reaches 0.8865 precision over 881 pairs and the rarity filter lifts it to 0.9973 over 754. (Both over the full cross-product; inside the union blocker's own candidate set the same two rows are 856/0.8843 and 731/0.9973. They are different populations and are never mixed into one series.)

**The frequency table does that work, not the stop list.** Two earlier drafts of this entry got the attribution wrong in opposite directions, so here is the end-to-end measurement instead of an argument — Abt-Buy, shipped pack, with `stop_codes` on and with it emptied:

```text
stop_codes ON  (shipped)   TP 728  FP 22  P 0.9707  R 0.6636
stop_codes DISABLED        TP 728  FP 22  P 0.9707  R 0.6636
```

Byte-identical. On this benchmark the stop list contributes **nothing**, because the table already scores `1080p` far below the gate: `16gb` at df 11 is **0.182** against 1.0 for a code as rare as a unique one, and only the latter clears `DISTINCTIVE_FLOOR` unaided.

What the stop list earns is the small-catalogue case the benchmark cannot show — four records whose only shared code is a resolution give two false merges with it off and none with it on. It is a floor for corpora too small to estimate frequency from, not a substitute for estimating it.

**A calibration bug worth recording, because it made the lane worse than no lane.** `TokenFrequencyTable.distinctiveness` is `min(1, -log10(rel_freq)/5)`, calibrated for the million-token word corpora behind the place and person tables. A code vocabulary is ~2,000 documents, so the rarest possible shared code — one occurrence in each source — scored **0.6205**, below `DISTINCTIVE_FLOOR` (0.75). The gate therefore demoted *every* true product match and recall fell from 0.2197 to **0.0948**. The formula was not wrong; it was being asked a question about a different distribution. `code_rarity` scores document frequency relative to what a unique code looks like *in that corpus* (`min(1, baseline/df)`, where `baseline` is twice the lower-quartile df). An earlier version anchored on the constant 2, which made recall collapse from 0.6636 to 0.0419 on a catalogue where each product is merely listed twice — the score has to be corpus-relative, not absolute.

New public surface:

- `resolve._productcode.extract_product_code_candidates(text, category)` — *candidates*, deliberately not "model numbers". A regex cannot tell a manufacturer code from a retailer SKU from a spec; rarity does that later. Normalisation is most of the lane: raw-string matching finds a shared code on 44.9% of true pairs, normalised on **71.2%**, because one source writes `SB97CS` and the other `SB-97Cs`.
- `kind: "code"` — rarity-weighted code agreement. `None` when either side has no candidate; **0.0**, not a veto, when both have codes and share none — 18.6% of true pairs are in that position (accessories, bundles, retailer SKUs), so a conflict rule would refute them all.
- `kind: "spec"` — agreement on identity-bearing units, for use with `refutes_below`.
- `ProductCategory` / `register_category` — **the modularity seam.** Adding food, books or apparel is a category registration plus a benchmark, not a change to any comparator.

**Identity contract: a purchasable variant (SKU).** A 16GB and a 32GB player are different products however alike their titles, which is why `spec` refutes rather than merely scoring. That contract is data on the category (`identity_units`), not a constant in a comparator, so a lane with different semantics declares different units.

**Scope, stated rather than buried.** There is no generic `product` pack and shipping one would overclaim. The evidence is a single electronics corpus, and on Amazon-GoogleProducts — general merchandise — the lane barely helps and **costs precision**:

| Amazon-Google | baseline | lane |
|---|---|---|
| precision | 0.4898 | 0.4863 |
| recall | 0.3338 | 0.3408 |
| F1 | 0.3971 | 0.4007 |
| false merges | 452 | 468 |

That is +9 true matches for +16 false ones — a marginal precision of **0.36** on the pairs it changes. The F1 gain is real and it is not worth having. Reporting only the F1 would have hidden it.

The rules that work here fail elsewhere by construction — Levi's `501` is rejected twice by thresholds that exist to filter prices and years, `32x32` looks like a model and is not, and reading `600mg` as a drug's model code would be dangerous. The category is flagged `experimental=True` and a test asserts no generic `product` pack exists.

Two further honest limits: the `spec` refutation rests on 47 of 1,097 true pairs — all 47 agree, but that is a thin base — and the code frequency table is self-calibrated over the two catalogues being matched rather than shipped, which is u-probability estimation over the data at hand rather than a shipped asset.

### Added — place-name qualifier splitting

Sources disambiguate places by appending the containing region, and they do not agree on how. On the [Leipzig Geographic Settlements benchmark](https://dbs.uni-leipzig.de/research/projects/benchmark-datasets-for-entity-resolution) — 3,054 records, 4 sources, complete ground truth — the same settlements are written four ways:

```text
NYTimes   Petra (Jordan)      99.7% qualified
DBpedia   Cordoba, Spain      36.8% qualified
Freebase  savannah             0.0% qualified
GeoNames  Split                0.0% qualified
```

A name comparator reads the appended region as part of the identifying string. The real pair NYTimes `Marseille (France)` against DBpedia `Marseille` scored **0.661** against a 0.70 threshold — `placename` 0.900 and `tftoken` 0.533, both diluted by a country name that is not part of the identity.

**The distinctiveness gate was clearing at 0.900 throughout.** This was a representation failure, not a threshold one, and it is worth stating because the tempting fix is to lower `DISTINCTIVE_FLOOR`. That constant is shared with the person lane, where 0.70 lets two different people both named `Ibrahim Musa` auto-merge — `test_coreference.test_s3_common_name_only_is_review` pins it.

Three additions, all opt-in:

- **`arche.split_place_name(name) -> (core, qualifier)`** — public. `('Petra', 'Jordan')`, `('Cordoba', 'Spain')`, `('Split', '')`. A qualifier is only reported when a non-empty core remains, so `(Jordan)` stays whole.
- **`kind: "qualifier"`** — a comparator on the appended region. Returns `None` when either side is unqualified, because three of the four sources leave most names unqualified and absence is missing evidence, not disagreement.
- **`strip_qualifier: true`** — a spec flag on any text comparator, making it judge the core name. Declare both on the same field, no record preprocessing:

```python
{"field": "name", "kind": "placename", "weight": 2.0, "strip_qualifier": True},
{"field": "name", "kind": "tftoken",   "weight": 2.0, "strip_qualifier": True},
{"field": "name", "kind": "qualifier", "weight": 1.0},
```

Measured on the benchmark, pooled across all six source pairs:

| | shipped pack | with the split |
|---|---|---|
| precision (pooled micro) | 0.9862 | 0.9733 |
| recall at auto-match | 0.7135 | 0.9205 |
| surfaced recall | 0.9654 | 0.9806 |
| **review queue** | 1,732 edges | **676 edges** |

Read the last two rows before the third. Auto-match recall moves 20 points, but surfaced recall moves 1.5 — roughly 837 of the newly auto-matched pairs were **already in the review queue**. This is an automation result, 61% less human adjudication for the same evidence, not a discovery result. Precision pays 1.3 points for it, and the worst source pair pays 2.4.

**It ships off by default, and a test enforces that.** Enabling it changes Kano not at all — facility names carry no qualifiers — and on London recovers nothing while adding two more unlabelled auto-matches. The qualifier convention is a property of the *source*, not of places, so it is a capability rather than a default. Turning it on for a shipped pack moves that pack's published numbers.

**On the `spec` refutation.** It is exactly neutral on Abt-Buy — identical precision, recall and counts with and without it. It earns its place from the **identity contract** rather than from this corpus: under a purchasable-variant reading a 16GB and a 32GB player are different products, and the refutation is what makes that contract executable rather than decorative. Only 47 of 1,097 true pairs carry a comparable unit, so this corpus cannot test whether it helps, and a test pins the neutrality so a future change that makes it *harmful* is caught. An earlier measurement showed it costing one true match; that was the `_SPEC` boundary bug refuting `F5C400300W` against `F5C400-300W`, now fixed.

Four robustness fixes from an adversarial review of this lane:

- **`compare_codes` fails loud without a table**, matching `tftoken`. It used to return 1.0, making `16gb` indistinguishable from `2595b002` — a silently worse answer rather than an error.
- **`code_rarity` reads `_as_counts()`**, not `_counts`. A table built from relative frequencies alone carries `_counts = None`, and reading it directly made *every* code score maximally rare with no error.
- **The code table is named in `pins`** as `codes@sha256:…`. It decides whether a shared code is identifying, so two runs with different tables can reach different verdicts on the same pair; an unpinned scoring input makes `decision_id` claim a reproducibility it does not have.
- **One table per declared category**, not one for the first `code` comparator found, and `register_category` refuses to shadow an existing name without `replace=True`.

`build_code_table` now warns when the typical code appears more than twice — an applicability bound said out loud, since the lane was measured on catalogues where a code appears once per source.

The qualifier is a **scored** signal rather than a `refutes_below` discriminator on purpose: qualifiers are written at different granularities and in different forms (`NY` against `New York`), and as a refutation it removed 13 false merges while costing 17 true ones.

### Added — `refutes_below`, a declarable discriminator veto

Any comparator spec may now declare `"refutes_below": x`. When that comparator applies and scores under `x`, the pair is demoted to `review` no matter how well everything else agrees:

```python
{"field": "year", "kind": "date", "weight": 0.5, "refutes_below": 0.99}
```

**Why a weight could not already do this.** A weight is symmetric — it rewards agreement by exactly as much as it punishes disagreement. Some attributes are not symmetric: they disagree meaningfully and agree cheaply. A publication year is the clean case, and DBLP–ACM makes it measurable because the Leipzig mapping is *complete*, so false merges are visible for the first time in this project. Year agrees on **2,224 of 2,224** true pairs and separates 213 of 391 false merges. Raising its weight makes precision **worse**:

| `year` weight (against 7.0 on title + authors) | Precision | Recall |
|---|---|---|
| 0.5 | 0.8500 | 0.9960 |
| 2.0 | 0.8761 | 0.9987 |
| 7.0 | 0.6531 | 0.9996 |
| 25.0 | 0.6531 | 0.9996 |

Thousands of unrelated papers share a year, so turning the field up turns up the noise it sits in. Declared as a refutation instead, on the same declaration:

```text
baseline (year scored)     P=0.8500  R=0.9960   (TP 2215, FP 391)
year refutes_below 0.99    P=0.9506  R=0.9960   (TP 2215, FP 115)
```

**276 false merges removed, zero true matches lost.** Reproduce with `uv run python data/scripts/benchmark_leipzig.py`.

This generalises the geographic veto rather than inventing anything, and keeps its rules:

- **Demotes to `review`, never `no_match`.** A refutation says a human must look, not that the answer is no. Note this is strictly better than what a heavy weight does — a heavy weight pushes the pair under the floor and the edge is *dropped*, so the reviewer never sees the conflict at all.
- **A missing value never refutes.** Absent evidence refutes nothing, exactly as absent coordinates cannot fire `veto_km`.
- **Refutation and scoring stay orthogonal.** `weight` is unchanged by the flag; pair with `"weight": 0.0` for a discriminator that refutes and never confirms.
- **The conflict is named in the evidence** as `<field>_conflict`, because a demotion a reviewer cannot explain is indistinguishable from a bug.
- **Out-of-range thresholds raise** rather than silently always- or never-firing, both of which read as a tuning choice rather than a typo.

Before this, arche had exactly two vetoes: `veto_km`, which requires coordinates, and `id_conflict`, hardcoded to the field name `national_id`. Neither was reachable from a declaration, so the gap blocked publications (year), products (model, pack size), charge points (connector) and people (date of birth) identically.

**No shipped pack declares `refutes_below` yet**, and a test enforces that. Turning it on for `place`, `person` or `artist` changes those packs' published numbers, so it is a separate and separately-measured decision rather than a side effect of adding the mechanism.

### Added — phrase distinctiveness, shipped in the wheel

The gate asks whether two names share something *rare*, and it asked that of **tokens**. That is right where the identifying part of a name is one rare word: ``Karfi Health Post`` clears on ``karfi`` at 0.93. It is wrong where identity lives in a phrase of ordinary words. Every token of ``London Bridge Hospital`` is common — ``london`` 0.69, ``bridge`` 0.61, ``hospital`` 0.35 — so two records of that hospital 30 m apart with byte-identical names were routed to ``review``.

A bigram frequency table now ships alongside the unigram one and the corpus separates the two cases with no curation at all:

```text
general hospital  0.486     london bridge  0.921
primary health    0.322     kings college  0.967
health post       0.349     king george    0.766
```

`TokenFrequencyTable.phrase_distinctiveness` returns the rarity of the rarest **shared** phrase, and the gate combines it with the token measure using `max`, so it can only recover a pair and never demote one.

Four guards, each closing a failure this codebase has already hit once:

- **Only phrases the corpus has actually seen may speak.** Membership is tested against the raw counts, not `rel_freq(g) > floor` — `rel_freq` clamps at the unknown floor, so a genuinely rare phrase and an unseen one return the same number. The first version used the clamped test and silently discarded `london bridge`, which is real and sits below the floor.
- **The phrase table must share its unigram table's tokenisation.** Loading raises otherwise: a phrase assembled under one rule cannot be looked up in counts accumulated under another.
- **A runtime-built table is silent.** Phrase evidence requires `population_scale`, so a small corpus cannot clear the gate on noise.
- **The phrase table is named in the pin**, which now reads `shipped:place@sha256:…+phrases@sha256:…`. It is a scoring input, so a rebuild changes decision ids rather than results silently.

Measured, shipped configuration:

| | before | after |
|---|---|---|
| London hospitals, 86 labelled pairs | 73 auto-matched | **82 (95.3%)** |
| routed to review | 12 | 3 |
| Kano GRID3 x OpenStreetMap | 564 match, 88.1% LGA | 566 match, **88.1% LGA** |

The three pairs still abstaining are the ones that should:

- `Memorial Hospital` against `Memorial Hospital, Woolwich` — that stem appears four times in each source, and `memorial hospital` as a phrase scores 0.554.
- `Nuffield Health Highgate Hospital` against `Highgate Private Hospital` — brand substitution, which belongs in an alias field rather than a comparator.
- `St Mary's Hospital` against a byte-identical `St Mary's Hospital`. This one is worth spelling out, because an identical string abstaining looks like a bug and is not. The rarest shared token is `marys` at 0.716 and the rarest shared phrase is `marys hospital` at 0.704, both under the 0.75 floor — `st` alone has 10,651 occurrences in the place corpus, and London has more than one St Mary's Hospital. The gate is refusing to let a shared location manufacture a merge on a name that does not identify anything, which is the same rule that stops two `General Hospital` records merging. It costs a true pair, and the pair goes to review rather than being lost.

The base wheel grows from 2.46 MB to 2.93 MB.

**A known risk, stated rather than buried.** Phrase rarity makes *containment* errors easier to trip, because a shared phrase is distinctive even when the two records are at different granularities. Among the auto-matches are `King's College Hospital Emergency Department` against `King's College Hospital` and `Charing Cross Hospital` against `Charing Cross Hospital Medical School` — a department and a medical school, neither of which is the hospital.

We are **not** suppressing them, and the reason is that this corpus cannot adjudicate the class: `Caterham Dene Hospital & Minor Injuries Unit` and `Moorfields Eye Hospital (City Road campus)` are labelled *true* while the two above are unlabelled, so a token-subset rule learned here would fit label noise and would also route three known-true pairs to review. Containment needs its own relation labels and its own verdict; until then it is a documented limitation of auto-match on this domain, not a solved problem.

### Fixed — the gate and the frequency table could silently disagree about what a token is

`resolve/_gate.py` kept its own `_TOKEN_RE`, duplicating the one in `resolve/_tokenfreq.py`, under a docstring asserting the two "match". Nothing enforced that. Editing one and not the other raised nothing and warned nothing: the table counted one vocabulary while the gate looked up another, so a tokenisation change could appear simply not to work while the suite stayed green. We hit exactly that while developing the change below, twice.

There is now **one tokeniser**, and the rule is a property of the *table* rather than of a call site. `TokenFrequencyTable` carries `token_rule`, serialises it, reads legacy payloads as `plain`, and **refuses to `merge` across rules** — counts accumulated under one tokenisation do not mean the same thing under another. `_gate` and `weighted_token_sim` both take the rule from the table they were handed.

`packages/arche-core/tests/test_token_rules.py` pins all of it, including that `_gate` no longer defines a token regex at all.

### Added — `possessive` tokenisation rule, and the place table rebuilt under it

`Queen's` tokenised as `queen` + a bare `s`, so `Queens Hospital` and `Queen's Hospital` shared nothing but `hospital` (distinctiveness 0.35) and were routed to `review` despite a name similarity of 0.987.

The new rule emits the joined form **alongside** the originals — `queen`, `s`, `queens` — never instead. Two alternatives were measured on a London hospital benchmark (OpenStreetMap x Wikidata, 86 labelled pairs, with the table rebuilt under each rule so no query hit counts accumulated differently):

| rule | auto-matched | vs baseline |
|---|---|---|
| `plain` (previous behaviour) | 72 / 86 | — |
| strip the possessive entirely | 71 / 86 | **1 worse**, 0 recovered |
| emit alongside (`possessive`) | 74 / 86 | 2 recovered, 0 lost |

Stripping recovers nothing because `Queens` and `Queen's` still reduce to different tokens; it only deletes a token that was never the deciding one. Folding — emitting `queens` *instead* — was rejected for demoting `St Mary Hospital` against `St Mary's Hospital` from 0.683 to 0.504.

**Additivity is not free, and the first version of this change broke it.** `weighted_token_sim` is a ratio, so an extra token on one side only inflates the union and lowers the score: `St Mary Hospital` vs `St Mary's Hospital` fell 0.763 to 0.563. The comparator now scores under both the table's rule and `plain` and takes the better, which makes the rule additive by construction rather than by argument. The shipped `place` table is rebuilt under `possessive`; its content version changes, so every `decision_id` computed against it changes, which is correct and intended.

Measured effect, shipped configuration: **London 73 -> 75 of 86 auto-matched**; **Kano GRID3 x OpenStreetMap unchanged** at 564 matches and 88.1% LGA agreement.

Two limits worth stating rather than burying. The London figure is an auto-match rate over a *tag-bearing positive subset* — the labels come from OpenStreetMap `wikidata=` tags, only 91 of 226 records carry one, and an absent tag means *unlabelled*, not *non-match*. It is not a recall measurement and there is no precision instrument for that corpus yet. And additivity is guaranteed **within a table**: rebuilding shifts the denominator for every token, so whether a migration demotes anything is a benchmark question, not an invariant.

## [0.3.0a2] — never published

**This version does not exist on PyPI and never will.** It was versioned, changelogged and merged, then superseded by `0.4.0a1` before it was tagged. The section is kept rather than deleted because `SECURITY.md` pointed readers at it for a period, and a changelog that quietly loses a version its own advisory cited is worse than one that admits the gap.

Everything below shipped in **`0.4.0a1`**.

A security fix and the documentation corrections it turned up. No new features.

### Fixed — `EgressGuard` emitted detected values in clear when spans overlapped

**This is a security defect in the component whose entire purpose is to stop exactly that, and it affects `0.3.0a1`.** Anyone using `arche.guard.EgressGuard` should upgrade.

`_project` replaced detected spans right-to-left and skipped any span that overlapped one it had already consumed. It sorted by `(start, end)` descending, which reaches the *innermost* span first, so the **container** was the span that got skipped — and the part of it outside the inner span was never replaced. The docstring claimed the opposite ("the outer, earlier-consumed span wins"); the code did not do that.

This was not a corner case. The shipped Nigerian detector set produces nested spans on any ordinary address, where `PII-4-ADDRESS` contains `PII-4-LOCATION`:

```text
in    Janet Okafor lives at 12 Awolowo Road, Ikoyi, Lagos.
0.3.0a1  Janet [NAME:…] lives at 12 Awolowo Road, Ikoyi, [LOCATION:…].
0.3.0a2  Janet [NAME:…] lives at [ADDRESS:…].
```

Two things made it hard to notice. The street address crossed the boundary in clear, and `PII-4-ADDRESS` was **absent from `GuardedProjection.fields` entirely**, so nothing downstream could tell that a detection had been dropped. Severity also inverted: under NDPA-2023 `ADDRESS` generalises while `LOCATION` is retained, so the span discarded was the more restricted one.

Overlapping detections are now grouped into disjoint regions and each region is replaced exactly once — the same resolution `policy.engine` already applied to redaction. Within a region the **action** comes from the most restrictive member (the safety property) and the **label** from the widest (an address containing a name is still an address). The token is derived from the whole region's text rather than one detection's, because the region is what leaves.

`GuardedField` gains **`covers`**, a tuple of every category absorbed into the region, so a collapsed region stays auditable. Existing fields are unchanged and the dataclass remains backward compatible.

Six regression tests were added, including an end-to-end one that runs the real pipeline and asserts no detection's text survives in the projection. The prior tests covered only disjoint spans, which is why this passed for a full release.

### Fixed — `extract_places_llm(config=...)` never reached the provider

`llm/spatial.py` called `providers.complete(messages, config)`. The signature is `complete(config, messages)`. Every call through the `config=` path handed the provider a list where the configuration belonged and failed on the first attribute access, so the documented "bring your own LLM" route for spatial role extraction did not work at all.

`llm/declarative.py` and `llm/extraction.py` both call it correctly, so this was one transposition rather than a pattern.

It survived a release because the entire spatial test suite passes `complete_fn=`, which bypasses the provider module. Three tests now cover the `config=` path — argument order, the model pin, and the mutually-exclusive argument check — and the first of them fails against the old code.

### Added — Huduma Namba detection (`PII-2-HUDUMA`)

Closes the gap the README correction above exposed. A Huduma Namba was previously matched by the NHIF pattern and reported as `PII-2-NHIF`: mislabelled, not missed, so a caller filtering on NHIF silently received Huduma numbers and a caller looking for Huduma found nothing.

Detection is **cue-anchored by design**. The NIIMS number has no check digit and its 8-12 character range overlaps both NHIF (8-9 digits) and the National ID (7-8 digits), so a bare number genuinely does not say which of the three it is. Matching bare digits as HUDUMA would have inverted the bug rather than fixed it, and started mislabelling NHIF numbers instead. The pattern fires only where the text says "Huduma", which is the same evidence a person uses and the only evidence present — hence 0.88 confidence against 0.40-0.45 for the bare-digit patterns.

Added to both the jurisdiction detector (`detect.ke.ids`) and the pan-African fallback (`detect._africa.ids`) so the two cannot diverge, ordered ahead of the bare-digit patterns. `PII-2-HUDUMA` maps to `mask` at `high` tier in the Kenya DPA pack, and `HUDUMA` joins the foundational identity classes — it is the NIIMS identity, not a sector-specific functional id. The `PII-2-NATIONAL_ID` rationale no longer claims to cover Huduma.

Ten tests, including the ones that pin what it must *not* do: no bare number is claimed as a Huduma Namba, and the cue is word-bounded so "shuduma" does not trigger it.

### Fixed — documentation that overstated what exists

Found while auditing our own claims for the above.

- **`roadmap.md` said the MCP server was "built but unpublished"** and described its security behaviour in detail — offsets not raw PII, no reveal option on any agent path, fails closed without a statute. **No MCP code has ever existed in this repository.** All three claims are corrected in place rather than quietly deleted, because asserting security properties of software that was never written is the more serious error of the two.
- **The PyPI front page claimed independence we explicitly disclaim.** The package README said the Kano crosswalk gives "88.2% agreement with **independently-recorded** administrative boundaries" and linked to a page whose first paragraph says "**It is not independent validation**" and reports 88.1%. Corrected to state the weak label, the shared lineage, and that the figure is a consistency check.
- **"Six statute packs at v1.0"** — six packs ship; three are `v1.0` and three are `v0.1-scaffold`. The README now says which are which.
- **"~310KB base"** — the base wheel is **~2.5 MB** and has been for some time; the place frequency table added 1.2 MB of it. Also corrected in the roadmap, which said ~1.3 MB and "1,456 tests" against an actual 1,561.
- **Huduma Namba was listed as a detected government ID.** It is declared in `jurisdictions.kenya` with a validator but has **no pattern in the detector set**, so a Huduma number is matched by the NHIF pattern and reported as `PII-2-NHIF` — mislabelled rather than merely missed. Removed from the coverage table and named as a gap.
- **"~500 cities"** in the detection-layer notes — the gazetteer holds 102 cities and 134 aliases (236 lookup keys).
- **`pyproject.toml` listed five workspace members that are not on disk** (`arche-mcp`, `arche-graph`, `arche-live`, `api`, `demo`).
- **`data/scripts/build_bridge_file.py` imported `arche_mcp`** and raised `ImportError` on every run. The handler it wanted was lifted into core as `resolve.reconcile` with the same signature.

## [0.3.0a1] — 2026-08

First alpha of the 0.3 (beta) line. The published beta criteria (DPA-consulted statute packs at v1.0, the Africa Address Benchmark with cross-tool baselines, a 90-day production deployment) remain the gate for `v0.3.0` proper; this alpha opens the line and its breaking-change window.

### Changed — statute pack maturity, stated honestly

- **Every pack now declares its maturity in two independent fields.** `NDPA-2023`, `GDPR` and `HIPAA Safe Harbor` ship at `version: v1.0`. `POPIA`, `Kenya DPA` and `Ghana DPA` remain `version: v0.1-scaffold`: they carry complete category mappings, but the version bump is held until their cited sections have had a second reading. Previously the label meant two different things depending on the file — GDPR / HIPAA were already `v1.0` with no external review, while three packs with equally complete mappings sat at `v0.1-scaffold`. `review_status` (below) is what disentangles those two meanings; `version` alone never could.
- **New `review_status` field on every pack**, orthogonal to `version`: `version` means *complete and stable* (our work); `review_status` means *who vouches for the mappings* (a fact about the world). Values are `self-reviewed` (arche's own reading of the cited sections) or `regulator-reviewed`. The loader **fails closed**: a pack claiming `regulator-reviewed` without a `reviewed_by` is rejected, because a claim about regulator engagement is the one claim this product must never fudge. All six shipped packs are `self-reviewed`; none claims regulator review. Exposed as `Statute.review_status` / `.reviewed_by` / `.reviewed_on`.
- **Beta criterion revised** accordingly — from "POPIA, Kenya DPA and Ghana DPA reach v1.0 after structured DPA consultation" to "every shipped statute pack carries a complete category mapping with cited sections and a declared review status." Regulator review is now tracked per pack and sought continuously, rather than gating a release. Revised in the open rather than quietly re-checked. Of the four criteria: **one met, one partially met, two open** — the roadmap tracks each one.

### Changed — the roadmap is a living document again

- **`concepts/roadmap.md` rewritten for v0.3.0a1.** It had drifted a full positioning behind: it described a 980-test v0.2.0a3 whose lead was African PII detection, listed `resolve` / `sign` / places as "power-user workflows, not the lead pitch", and described the statute packs before `review_status` existed to say who vouches for them. It now covers what actually ships (resolve, declare, the LLM lane, spatial roles and the referee, detect + govern, attest). No MCP server ships in this release — `arche-mcp` is not published and no server code lives in this repository; documentation that describes MCP tools in the present tense is being corrected. The roadmap tracks the beta criteria with per-criterion status, separates **in flight** work into the two live tracks, states each **gated** item with the prerequisite that gates it, and records three direction changes with their reasons — a roadmap that never logs its own reversals is a wish list. Status vocabulary (shipped / in flight / gated / not committed) is defined at the top and used consistently.
- **Beta criterion 3 corrected to *partially met*.** The v0.3.0a1 notes first marked it done on the strength of the callable-shim removal, but the criterion as published requires deleting the whole PEP 562 lazy v0.1 surface — which we deliberately did not do, to avoid breaking alpha users twice in one release. The callable shims are gone; the remaining legacy names are deprecated with removal targeted for v0.4.

### Removed (breaking)

- **The v0.1 callable-module shim `arche.resolve(text)`.** Promised for v0.3 since the v0.2 migration; calling the module now raises `TypeError`. `arche.resolve` is purely the facade package (`resolve.pairwise`, `resolve.crosswalk`); `Pipeline.process()` is the composition-pattern replacement. The `arche.detect(text)` callable is **kept deliberately** — it is the documented Level-2 workhorse, not a compat shim. Remaining v0.1 lazy names stay importable through the 0.3 line; their removal is targeted for v0.4. `ResolvedEntity` keeps its name (decision 2026-08-07).

### Added

- **Resolution became a first-class surface.** `resolve.pairwise()` scores a single pair and returns a `CoReferenceDecision` (`identity` is one of `same_entity` / `review` / `different`); `resolve.crosswalk()` runs a whole table and returns `matches`, `count`, `blocking` and `pins`; `resolve.reconcile()` and `resolve.sign_edges()` close the loop.
- **Union blocking.** Candidate generation ORs spatial cells, rare shared tokens, and shared identifiers (`union_candidate_pairs`) rather than blocking on geography alone. `blocking_recall()` measures the result.
- **Declare your own schema.** One YAML declares your fields and annotates each with an arche role; `Declaration` generates the comparators, the masking, the JSON Schema your LLM extracts into, and a content-hash pin that enters every decision id. Driven from the CLI with `arche schema validate` and `arche schema gen`.
- **The LLM lane.** `extract_declared()` reads messy text into a declared schema with hallucinated fields recorded as violations rather than values; `grade_pairs()` and `grade_extractions()` score a model's judgment with `review` counted as an honest abstention rather than an error.
- **Spatial role labeling.** `extract_places()` labels which address in a sentence is the origin and which is the destination and returns the linguistic cue that decided it. Conflicting cues, missing cues, and negated cues all yield `role="unknown"` at floor confidence rather than a guess. A 22-case labelled gold set ships inside the wheel (`load_gold()`) with a refusal-aware scorer (`grade_places()`), so the same set grades your own extractor, including your LLM.
- **Attestation.** `attest()` and `verify_attestation()` sign a decision together with the exact representation that produced it — engine version, thresholds, blocking strategy, table provenance, declaration pin.
- **The artist entity pack** — 38 equivalence groups across 112 name forms, demonstrating that a new entity type is data rather than new code.
- **`arche compare`** — the CLI front door, masked by default, with `--demo` requiring no data of your own.

### Fixed

- **`statute_at_signing` no longer double-prefixes the version.** Statute packs store `version: v1.0`, and the envelope builder prepended a second `v`, so every signed envelope carried `NDPA-2023@vv1.0`. Now `NDPA-2023@v1.0`. The round-trip test had pinned the malformed string, which is why it survived; the assertion has been corrected.
- **Attestations no longer claim reproducibility they do not have.** `reproducible` was computed as `mode == "jws"` — a fact about the signing format, not about the decision. So a decision built from an LLM extraction was signed as `reproducible: True` even though its own `extraction` pin recorded `reproducible: false`, putting both claims inside the same signed artifact. It is now derived from the decision's pins: any pin declaring itself non-reproducible makes the attestation say so. SD-JWT remains non-reproducible regardless, since salted disclosure digests are not byte-stable. Surfaced while verifying the bring-your-own-LLM path end to end.
- **`dir(arche.llm)` now shows the LLM API.** Everything except `LLMConfig` loads lazily through the module's `__getattr__`, and Python's default module `dir()` reads `__dict__` — so the module advertised `LLMConfig` alongside `Any`, `annotations`, `dataclass` and `field`, and none of the actual functions. Invisible to tab-completion and unhelpful at a REPL. `__dir__` now returns the curated public surface plus the submodules, deterministically regardless of what has been imported.
- **`HarnessReport` and `Divergence` are importable from `arche.llm`.** `grade_pairs()` returns a `HarnessReport` whose `divergences` are `Divergence` objects, but neither type could be imported from the package that returns them, so callers could not annotate against them. `DeclaredExtraction`, `build_messages` and `build_places_messages` were likewise reachable or useful but unlisted; `__all__` and the lazy-import map are now generated from one table so they cannot drift apart.
- **PyPI project metadata.** The `Documentation` URL pointed at `docs.unpatterned.org`, which does not resolve; it now points at the published site. `Changelog` and `Issues` links added.
- **The package version is single-sourced.** `pyproject.toml` declared `0.2.0a3` while `arche.__version__` reported `0.3.0a1`, so the built wheel would have gone out under the previous release's number. Version is now read from `src/arche/_version.py` and the two cannot drift again.

### Changed — geography can now refuse (breaking for the place pack)

- **The place pack gained a geographic veto, `veto_km: 10.0`.** Distance was a weighted signal at 1.0 against name+tftoken's combined 4.0, so it could be outvoted: two Kano facilities sharing a common Hausa name merged **143 km apart** with the geo comparator scoring 0.000. Distance is a physical constraint, not a preference, and it now demotes an otherwise-matching pair to `review`.

Benchmarked on GRID3 × OpenStreetMap (Kano, 685 × 1,723), scored against LGA agreement — a label both sources carry independently and neither derives from the other:

  | veto | same-LGA | diff-LGA | precision | matches >10 km |
  |---|---|---|---|---|
  | none | 481 | 134 | 78.2% | 73 |
  | 50 km | 481 | 110 | 81.4% | 49 |
  | 25 km | 481 | 77 | 86.2% | 16 |
  | **10 km** | **479** | **64** | **88.2%** | **0** |

Shipped defaults now resolve 545 matches at **88.2% LGA precision**, with nothing matched beyond 9 km and **170 pairs moved into review** carrying `geo_conflict_km` as evidence.

It demotes to `review`, never `no_match` — the asymmetry is the point. Being too strict costs a human glance; being too loose costs a clinic its allocation. Records without usable coordinates are never vetoed, because absent evidence refutes nothing.

- **`arche.resolve._orthography` — orthographic keying for name tokens.** A settlement written `Mai Tsidau` in one registry and `Maitsidau` in another shared no token, so the distinctiveness gate never fired and the true match was dropped. `_data/orthography.yaml` ships a Hausa pack: adjacent-token boundary collapsing, nasal assimilation (`n → m` before `b`/`p`), and ten curated equivalence groups. On Kano it recovers 13 real pairs (`Yan Gwarzo`/`Yangwarzo`, `Kafin Maiko`/`Kafinmaiko`, `Sanbauna`/`Sambauna`) with **zero demotions**.

Strictly additive by construction: `max(literal, keyed)`. An earlier wiring computed the Jaccard over keys *instead of* literal tokens and recovered 13 pairs while demoting 79 — the benchmark caught it. Vowel alternations (`Ririwai`/`Riruwai`) are recorded in the pack as `known_gaps` rather than guessed at; resolving them needs a Hausa speaker, not a pattern.

Off by default (`orthography=None`) on `weighted_token_sim` and `shared_name_distinctiveness`, because it changes scores.

### Changed — `Pipeline` now detects email addresses by default (breaking)

- **`emails` joins the default detector set.** It was opt-in, on the stated grounds that adding it "would change existing callers' detections, policy outcomes and redacted text". That was true, and it was the wrong trade.

An email address is PII under **all six** shipped statute packs — each maps `PII-3-EMAIL` to `tokenize` or `mask` with a citation — and `Pipeline` is the redaction path. A redaction pipeline that returns email addresses in the clear, by default, is not a compatible behaviour worth preserving.

  ```text
  before  'Contact Fatima Abdullahi at fatima.abdullahi@example.ng about NIN 12345678901.'
  after   'Contact NAME_099000a2 NAME_e38a0fcd at EMAIL_b07216d6 about NIN [NIN].'
  ```

Callers who need the previous output can narrow explicitly with `Pipeline(detectors=[...])`.

### Fixed — redaction leaked plaintext on overlapping detections

- **`apply_policy` spliced each detection independently**, in reverse start order. That is correct only for disjoint spans. Detectors nest routinely — a NAME inside an ADDRESS, a LOCATION inside an ADDRESS — and the second splice then applied original-text offsets to an already-resized string.

On ordinary Nigerian address text, with the shipped detector set and no options, that produced:

  ```text
  'Plot 5 Ibrahim Taiwo Road, behind the Total filling station, Kano.'
      ->  '[ADDRESS]o Road, [ADDRESS].'        # 'o Road' leaked
  '12 Adeola Odeku Street, Victoria Island, Lagos.'
      ->  '[ADDRESS], Lagos.'                  # 'Lagos' survived inside a masked span
  ```

`detections` and `policy_outcomes` were correct throughout; only the rewritten string was wrong, which is the worst shape for this class of bug — the output looks redacted.

Overlapping spans are now grouped and each group replaced once. The **action** comes from the most restrictive member (`drop > mask > tokenize > generalize
  > audit > retain`), because letting the outer span win would emit a
generalized address still containing a NIN the pack said to mask, and letting the inner win would leave the rest of the address in clear. The **label** comes from the widest member, because an address containing a name is still an address.

Every detection still gets its own outcome, in input order, with its own category, action and citation. Disjoint spans — the common case — are unaffected.

### Security

- **`sign.verify()` no longer trusts the key a token names for itself.** `allow_did_key_from_kid` defaulted to `True`, so `verify(token)` with no key fell back to decoding the public key from the token's own `kid`. Since the signer chooses `kid`, anyone could sign a payload with their own keypair, self-assert the matching `kid`, and get `valid=True` — with no way to tell from the result that nothing had been authenticated. The module docstring taught exactly that call.

**This is a breaking change, deliberately.** `verify(token)` with no `public_key` and no `resolver` now returns `valid=False` and an error naming both options. Callers who want the keyless offline path opt in with `allow_did_key_from_kid=True`.

`VerificationResult` gains two fields so the question is answerable at all: `key_source` (`"pinned"` / `"resolver"` / `"self-asserted"`) and `trusted`, which is True only for the first two. **`valid` answers "does this signature match this key"; only `trusted` answers "and did that key come from somewhere I control".** `VerifyExtractResult`, `AttestationVerifyResult` and `SDJWTVerifyResult` carry the same two fields.

`VerifyExtractWorkflow`, `verify_attestation()` and `verify_sd_jwt()` opt in explicitly, so **offline envelope verification still works exactly as documented** — a recipient with no pinned key can still check an envelope with no resolver and no network call. What changed is that the result now reports `signature_trusted=False` in that case, instead of being indistinguishable from a verified issuer.

Five regression tests now pin this contract. The suite previously had none: every signing test called the bare form, so the behaviour was asserted as correct rather than caught.

### Known issues

- **`Pipeline(address_parsing=True)` is currently a no-op** — `result.addresses` stays empty. Call `arche.addr.parse_addresses()` directly meanwhile.
- **`Pipeline` does not detect email addresses.** `arche.detect.detect_emails` works standalone but is not in the default detector chain, so emails survive redaction. Pass an explicit `detectors` list if you need them.

## [0.2.0a3] — 2026-05-28

### Changed

- **PyPI metadata corrected.** `description` and `keywords` in pyproject.toml were still carrying the old "identity workflow framework" positioning; rewritten to match the v0.2 tagline ("African PII detection that cites the law it enforces"). v0.2.0a2 is yanked from PyPI for the same reason, its summary actively misrepresented the project.
> African PII detection that cites the law it enforces. Government IDs, names, phones, addresses for NG/KE/ZA/GH — grounded in NDPA, POPIA, Kenya DPA, Ghana DPA. Composes with Presidio, GLiNER, and Splink.
- **Classifiers refreshed.** Added Financial / Legal / IT audiences, Security + Text Processing topics, OS Independent, Typing :: Typed. Dropped Scientific/Engineering :: AI, it drew the wrong audience for a rule-based PII library.
- Keywords scrubbed of `identity-resolution`, `entity-resolution`, `digital-public-infrastructure`, `workflow-framework`, `DPI`, `identity-workflows` (all v0.1 framings); replaced with PII / data-protection / per-jurisdiction terms.
- **Authors field** now uses `{name = "Dennis Irorere", email = "connect@unpatterned.org"}` instead of bare `{name = "unpatterned.org"}`, so PyPI's contact link points somewhere real.


## [0.2.0a2] — 2026-05-28

> **Headline.** `arche-core` is now **African PII detection that cites the law it enforces**. v0.2.0a2 makes that real: every `Pipeline.process()` detection ships with a sensitivity tier and the specific statute section that classifies it, mapped to one of six closed actions under NDPA, POPIA, Kenya DPA, or Ghana DPA. Plus an MVP address parser (633 LOC), a web-fetch ingest helper, a places resolver, and the deletion of every DPI-adapter and FHIR stub that was promising but unimplemented. The wheel is a ~310KB base install, 980 tests passing, no mandatory ML deps.

### Added

- **`arche.addr.parse_addresses` and `Address` types**: 633-line address parser MVP covering Nigerian and South African landmark-anchored formats, with jurisdiction inference and a compiled-in gazetteer. Wired into  `Pipeline` via the `"addr"` package.
- **`arche.ingest.from_url`**: SSRF-guarded HTTP fetch helper for ingesting text from public URLs. Uses `httpx` with tight redirect / timeout controls.
- **`arche.resolve_places` and `arche.list_places`**: new public functions for jurisdictional place lookup with verifiable JWS audit receipts.
- **`Detection.sensitivity_tier` and `Detection.regulatory_citation`**: every detection emitted by `Pipeline.process()` now carries both. Tier is one of `high` / `moderate` / `low`. Citation is the actual statute section (e.g. `"NDPA-2023 s.30, NIMC Act s.27"`).
- **`SensitivityTier` enum** at `arche.types`.
- **`arche.detect.ip`** — IPv4 / IPv6 / private-range / Tor exit detection.
- **`arche.detect.digital_id`** — decentralized identifier (DID) and verifiable credential reference detection. Emits the new `PII-2-DID` category.
- **`PII-4-LOCATION`, `PII-2-DID`, `PII-5-CRYPTO_WALLET`** taxonomy categories, with statute mappings in NDPA-2023.
- **Shared `_lexicon_detect` helper** for name / location / address lexicon detectors — collapses three near-duplicate implementations into one.
- **Names, locations, addr, ip, digital_id** wired into `Pipeline`'s default detector chain. `Pipeline(jurisdiction="NG").process(text)` now runs all of them by default.


### Fixed

- Linter cleanup across the package (ruff + import organization).
- Stray `demo/demo/` directory artefact removed.
- Three dead-code blocks deleted (unused legacy helpers).

### Public API surface

Recommended for v0.2 (in `__all__`):

```python
from arche import (
    # PRD 10.1 framework primitive
    Pipeline, Result, Detection,
    # Level-2 workhorses
    detect, match, link, resolve,
    # v0.2.0a2 places surface
    resolve_places, list_places,
    # version
    __version__,
)
```

The v0.1 surface (~50 names: `extract`, `detect_pii`, `resolve_entities`, `to_html`, etc.) remains importable via PEP 562 lazy attribute access on `arche`, with `DeprecationWarning` on first use. Removed in v0.3.

### Stats

- 980 tests passing, 3 skipped, 0 failed (`uv run pytest packages/arche-core/tests`)
- Base wheel: 310 KB (`arche_core-0.2.0a2-py3-none-any.whl`)
- Source tarball: 325 KB
- Python: 3.11, 3.12, 3.13 supported
- CI matrix: Linux / macOS / Windows × Python 3.11 / 3.12 / 3.13

## [0.2.0a1] — prior

Initial v0.2 alpha. Highlights:

- `Pipeline`, `Result`, `Detection` — the v0.2 framework primitive (PRD §10.1).
- Statute-grounded policy engine (`arche.policy`) with NDPA, POPIA, Kenya DPA, and Ghana DPA mappings.
- Verifiability substrate (`arche.sign`, `arche.credentials`): Ed25519 + JWS envelope, did:key, SD-JWT-VC.
- v0.1 backward-compatibility shim: every v0.1 name remains importable through PEP 562 lazy attribute access on `arche`. Removed in v0.3.
