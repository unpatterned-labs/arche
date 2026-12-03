# arche.sign

Ed25519 keys, `did:key` identifiers, JWS signatures, and signed documents. arche never stores a key. The walkthrough is [Attested answers](../../how-it-works/attestation.md).

```python
from arche.sign import generate_keypair, sign, verify

kp = generate_keypair()
token = sign({"decision": "match"}, kp.private_key, kid=kp.did_key)
print(verify(token, public_key=kp.public_key).valid)
```

```text
True
```

::: arche.sign
    options:
      show_root_heading: false
      members:
        - generate_keypair
        - Keypair
        - load_private_key_pem
        - load_public_key
        - encode_did_key
        - decode_did_key
        - export_private_pem
        - export_public_pem
        - save_private_key
        - sign
        - verify
        - VerificationResult
        - SignatureVerificationError
        - document_hash
        - ArcheSignedDocument
        - SignWorkflow
        - VerifyExtractWorkflow
        - VerifyExtractResult
