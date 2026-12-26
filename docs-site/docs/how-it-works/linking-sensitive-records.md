# Linking sensitive records without pooling them

By the end of this page you know the ways organisations recognise the same person across their registers, what each one shares and where it breaks, which one arche takes, and what is not built yet.

An identity authority, a civil registry, a health insurer and a social protection programme each hold records about overlapping people. They often need to know whether a record in one register is the same person as a record in another. The question is how to answer that without creating a single database of everyone, which is one breach away from exposing everyone.

## Five ways to link, and what each shares

| Approach | What leaves each organisation | Where it is strong | Where it breaks |
|---|---|---|---|
| **Pool everything** | All records, to one place | Finds the most links | One breach exposes everyone; hard to square with purpose limits in data protection law |
| **One number everywhere** | The national ID number | Simple and exact | Fails for everyone without the number or with a typo in it, and makes every register joinable by anyone who holds the number |
| **Sector numbers** | A different number per sector, derived from the national one | Sectors cannot join each other's data without the issuer | The issuer takes part in every link; the same gaps as one number for people who have none |
| **Coded names and dates** | Scrambled names and birth dates, matched by a third party | No plain names leave | Exact codes miss spelling differences; codes that tolerate them can be attacked to recover names |
| **Match inside, share only the decision** | "Same", "different" or "unsure" for one request, with a record of who asked and why | Records never leave; "unsure" goes to a person; every link can be traced | Each organisation runs the matcher itself, and the organisations must agree how requests are made and answered |

**arche takes the last approach.** It runs where the records are, on the organisation's own machines, and answers one request at a time with a decision and a receipt.

It does not do the fourth. The methods in *Linking Sensitive Data* (Christen, Ranbaduge and Schnell, Springer, 2020) let a third party match coded records, and they are the right reading if that is the route you need; arche has not built them.

## How it looks

The health insurer holds its register. A request arrives from the social protection programme: is this person one of yours? The insurer runs arche on its own machine and sends back the decision, signed, and nothing else.

```python
import arche
from arche.attest import attest, verify_attestation
from arche.sign import generate_keypair

# The insurer's own records. They never leave its machines.
register = [
    {"id": "hi-1042", "name": "Amina Bello Yusuf", "date_of_birth": "1986-03-14", "phone": "0803 000 0412"},
    {"id": "hi-2210", "name": "Amina Yusuf", "date_of_birth": "1991-11-02", "phone": "0805 000 0981"},
]

# The request, as the asking agency holds the person.
request = {"name": "Aminat Bello-Yusuf", "date_of_birth": "1986-03-14", "phone": "0803 000 0412"}

found = arche.find(request, register, entity="person")
answer = {"verdict": found["verdict"],
          "decision_id": found["match"]["decision_id"] if found["verdict"] == "found" else None}
print(answer["verdict"])

# The answer goes back signed: the verdict and a decision id, no name, date or number.
key = generate_keypair()
envelope = attest("find", request, answer, keypair=key, caller="social-protection:case-7731")
print(sorted(envelope))
print(verify_attestation(envelope, inputs=request, response=answer, public_key=key.did_key).ok)
```

```text
found
['caller', 'decision_ids', 'engine', 'inputs_sha256', 'issued_at', 'jws', 'response_sha256', 'schema', 'signer', 'tool']
True
```

`find` answers `found`, `ambiguous` or `not_found`. `ambiguous` is not a match: two of the insurer's people fit the request about equally well, and a person should look. The envelope names who asked (`caller`), carries the decision id, and can be checked by anyone who holds the insurer's public key. See [attested answers](attestation.md).

## What stays on your machines

- **The records.** Matching, masking and the decision record all run locally. The base install needs no network.
- **The models.** The personal-data model (GLiNER2-PII) runs locally. When you add a language model to judge whose a detail is (`judge=`) or to settle unclear matches (`ask=`), an Ollama on the same machine keeps the text at home; any other provider is sent it. Each result records which model ran and whether it was local.
- **The keys.** The token key (`salt=`) and the signing key are yours. A token is a keyed hash: two masked copies made with the same key can be joined on their tokens, exactly, without either holding the value.

## What to be careful about

- **An answer is information.** "Found" tells the asker the person is in your register. That is why each request should name its purpose and be recorded.
- **A fingerprint can be guessed.** The envelope carries a hash of the request, not the request. Someone holding a list of candidate records can hash each and find the match, so treat the envelope as personal data.
- **Tokens join exactly.** Two spellings of a name give two tokens. Use tokens for identifiers that are written the same way (numbers), and matching for names.
- **The law is yours to apply.** arche applies a policy pack for each country's data law and cites the section; the packs are written and checked by us, and some are early drafts. Whether a particular link is lawful is for the organisations and their regulator.

## Not built yet

- **The exchange between organisations.** A standard way to make a request, check that the asker may ask, answer it and keep the record on both sides. Today each organisation calls arche itself and sends the signed answer by its own means.
- **Undoing a link someone has acted on.** The decision record lets you find and reverse a link inside your own records; telling the other organisation, and the person affected, is up to you.
- **Coded matching by a third party**, as above, by choice.
