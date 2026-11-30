# arche.attest

An attestation is a signature over one answer: the tool called, a hash of the inputs, a hash of the response, who asked, and every decision id the response carried.

```python
from arche.attest import attest, verify_attestation
from arche.sign import generate_keypair

kp = generate_keypair()
envelope = attest("compare_records", {"a": 1}, {"matches": []}, keypair=kp)
print(verify_attestation(envelope, public_key=kp.public_key).valid)
```

```text
True
```

::: arche.attest
    options:
      show_root_heading: false
      members: [attest, verify_attestation, AttestationCheck, signing_key, decision_ids_in]
