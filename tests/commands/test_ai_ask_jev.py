"""`devops ai ask-jev` asks TypeSafe Jev one question and prints the typed answer (#4306).

The gateway is the HTTP fake and the key of the gateway is in the keyring fake. The live check
waits for the fix of the route `POST /v1/systemone` on the gateway (#4289): these tests prove the
command against the wire shape of the System One endpoint.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.constants import (
    CONST_AI_JEV_ASK_MAX_INPUT_BYTES,
    CONST_AI_JEV_ASK_TIMEOUT_SECONDS,
    CONST_AI_JEV_MODEL,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring

_GATEWAY = "http://127.0.0.1:4000/v1"
_URL = "http://127.0.0.1:4000/v1/systemone"
_KEY = "gateway-secret-key"


def _reply(
    answer: dict[str, Any], input_tokens: int = 61, output_tokens: int = 3
) -> dict[str, Any]:
    """A System One reply that holds the one answer."""
    return {
        "model": CONST_AI_JEV_MODEL,
        "answers": {"answer": answer},
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
    }


@pytest.fixture
def jev(config: Callable[..., Path], keyring_store: FakeKeyring, web: WebFake) -> WebFake:
    """The gateway with a System One route, and its key in the credential store."""
    config(ai={"provider": "gateway", "gateway_url": _GATEWAY})
    keyring_store.set_password("devops-cli", "ai_api_key", _KEY)
    return web


def test_a_choice_prints_the_option_with_its_probability_and_the_tokens(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    jev.respond(
        "POST",
        _URL,
        200,
        _reply(
            {
                "type": "choice",
                "choice": "bug",
                "probabilities": {"bug": 0.91, "idea": 0.09},
                "confidence": 0.9,
            }
        ),
    )

    result = cli(
        "ai",
        "ask-jev",
        "choice",
        "Which label fits?",
        "--context",
        "The command crashes on start.",
        "--option",
        "bug=A defect",
        "--option",
        "idea=A proposal",
    )

    assert result.exit_code == 0
    assert "Answer: bug" in result.output
    assert "Probability: 0.91" in result.output
    assert "Tokens: 61 in, 3 out" in result.output
    assert "evidence, not a verdict" in result.output
    assert _KEY not in result.output


def test_the_request_holds_the_state_the_question_and_the_options(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    jev.respond(
        "POST",
        _URL,
        200,
        _reply(
            {
                "type": "choice",
                "choice": "bug",
                "probabilities": {"bug": 0.6, "idea": 0.4},
                "confidence": 0.5,
            }
        ),
    )

    cli(
        "ai",
        "ask-jev",
        "choice",
        "Which label fits?",
        "-c",
        "The command crashes.",
        "-o",
        "bug=A defect",
        "-o",
        "idea",
    )

    (sent,) = jev.recorded
    assert sent.headers["authorization"] == f"Bearer {_KEY}"
    assert sent.json["state"] == "The command crashes."
    assert sent.json["questions"]["answer"] == {
        "type": "choice",
        "instructions": {"field": "answer", "question": "Which label fits?"},
        "criteria": {"bug": "A defect", "idea": "idea"},
    }


def test_a_yes_no_question_says_yes_above_threshold_and_json_is_typed(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    jev.respond("POST", _URL, 200, _reply({"type": "noul", "noul": 0.83}))

    result = cli(
        "ai",
        "ask-jev",
        "noul",
        "Is this a docs-only change?",
        "--context",
        "Only docs/README.md changed.",
        "--json",
    )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["kind"] == "noul"
    assert payload["answer"] == "yes"
    assert payload["probability"] == pytest.approx(0.83)
    assert payload["input_tokens"] == 61
    assert payload["model"] == CONST_AI_JEV_MODEL
    (sent,) = jev.recorded
    assert sent.json["state"] == "Only docs/README.md changed."


def test_a_yes_no_question_says_no_below_threshold(cli: Callable[..., Any], jev: WebFake) -> None:
    jev.respond("POST", _URL, 200, _reply({"type": "noul", "noul": 0.2}))

    result = cli(
        "ai",
        "ask-jev",
        "noul",
        "Is it safe?",
        "--context",
        "Checks failed on security gate.",
        "--yes",
        "Safe",
        "--no",
        "Unsafe",
    )

    assert "Answer: no" in result.output
    assert jev.recorded[0].json["questions"]["answer"]["criteria"] == {
        "true": "Safe",
        "false": "Unsafe",
    }


def test_a_score_prints_the_score_and_the_confidence(cli: Callable[..., Any], jev: WebFake) -> None:
    jev.respond(
        "POST",
        _URL,
        200,
        _reply(
            {
                "type": "score",
                "score": 1.7,
                "probabilities": {"0": 0.0, "1": 0.3, "2": 0.7},
                "confidence": 0.8,
            }
        ),
    )

    result = cli(
        "ai",
        "ask-jev",
        "score",
        "How complex is the task?",
        "-c",
        "Touches 3 files and updates CI.",
        "-l",
        "Trivial",
        "-l",
        "Normal",
        "-l",
        "Hard",
    )

    assert result.exit_code == 0
    assert "Score: 1.70" in result.output
    assert "Confidence: 0.80" in result.output


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        (("noul", "   ", "-c", "Some evidence."), "The question is empty"),
        (("noul", "Is it safe?", "-c", "   "), "The context is empty"),
        (("choice", "Which?", "-c", "ctx", "-o", "only"), "from 2 to 32 options"),
        (("choice", "Which?", "-c", "ctx", "-o", "a", "-o", "a"), "same label"),
        (("choice", "Which?", "-c", "ctx", "-o", "=x", "-o", "b"), "has no label"),
        (("score", "How?", "-c", "ctx", "-l", "one"), "from 2 to 10 levels"),
        (
            ("noul", "Is it?", "-c", "ctx", "-o", "a=b"),
            "--option does not belong to a noul question",
        ),
        (
            ("choice", "Which?", "-c", "ctx", "-o", "a", "-o", "b", "--yes", "x"),
            "--yes does not belong",
        ),
        (("noul", "Is it?", "-c", "🚀" * ((CONST_AI_JEV_ASK_MAX_INPUT_BYTES // 4) + 1)), "bytes"),
        (("noul", "Does token ghp_" + "a" * 36 + " work?", "-c", "ctx"), "holds a secret"),
    ],
)
def test_a_refused_input_exits_non_zero_with_the_reason_and_sends_nothing(
    cli: Callable[..., Any], jev: WebFake, args: tuple[str, ...], reason: str
) -> None:
    result = cli("ai", "ask-jev", *args)

    assert result.exit_code != 0
    assert reason in result.output
    assert "ghp_" not in result.output
    assert jev.recorded == []


def test_an_unknown_kind_is_refused(cli: Callable[..., Any], jev: WebFake) -> None:
    result = cli("ai", "ask-jev", "poem", "Write one.", "-c", "ctx")

    assert result.exit_code != 0
    assert jev.recorded == []


def test_a_gateway_failure_exits_non_zero_without_the_key(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    jev.respond("POST", _URL, 404, {"error": "not found"})

    result = cli("ai", "ask-jev", "noul", "Is it?", "-c", "ctx")

    assert result.exit_code != 0
    assert "did not answer" in result.output
    assert _KEY not in result.output


def test_a_gateway_rate_limit_names_the_request_limit(
    cli: Callable[..., Any], jev: WebFake, clock: ClockFake
) -> None:
    """The gateway answered HTTP 429, so the error does not say that it did not answer (#11229)."""
    jev.respond("POST", _URL, 429, {"error": {"message": "Rate limit exceeded"}})

    result = cli("ai", "ask-jev", "noul", "Is it?", "-c", "ctx")

    output = " ".join(result.output.split())
    assert (
        result.exit_code != 0,
        "answered HTTP 429: the request limit is reached" in output,
        "did not answer" in output,
    ) == (True, True, False)


def test_a_lost_connection_exits_non_zero(
    cli: Callable[..., Any], jev: WebFake, clock: ClockFake
) -> None:
    jev.fail(_URL, httpx2.ConnectError("Connection refused"))

    result = cli("ai", "ask-jev", "noul", "Is it?", "-c", "ctx")

    assert result.exit_code != 0
    assert "did not answer" in result.output


def test_an_answer_that_does_not_match_its_question_is_refused(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    jev.respond(
        "POST",
        _URL,
        200,
        _reply(
            {
                "type": "choice",
                "choice": "other",
                "probabilities": {"other": 1.0},
                "confidence": 1.0,
            }
        ),
    )

    result = cli("ai", "ask-jev", "noul", "Is it?", "-c", "ctx")

    assert result.exit_code != 0
    assert "cannot be read" in result.output


def test_a_dry_run_sends_nothing_and_prints_the_request(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    result = cli(
        "ai",
        "ask-jev",
        "choice",
        "Which?",
        "-c",
        "Some evidence.",
        "-o",
        "a=First",
        "-o",
        "b=Second",
        "--dry-run",
    )

    assert result.exit_code == 0
    assert "POST http://127.0.0.1:4000/v1/systemone" in result.output
    assert "<ai.api_key>" in result.output
    assert '"instructions": "Which?"' in result.output or "Which?" in result.output
    assert _KEY not in result.output
    assert jev.recorded == []


def test_a_dry_run_refuses_the_input_that_a_real_run_refuses(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    result = cli("ai", "ask-jev", "choice", "Which?", "-c", "ctx", "-o", "only", "--dry-run")

    assert result.exit_code != 0
    assert "from 2 to 32 options" in result.output


def test_missing_context_is_refused_with_exit_code_2(cli: Callable[..., Any], jev: WebFake) -> None:
    """Omitting `--context` exits with code 2 and sends no request (#5284)."""
    result = cli("ai", "ask-jev", "noul", "Does this change touch only documents?")

    assert result.exit_code == 2
    assert jev.recorded == []


@pytest.mark.parametrize(
    ("prob", "expected_answer"),
    [
        (0.55, "unsure"),
        (0.30, "unsure"),
        (0.70, "unsure"),
        (0.75, "yes"),
        (0.25, "no"),
    ],
)
def test_noul_middle_band_prints_unsure(
    cli: Callable[..., Any], jev: WebFake, prob: float, expected_answer: str
) -> None:
    """Probabilities in [0.30, 0.70] print `unsure`; >0.70 prints `yes`; <0.30 prints `no` (#5284)."""
    jev.respond("POST", _URL, 200, _reply({"type": "noul", "noul": prob}))

    result = cli("ai", "ask-jev", "noul", "Is it safe?", "--context", "Patch summary.")

    assert result.exit_code == 0
    assert f"Answer: {expected_answer}" in result.output
    assert f"Probability: {prob:.2f}" in result.output


def test_multiple_noul_questions_share_one_request_in_order(
    cli: Callable[..., Any], jev: WebFake
) -> None:
    """Multiple `noul` questions go in one request and print ordered answers (#5284)."""
    jev.respond(
        "POST",
        _URL,
        200,
        {
            "model": CONST_AI_JEV_MODEL,
            "answers": {
                "answer_1": {"type": "noul", "noul": 0.85},
                "answer_2": {"type": "noul", "noul": 0.50},
            },
            "usage": {"input_tokens": 40, "output_tokens": 4},
        },
    )

    result = cli("ai", "ask-jev", "noul", "Q1?", "Q2?", "--context", "Evidence text")

    assert result.exit_code == 0
    assert len(jev.recorded) == 1
    assert list(jev.recorded[0].json["questions"]) == ["answer_1", "answer_2"]
    first = result.output.index("Answer: yes")
    second = result.output.index("Answer: unsure")
    assert first < second

    json_res = cli("ai", "ask-jev", "noul", "Q1?", "Q2?", "--context", "Evidence text", "--json")
    assert json_res.exit_code == 0
    payload = json.loads(json_res.output)
    assert [item["answer"] for item in payload] == ["yes", "unsure"]


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("choice", ("-o", "a=First", "-o", "b=Second")),
        ("score", ("-l", "Low", "-l", "High")),
    ],
)
def test_choice_and_score_refuse_multiple_questions(
    cli: Callable[..., Any], jev: WebFake, kind: str, extra: tuple[str, ...]
) -> None:
    """`choice` and `score` accept only one question (#5284)."""
    result = cli("ai", "ask-jev", kind, "Q1?", "Q2?", "--context", "ctx", *extra)

    assert result.exit_code == 2
    assert jev.recorded == []


def test_ask_jev_sets_short_timeout_in_model_settings(
    monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path], keyring_store: FakeKeyring
) -> None:
    """`ask_jev` builds the Jev model and runs `Agent` with the 10 s timeout (#5284, #5282)."""
    from pydantic_ai.models.decision import DecisionResponse, NoulAnswer
    from pydantic_ai.usage import RequestUsage

    from devops_cli.ai import jev_ask
    from devops_cli.ai.jev_ask import JevAskKind, ask_jev

    config(ai={"provider": "gateway", "gateway_url": _GATEWAY})
    keyring_store.set_password("devops-cli", "ai_api_key", _KEY)
    seen: dict[str, Any] = {}
    orig_create = jev_ask.create_jev_model

    def spy_create(*, settings: Any = None, timeout: float | None = None) -> Any:
        model = orig_create(settings=settings, timeout=timeout)
        seen["model_settings"] = dict(getattr(model, "settings", None) or {})

        async def fake_decide(_request: Any, model_settings: Any) -> DecisionResponse:
            seen["call_settings"] = dict(model_settings or {})
            return DecisionResponse(
                answers={"answer": NoulAnswer(noul=0.9)},
                usage=RequestUsage(input_tokens=5, output_tokens=1),
                model_name=CONST_AI_JEV_MODEL,
            )

        monkeypatch.setattr(model, "decide", fake_decide)
        return model

    monkeypatch.setattr(jev_ask, "create_jev_model", spy_create)
    ans = ask_jev(JevAskKind.NOUL, "Is it safe?", context="Patch diff")

    assert ans.answer == "yes"
    assert seen["model_settings"]["timeout"] == CONST_AI_JEV_ASK_TIMEOUT_SECONDS
    assert seen["call_settings"]["timeout"] == CONST_AI_JEV_ASK_TIMEOUT_SECONDS


def test_help_states_required_context_and_multiple_noul_questions(
    cli: Callable[..., Any],
) -> None:
    """`devops ai ask-jev --help` notes required `--context` and multiple `noul` questions (#5284)."""
    result = cli("ai", "ask-jev", "--help")

    assert result.exit_code == 0
    assert "--context" in result.output
    assert "required" in result.output.lower()
    assert "noul" in result.output.lower()
