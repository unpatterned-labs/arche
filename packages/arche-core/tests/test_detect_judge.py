# Copyright 2026 unpatterned.org
# SPDX-License-Identifier: Apache-2.0

"""``judge=``: a language model says whose a detail is; arche and the pack do the rest.

No test here reaches a real model. A scripted callable stands in for one, and a small HTTP server
stands in for Ollama.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from arche import deidentify, detect_pii
from arche.detect.judge import PERSONAL_NUMBER, _chunks, _object, describe
from arche.ledger import Ledger
from arche.llm import LLMConfig

WARD = "Call the ward on 0803 555 0177 before noon."


def script(details=(), **lists):
    """A judge that answers by the detail's words: ``{"0803 ...": ("organisation", True)}``."""
    calls = []

    def judge(messages):
        calls.append(messages)
        rows = []
        for line in messages[1]["content"].split("Details:\n")[1].splitlines():
            n, _, rest = line.partition(". ")
            for words, (whose, sure) in dict(details).items():
                if rest.startswith(repr(words)):
                    rows.append({"n": int(n), "whose": whose, "sure": sure})
        return json.dumps({"details": rows, "people": [], "homes": [], "numbers": [], **lists})

    judge.calls = calls
    return judge


def mask(text, judge=None, jurisdiction="NG", **kw):
    return deidentify(text, jurisdiction, backend="basic", judge=judge, **kw)


class TestOff:
    def test_no_judge_changes_nothing_and_pins_nothing(self):
        plain = mask(WARD)
        assert "judge" not in plain.pins and plain.judged == ()
        assert "0803 555 0177" not in plain.text


class TestLeaveInClear:
    def test_a_ward_phone_is_left(self):
        safe = mask(WARD, script({"0803 555 0177": ("organisation", True)}))
        assert safe.text == WARD
        assert safe.judged == ({"start": 17, "end": 30, "was": "PII-3-PHONE",
                                "now": "PII-3-ORG_CONTACT", "odds": None},)

    @pytest.mark.parametrize("answer", [("organisation", False), ("person", True), ("maybe", True),
                                        ("organisation", "true")])
    def test_anything_short_of_sure_stays_masked(self, answer):
        safe = mask(WARD, script({"0803 555 0177": answer}))
        assert "0803 555 0177" not in safe.text and safe.judged == ()

    @pytest.mark.parametrize("raw", ["", "I cannot help with that.", "[1, 2]", '{"details": 4}',
                                     '{"details": [{"n": [1]', '{"details": [null]}'])
    def test_an_answer_that_cannot_be_read_changes_nothing(self, raw):
        safe = mask(WARD, lambda messages: raw)
        assert safe.text == mask(WARD).text
        assert safe.pins["judge"]["unanswered"] == 1

    def test_hipaa_never_leaves_more_in_clear(self):
        text = "Call the ward on 212-555-0177 before noon."
        judge = script({"212-555-0177": ("organisation", True)})
        assert "0177" not in mask(text, None, "US", statute="HIPAA-SAFE-HARBOR").text
        safe = mask(text, judge, "US", statute="HIPAA-SAFE-HARBOR")
        assert "0177" not in safe.text

    def test_health_facts_and_cards_are_not_asked_about(self):
        judge = script()
        mask("Ngozi Eze is diabetic. Card 4111 1111 1111 1111.", judge)
        listed = judge.calls[0][1]["content"].split("Details:\n")[1]
        assert "4111" not in listed.split(" in ")[0] and "'diabetic'" not in listed


class TestAdd:
    def test_a_name_and_a_home_arche_missed(self):
        text = "Zylo says come to the third gate past the kiosk."
        judge = script(people=["Zylo"], homes=["the third gate past the kiosk"])
        safe = mask(text, judge)
        assert "Zylo" not in safe.text and "gate" not in safe.text
        assert {d.category for d in safe.detections} >= {"PII-1-NAME", "PII-4-ADDRESS"}

    def test_words_that_are_not_in_the_text_are_ignored(self):
        assert mask("Nothing here.", script(people=["Ada Obi", "", 7, None])).judged == ()

    def test_part_of_a_word_is_not_a_match(self):
        assert mask("Adapter cable", script(people=["Ada"])).text == "Adapter cable"

    def test_a_number_of_unknown_kind_is_masked_by_default(self):
        safe = mask("Her scheme no is QX 55 771 902.", script(numbers=["55 771 902"]))
        assert "771" not in safe.text
        assert PERSONAL_NUMBER in {d.category for d in safe.detections}
        assert "national_id" not in safe.record()


class TestRecord:
    def test_pins_name_the_model_and_the_id_changes(self):
        judged = mask(WARD, script({"0803 555 0177": ("organisation", True)}))
        assert judged.pins["judge"]["how"] == "asked" and judged.pins["judge"]["local"] is None
        assert judged.decision_id != mask(WARD).decision_id

    def test_the_account_holds_no_value(self):
        safe = mask(WARD, script({"0803 555 0177": ("organisation", True)}))
        assert "0177" not in json.dumps([safe.pins, list(safe.judged)])

    def test_a_key_is_never_pinned(self):
        assert "sk-secret" not in json.dumps(describe(
            LLMConfig(provider="openai", model="m", api_key="sk-secret")))

    def test_the_ledger_keeps_what_changed_and_declines_to_replay(self, tmp_path):
        with Ledger(tmp_path / "l.duckdb") as ledger:
            judge = script({"0803 555 0177": ("organisation", True)})
            safe = mask(WARD, judge, store=ledger)
            decision = ledger.decision(safe.decision_id)
            assert decision.evidence["judged"][0]["now"] == "PII-3-ORG_CONTACT"
            assert "judge" in decision.call["_unreplayable"]

    @pytest.mark.parametrize("url,local", [(None, True), ("http://127.0.0.1:11434", True),
                                           ("http://gpu-box:11434", False)])
    def test_local_means_this_machine(self, url, local, monkeypatch):
        monkeypatch.delenv("OLLAMA_HOST", raising=False)
        assert describe(LLMConfig(provider="ollama", model="m", base_url=url))["local"] is local

    def test_a_wrong_judge_fails_before_any_text_is_read(self):
        with pytest.raises(TypeError, match="LLMConfig"):
            mask(WARD, 42)
        with pytest.raises(ValueError, match="provider/model"):
            mask(WARD, "qwen2.5")


class TestLongText:
    def test_chunks_cover_the_text_and_stay_in_size(self):
        text = " ".join(f"word{i}" for i in range(4000))
        pieces = _chunks(text, 3000)
        assert all(len(p) <= 3000 and text[a:a + len(p)] == p for a, p in pieces)
        covered = {i for a, p in pieces for i in range(a, a + len(p))}
        assert covered == set(range(len(text)))

    def test_one_unbroken_run_still_ends(self):
        assert _chunks("x" * 20000, 3000)[-1][0] < 20000

    def test_a_detail_far_down_is_asked_once(self):
        judge = script({"0803 555 0177": ("organisation", True)})
        text = "The road was quiet. " * 900 + WARD
        assert mask(text, judge).text.endswith(WARD)
        assert len(judge.calls) > 1

    def test_object_reads_past_prose_and_fences(self):
        assert _object('Sure:\n```json\n{"people": []}\n```') == {"people": []}


@pytest.fixture
def ollama():
    """An Ollama that says B (an office) with the odds asked for, and proposes nothing."""
    state = {"top": [{"token": "B", "logprob": -0.001}, {"token": "A", "logprob": -9.0}],
             "sent": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["sent"].append(body)
            if body.get("logprobs"):
                out = {"message": {"content": "B"}}
                if state["top"] is not None:
                    out["logprobs"] = [{"token": "B", "top_logprobs": state["top"]}]
            else:
                out = {"message": {"content": '{"people": [], "homes": []}'}}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["config"] = LLMConfig(provider="ollama", model="qwen2.5:7b-instruct",
                                base_url=f"http://127.0.0.1:{server.server_port}")
    yield state
    server.shutdown()
    server.server_close()


class TestScored:
    def test_sure_enough_is_left_in_clear(self, ollama):
        safe = mask(WARD, ollama["config"])
        assert safe.text == WARD and safe.judged[0]["odds"] == -9.0
        assert safe.pins["judge"]["how"] == "scored" and safe.pins["judge"]["local"] is True

    def test_leaning_is_not_enough(self, ollama):
        ollama["top"] = [{"token": "B", "logprob": -0.1}, {"token": "A", "logprob": -2.4}]
        assert "0177" not in mask(WARD, ollama["config"]).text

    def test_neither_letter_leaves_arche_s_decision(self, ollama):
        ollama["top"] = [{"token": "Hmm", "logprob": -0.1}]
        safe = mask(WARD, ollama["config"])
        assert "0177" not in safe.text and safe.pins["judge"]["unanswered"] == 1

    def test_one_letter_is_asked_for_without_json_mode(self, ollama):
        mask(WARD, ollama["config"])
        asked = [b for b in ollama["sent"] if b.get("logprobs")]
        assert asked and all("format" not in b and b["options"]["num_predict"] == 1 for b in asked)
        assert "[[0803 555 0177]]" in asked[0]["messages"][1]["content"]

    def test_an_old_ollama_is_named(self, ollama):
        ollama["top"] = None
        with pytest.raises(RuntimeError, match="update Ollama"):
            mask(WARD, ollama["config"])

    def test_an_ollama_that_is_not_there_raises(self):
        with pytest.raises(RuntimeError, match="Ollama"):
            mask(WARD, LLMConfig(provider="ollama", model="m", base_url="http://127.0.0.1:9",
                                 timeout=2))


def test_detect_pii_takes_a_judge_too():
    found = detect_pii(WARD, "NG", backend="basic",
                       judge=script({"0803 555 0177": ("organisation", True)}))
    assert [d.category for d in found] == ["PII-3-ORG_CONTACT"]


def test_anthropic_gets_no_temperature_and_thinking_is_skipped(monkeypatch):
    import sys
    import types

    from arche.llm.providers import complete

    sent = {}

    class Client:
        def __init__(self, **_):
            self.messages = self

        def create(self, **kw):
            sent.update(kw)
            block = types.SimpleNamespace
            return block(content=[block(type="thinking", thinking=""),
                                  block(type="text", text="{}")])

    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=Client))
    assert complete(LLMConfig(provider="anthropic", model="m"),
                    [{"role": "user", "content": "hi"}]) == "{}"
    assert "temperature" not in sent


class TestCli:
    def test_judge_needs_provider_and_model(self):
        from arche.cli import main

        with pytest.raises(SystemExit, match="PROVIDER/MODEL"):
            main(["redact", "--text", WARD, "--jurisdiction", "NG", "--judge", "qwen"])

    def test_judge_reaches_the_model(self, ollama, monkeypatch, capsys):
        from arche.cli import main

        monkeypatch.setenv("OLLAMA_HOST", ollama["config"].base_url)
        main(["redact", "--text", WARD, "--jurisdiction", "NG", "--backend", "basic",
              "--judge", "ollama/qwen2.5:7b-instruct"])
        assert WARD in capsys.readouterr().out
