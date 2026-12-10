# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""A hashed name-pair index: it confirms that two names belong to one person, and
never says what either is.

Some links between names are knowledge, not similarity: no comparator can see that
"Burna Boy" is "Damini Ebunoluwa Ogulu". The knowledge is public (Wikidata,
MusicBrainz), but a table of living people's legal names is personal data, and a
package on PyPI cannot be recalled. So arche ships the links as pairs of keyed
hashes of normalised names. Given both names, it finds the link. Given one name,
it yields opaque hashes, not the other name.

What it does not protect against, said plainly: someone holding a stage name and
a list of guesses can test the guesses one by one. The key is published with the
package, so it is a salt, not a secret.

Names are hashed in the forms people write them: whole, first and last name only,
and two-word names in either order.
"""

from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import struct
from collections import defaultdict
from collections.abc import Iterable
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from arche.identity._base import normalise_name

_KEY = bytes.fromhex("5eaf4be981a9773b80144aa5122090bbcedcad5f9defa95c836089504b9c611f")
_PAIR = struct.Struct("<QQ")
SCHEMA = "arche.hashed_names.v1"


def name_forms(name: Any) -> list[str]:
    """The normalised forms a name is hashed under.

    >>> name_forms("Damini Ebunoluwa Ogulu")
    ['damini ebunoluwa ogulu', 'damini ogulu']
    >>> name_forms("Ayra Starr")
    ['ayra starr', 'starr ayra']
    """
    full = normalise_name(name)
    if not full:
        return []
    words = full.split()
    forms = [full]
    if len(words) >= 3:
        forms.append(f"{words[0]} {words[-1]}")
    elif len(words) == 2:
        forms.append(f"{words[1]} {words[0]}")
    return forms


def hash_form(form: str) -> int:
    digest = hmac.new(_KEY, form.encode("utf-8"), hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "little")


def hashes_of(name: Any) -> set[int]:
    return {hash_form(f) for f in name_forms(name)}


class HashedNames:
    """Linked name pairs, as hashes. ``links(a, b)`` and ``partners_of(name)``.

    >>> index = HashedNames.from_pairs([("Burna Boy", "Damini Ebunoluwa Ogulu")], source="example")
    >>> index.links("burna boy", "Damini Ogulu"), index.links("Burna Boy", "Wizkid")
    (True, False)
    """

    def __init__(self, pairs: Iterable[tuple[int, int]], *, source: str = "",
                 manifest: dict[str, Any] | None = None) -> None:
        self._pairs = sorted({(min(a, b), max(a, b)) for a, b in pairs if a != b})
        self.source = source
        self.manifest = dict(manifest or {})
        self._partners: dict[int, set[int]] = defaultdict(set)
        for a, b in self._pairs:
            self._partners[a].add(b)
            self._partners[b].add(a)

    @classmethod
    def from_pairs(cls, named_pairs: Iterable[tuple[str, str]], *, source: str = "",
                   manifest: dict[str, Any] | None = None) -> HashedNames:
        """Build from plain name pairs; the names are dropped once hashed."""
        out = []
        for a, b in named_pairs:
            ha, hb = hashes_of(a), hashes_of(b)
            out += [(x, y) for x in ha for y in hb]
        return cls(out, source=source, manifest=manifest)

    def links(self, name_a: Any, name_b: Any) -> bool:
        hb = hashes_of(name_b)
        return any(self._partners.get(h, set()) & hb for h in hashes_of(name_a))

    def partners_of(self, name: Any) -> set[int]:
        return set().union(*(self._partners.get(h, set()) for h in hashes_of(name))) \
            if name else set()

    def to_bytes(self) -> bytes:
        header = json.dumps({"schema": SCHEMA, "source": self.source, "pairs": len(self._pairs),
                             **self.manifest}, sort_keys=True).encode() + b"\n"
        body = b"".join(_PAIR.pack(a, b) for a, b in self._pairs)
        return gzip.compress(header + body, mtime=0)

    def write(self, path: str | Path) -> None:
        Path(path).write_bytes(self.to_bytes())

    @classmethod
    def read(cls, path: str | Path) -> HashedNames:
        return cls._from_bytes(Path(path).read_bytes())

    @classmethod
    def _from_bytes(cls, blob: bytes) -> HashedNames:
        raw = gzip.decompress(blob)
        head, body = raw.split(b"\n", 1)
        meta = json.loads(head)
        if meta.get("schema") != SCHEMA:
            raise ValueError(f"not a hashed name index: schema {meta.get('schema')!r}")
        pairs = [_PAIR.unpack_from(body, i) for i in range(0, len(body), _PAIR.size)]
        source = meta.pop("source", "")
        return cls(pairs, source=source, manifest=meta)

    def pin(self) -> str:
        return "hnames@sha256:" + hashlib.sha256(self.to_bytes()).hexdigest()

    def __len__(self) -> int:
        return len(self._pairs)


@cache
def bundled_artists() -> HashedNames:
    """The shipped artist index: stage names linked to legal names (Wikidata, checked rows only).

    See ``_data/artists_hashed_v1.json`` beside it for what was included and why.
    """
    blob = resources.files("arche.identity").joinpath("_data/artists_hashed_v1.hnames").read_bytes()
    return HashedNames._from_bytes(blob)
