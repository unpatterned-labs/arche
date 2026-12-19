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

"""LLM provider dispatch -- thin wrappers around provider SDKs.

Each provider implements one function: send a list of messages, get a
string back.  No agents, no chains, no tools.  A completion call.

Design decisions:
    - No framework dependency.  We call ``openai.OpenAI()`` and
      ``anthropic.Anthropic()`` directly.
    - Ollama uses stdlib ``urllib`` -- zero extra dependencies.
    - LiteLLM is the escape hatch for 100+ providers.
    - JSON mode is requested from every provider for structured output.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import LLMConfig

_log = logging.getLogger("arche.llm")


def complete(config: LLMConfig, messages: list[dict[str, str]], *, array: bool = False) -> str:
    """Send a chat completion request to the configured LLM provider.

    Returns the assistant's response text.  Raises on API errors.
    This is the only function that touches provider SDKs.

    Parameters
    ----------
    config:
        Provider configuration (model, API key, etc.).
    messages:
        Chat messages in OpenAI format (list of ``{"role": ..., "content": ...}``).
    array:
        The messages ask for a JSON array. Ollama's plain JSON mode stops after
        one object, so a list of places or times would lose all but its first.

    Returns
    -------
    str
        The assistant's response text.

    Raises
    ------
    RuntimeError
        If the provider SDK is not installed or the API call fails.
    """
    if config.provider == "openai":
        return _complete_openai(config, messages)
    elif config.provider == "anthropic":
        return _complete_anthropic(config, messages)
    elif config.provider == "ollama":
        return _complete_ollama(config, messages, array)
    elif config.provider == "litellm":
        return _complete_litellm(config, messages)
    else:
        raise ValueError(f"Unknown provider: {config.provider!r}")


def _complete_openai(config: LLMConfig, messages: list[dict[str, str]]) -> str:
    """OpenAI / Azure OpenAI completion."""
    try:
        import openai  # lazy import
    except ImportError as err:
        raise RuntimeError(
            "openai package not installed. Install with: pip install arche-core[llm]"
        ) from err

    client = openai.OpenAI(
        api_key=config.api_key,  # None = uses OPENAI_API_KEY env var
        base_url=config.base_url,
        timeout=config.timeout,
    )
    response = client.chat.completions.create(
        model=config.model,
        messages=messages,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        response_format={"type": "json_object"},
        **_seed(config),
        **config.extra,
    )
    return response.choices[0].message.content


def _complete_anthropic(config: LLMConfig, messages: list[dict[str, str]]) -> str:
    """Anthropic Claude completion."""
    try:
        import anthropic  # lazy import
    except ImportError as err:
        raise RuntimeError(
            "anthropic package not installed. Install with: pip install arche-core[llm]"
        ) from err

    client = anthropic.Anthropic(
        api_key=config.api_key,  # None = uses ANTHROPIC_API_KEY env var
        timeout=config.timeout,
    )
    # No temperature: the Messages API refuses sampling settings.
    # Anthropic uses system as a separate param
    system_msg = ""
    chat_messages = []
    for m in messages:
        if m["role"] == "system":
            system_msg = m["content"]
        else:
            chat_messages.append(m)

    response = client.messages.create(
        model=config.model,
        system=system_msg,
        messages=chat_messages,
        max_tokens=config.max_tokens,
        **config.extra,
    )
    # A thinking model's first block is its thinking, so take the text blocks.
    return "".join(b.text for b in response.content if getattr(b, "type", "text") == "text")


def _unwrap_list(value: object) -> object:
    """A JSON array from a model asked for one, as JSON-object modes return it.

    JSON mode in OpenAI, LiteLLM and Ollama makes a model answer with an object,
    so a prompt that asks for an array often gets ``{"times": [...]}``. One
    proposal on its own (an object with ``"text"``) becomes a list of one.

    >>> _unwrap_list({"times": [{"text": "5pm"}]})
    [{'text': '5pm'}]
    >>> _unwrap_list({"text": "5pm"})
    [{'text': '5pm'}]
    >>> _unwrap_list({})
    []
    """
    if not isinstance(value, dict):
        return value
    if "text" in value:
        return [value]
    lists = [v for v in value.values() if isinstance(v, list)]
    if len(value) == 1 and len(lists) == 1:
        return lists[0]
    if not value:
        return []
    return [value]


def _seed(config: LLMConfig) -> dict[str, int]:
    return {} if config.seed is None else {"seed": config.seed}


def ollama_base_url(config: LLMConfig) -> str:
    """Where to reach Ollama: ``base_url``, else ``OLLAMA_HOST``, else localhost.

    ``OLLAMA_HOST`` is the variable Ollama's own client reads. It may be a bare
    ``host:port``, and a server bound to ``0.0.0.0`` is reached on 127.0.0.1.

    >>> from arche.llm import LLMConfig
    >>> ollama_base_url(LLMConfig(provider="ollama", base_url="http://gpu-box:11434/"))
    'http://gpu-box:11434'
    """
    import os

    raw = config.base_url or os.environ.get("OLLAMA_HOST") or "http://localhost:11434"
    raw = raw.strip().rstrip("/")
    if "://" not in raw:
        raw = "http://" + raw
    scheme, rest = raw.split("://", 1)
    host, sep, port = rest.partition(":")
    if host in ("0.0.0.0", ""):
        host = "127.0.0.1"
    if not sep and scheme == "http" and "/" not in rest:
        port, sep = "11434", ":"  # Ollama's port; https behind a proxy keeps 443
    return f"{scheme}://{host}{sep}{port}"


def _ollama_payload(config: LLMConfig, messages: list[dict[str, str]],
                    array: bool = False) -> dict:
    extra = dict(config.extra)
    options = {"temperature": config.temperature, "num_predict": config.max_tokens}
    options.update(_seed(config))
    options.update(extra.pop("options", {}) or {})
    payload = {
        "model": config.model,
        "messages": messages,
        "stream": False,
        "format": {"type": "array", "items": {"type": "object"}} if array else "json",
        "options": options,
    }
    payload.update(extra)
    return payload


def _complete_ollama(config: LLMConfig, messages: list[dict[str, str]],
                     array: bool = False) -> str:
    """Ollama local model completion.  No extra dependencies -- uses urllib."""
    return _post_ollama(config, _ollama_payload(config, messages, array))["message"]["content"]


def letter_odds(config: LLMConfig, messages: list[dict[str, str]],
                letters: tuple[str, str] = ("A", "B")) -> float | None:
    """Log odds of the first letter over the second, for a question answered with one letter.

    How sure a local model is, read from the probability it gave each letter rather than from
    what it says about itself. Ollama only. ``None`` when the model gave neither letter any weight.
    """
    if config.provider != "ollama":
        raise ValueError("letter_odds needs provider='ollama'")
    payload = _ollama_payload(config, messages)
    payload.pop("format", None)  # a letter, not JSON
    payload.update(logprobs=True, top_logprobs=20)
    payload["options"]["num_predict"] = 1
    data = _post_ollama(config, payload)
    if "logprobs" not in data:
        raise RuntimeError("this Ollama does not return token probabilities (logprobs); "
                           "update Ollama to a version that does")
    top = {t["token"]: t["logprob"] for x in (data["logprobs"] or [])[:1]
           for t in x.get("top_logprobs") or []}
    first, second = letters
    if first not in top and second not in top:
        return None
    return top.get(first, -30.0) - top.get(second, -30.0)


def _post_ollama(config: LLMConfig, payload: dict) -> dict:
    import urllib.request

    url = f"{ollama_base_url(config)}/api/chat"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=config.timeout) as resp:
            return json.loads(resp.read())
    except Exception as exc:
        raise RuntimeError(
            f"Ollama request failed ({url}): {exc}. "
            "Ensure Ollama is running: https://ollama.com"
        ) from exc


def _complete_litellm(config: LLMConfig, messages: list[dict[str, str]]) -> str:
    """LiteLLM -- 100+ providers through one interface."""
    try:
        import litellm  # lazy import
    except ImportError as err:
        raise RuntimeError(
            "litellm package not installed. Install with: pip install arche-core[litellm]"
        ) from err

    response = litellm.completion(
        model=config.model,
        messages=messages,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        api_key=config.api_key,
        api_base=config.base_url,
        timeout=config.timeout,
        response_format={"type": "json_object"},
        **_seed(config),
        **config.extra,
    )
    return response.choices[0].message.content
