"""transformers 4.57.x mistakes any recently saved tokenizer for Mistral's; arche says no fix."""

import pytest
import transformers
from arche.retrieval._encoder import _tokenizer_kwargs


@pytest.mark.parametrize("version, expected", [
    ("4.57.6", {"fix_mistral_regex": False}),
    ("4.57.2", {"fix_mistral_regex": False}),
    ("4.57.1", {}),
    ("4.46.0", {}),
    ("5.0.0", {}),
    ("5.1.0.dev0", {}),
])
def test_the_flag_is_passed_only_where_the_false_warning_fires(monkeypatch, version, expected):
    monkeypatch.setattr(transformers, "__version__", version)
    assert _tokenizer_kwargs() == expected
