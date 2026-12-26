---
template: home.html
hide:
  - footer
---

<section class="hero">
<div class="hero-copy">
<p class="kicker">Open-source Python library</p>
<h1>Linked, protected, explained.</h1>
<p class="lede">arche turns messy documents and records into data you can trust. It decides which records are about the same person, place or organisation, and says <em>review</em> when it cannot tell. It finds the personal data in them and masks what each country's policy pack says to mask. Every decision has an id you can look up, explain and replay. It runs on your own machine.</p>
<p class="actions"><a class="btn" href="get-started/five-minutes/">Get started</a><a class="btn secondary" href="how-it-works/">Read how it works</a></p>
<p class="position">Search and a language model can propose a match. <strong>arche decides it, protects the people in it and keeps the record.</strong></p>
</div>
<div class="term"><div class="term-bar"><i></i><i></i><i></i><span>terminal</span></div>
<pre><span class="dim">$</span> pip install arche-core
<span class="dim">$</span> arche redact --jurisdiction NG --backend basic --method mask --text \
    "Patient Amina Bello (NIN 12345678901) called from 0803 000 0412.
     Send the bill to accounts@lagosclinic.example."

Patient [NAME] [NAME] (NIN [NIN]) called from [PHONE].
Send the bill to accounts@lagosclinic.example.
<span class="ok">5 span(s) under NDPA-2023 (NG, basic, mask)  decision_id red:sha256:b02c03ba…</span></pre>
</div>
</section>

<div class="figure-wrap"><img class="figure" src="assets/arche-how-it-works.png" alt="How arche works: documents and records are read, personal data is found and masked, records are linked and checked against your identity graph, unsure cases go to a person, and every decision is recorded."></div>

<section class="cards">
<div class="card">
<h3>It links</h3>
<p>Two records, two lists, one list, or a folder of documents. <code>same_entity</code>, <code>review</code> or <code>different</code>, with the evidence. An identity graph you already have (Neo4j, Ladybug, RDF, DuckDB) can check each match.</p>
</div>
<div class="card">
<h3>It protects</h3>
<p>Names, ids, phones and homes in text from Nigeria, Kenya, Ghana, South Africa, the UK, the EU and the US. It tells a person's details from an organisation's, and cites the section of the law behind each mask.</p>
</div>
<div class="card">
<h3>It explains</h3>
<p><code>decision_id</code> is a content hash over the evidence and the pinned versions. Keep it in a ledger to look it up, explain it and replay it; sign it for someone who does not trust you. Model-made decisions are recorded but not replayed.</p>
</div>
<div class="card">
<h3>It stays with you</h3>
<p>The base install needs no network and no model. A local model can judge whose a detail is or settle an unclear match; any other provider is sent the text only if you choose it, and the record says which ran.</p>
</div>
</section>

<section class="for-section">
<p class="section-title">Built for</p>
<div class="for">
<div><h3>Linking sensitive records</h3><p>An identity register, a civil registry and a health insurer each run arche where their records are, and answer "is this person yours?" with a signed decision, never the record. <a href="how-it-works/linking-sensitive-records/">How</a></p></div>
<div><h3>Public registers</h3><p>Charities, clinics, schools and companies across lists that disagree on spelling, places and ids, with former names and ownership from your graph.</p></div>
<div><h3>Data handed to a model</h3><p>What is in this text, whose it is, under which law, and what may leave the machine. An MCP server so an agent masks before it sends.</p></div>
<div><h3>Delivery addresses</h3><p><em>The blue gate behind Elim Pharmacy, 124 Elim Streat.</em> A verified place when the evidence is strong, one short question when it is close, an honest refusal when it is weak.</p></div>
</div>
</section>

<section class="for-section">
<p class="section-title">What is measured</p>
<div class="for">
<div><h3>Personal data</h3><p>On 200 invented texts from six countries, arche with its small local model hid <a href="reference/benchmarks/#pii-set-2">92.5% of personal details</a>; Presidio hid <a href="reference/benchmarks/#pii-set-2">58.4%</a>, GLiNER2-PII alone <a href="reference/benchmarks/#pii-set-2">81.9%</a>.</p></div>
<div><h3>Graph facts</h3><p>Shown to a model choosing a charity's company, former names, shared addresses and ownership cut wrong matches <a href="reference/benchmarks/#graph-facts">from 88 to 43</a>.</p></div>
<div><h3>African addresses</h3><p>Every field right on <a href="reference/benchmarks/#addresses">52% of Nigerian, Kenyan and Ghanaian addresses, against 16% for libpostal</a>; level with libpostal on Western addresses.</p></div>
<div><h3>What went against us</h3><p>Matched against search and a language model, arche's engine <a href="reference/benchmarks/#head-to-head">won none of three lists</a>. Every result, for and against, is on <a href="reference/benchmarks/">Benchmarks</a>, and beside other tools on <a href="reference/compared/">arche and other tools</a>.</p></div>
</div>
</section>

<section class="example">
<div class="example-head">
<h2>The same, from Python</h2>
<span>Three fragments of text mention someone. They share a national id and a name, once with a middle initial, disagree on an email, and none of the addresses match. Same person?</span>
</div>

```python
import arche

text1 = "Adesola Okonkwo, NIN 12345678901, address: 123 Maple Street, adesola@example.com"
text2 = "Adesola Okonkwo, NIN 12345678901, adesola@gmail.com, address: 124 Maple Street"
text3 = "Adesola E. Okonkwo, NIN 12345678901, adesola@gmail.com, address: 231 Elim Street"

ledger = arche.attach("duckdb:///:memory:")            # a file path keeps it
person = dict(entity="person", jurisdiction="NG", backend="basic", store=ledger)

r12 = arche.compare(text1, text2, **person)
r13 = arche.compare(text1, text3, **person)
r23 = arche.compare(text2, text3, **person)
print(r12.identity, r12.action, "|", r23.identity, r23.action)

(entity,) = ledger.entities()                          # three texts, one person
print(entity.shared, entity.conflicts)
print(ledger.replay(r12.decision_id).reproduced)       # the same decision, again

safe = arche.deidentify(text1, jurisdiction="NG", backend="basic")
print(safe.text)                                       # the statute chose each rendering
```

```text
same_entity merge | same_entity merge
{'national_id': '12345678901'} {'email': ['adesola@example.com', 'adesola@gmail.com'], 'full_name': ['Adesola Okonkwo', 'Adesola E. Okonkwo']}
True
NAME_f71c6342 NAME_925a28e1, NIN [NIN], address: [ADDRESS], EMAIL_3f6caee6
```

<p class="example-note"><code>identity</code> is what arche believes: the same person, because a shared national id is distinctive. <code>action</code> is what it recommends: <code>merge</code>, because the name corroborates the id; on a national id alone it would say <code>hold</code>. The email the records disagree on is not averaged away, it sits in <code>conflicts</code> for whoever acts on the entity. The ledger noticed that three pairwise answers describe one person, kept the receipts, and can make any of them again. The last line is the copy the statute permits, from the same detectors.</p>
</section>

<section class="docs-section">
<div class="docs-head">
<h2>Documentation</h2>
<span>Every example on these pages is run against the installed package before it is published.</span>
</div>
<div class="map">
<div>
<a class="map-kicker" href="get-started/">Get started</a>
<a href="get-started/install/">Install</a>
<a href="get-started/five-minutes/">Five minutes</a>
<a href="get-started/python/">From Python</a>
<a href="get-started/docker/">Docker and deploy</a>
</div>
<div>
<a class="map-kicker" href="guides/">Guides</a>
<a href="guides/find-and-mask/">Find and mask</a>
<a href="guides/find-by-another-name/">Find organisations by another name</a>
<a href="guides/keep-and-replay/">Keep and replay a decision</a>
<a href="guides/documents-to-decision/">Resolve documents</a>
<a href="guides/mcp-server/">Let an agent call arche</a>
<a href="guides/serve-over-http/">Serve over HTTP</a>
</div>
<div>
<a class="map-kicker" href="how-it-works/">How it works</a>
<a href="how-it-works/improving-a-match/">How arche improves a match</a>
<a href="how-it-works/the-decision/">The decision</a>
<a href="how-it-works/evidence/">Evidence, gates and distinctiveness</a>
<a href="how-it-works/backends/">Backends: arche, Splink, auto</a>
<a href="how-it-works/jurisdictions/">Jurisdictions and statutes</a>
<a href="how-it-works/attestation/">Attested answers</a>
<a href="how-it-works/linking-sensitive-records/">Linking sensitive records</a>
</div>
<div>
<a class="map-kicker" href="reference/">Reference</a>
<a href="reference/python-api/">Python API</a>
<a href="reference/cli/">Command line</a>
<a href="reference/http-api/">HTTP API</a>
<a href="reference/mcp-tools/">MCP tools</a>
<a href="reference/benchmarks/">Benchmarks</a>
<a href="reference/compared/">arche and other tools</a>
<a class="map-kicker map-kicker--second" href="writing/">Writing</a>
<a href="writing/what-a-name-list-is-worth/">What a name list is worth</a>
<a href="writing/similar-is-not-the-same/">Similar is not the same</a>
</div>
</div>
</section>

<p class="meta">Splink is the better matcher and arche uses it: on Febrl 4, on Splink's own 50k historical set and on a Nigerian school register, Splink wins, and <code>backend="auto"</code> hands it the scoring above a thousand records. arche is what sits around the score: the evidence, the gate, the id, the receipt. The <a href="reference/benchmarks/">benchmarks</a> include the runs where arche loses. arche is pre-1.0; do not make production decisions about personal data with it without your own privacy, security, legal and accuracy review.</p>
