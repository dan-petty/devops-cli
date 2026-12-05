"""Gateway request tags and `budget_exceeded` error mapping (#3066)."""

from __future__ import annotations

import json
import re
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic_ai.exceptions import ModelHTTPError

from devops_cli.ai.client import LLMClient
from devops_cli.ai.client.claude import _map_anthropic_errors
from devops_cli.ai.client.models import AIKeySpendLimitError, spend_limit_error
from devops_cli.ai.client.network import apply_gateway_caller_headers, gateway_caller_headers
from devops_cli.config.settings import AIConfig
from devops_cli.lang.en import ERRORS
from devops_cli.roadmap.agent_run import model_call_error
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.http import WebFake
from tests.support.llm_stream_fakes import serve_llm

GATEWAY_URL = "http://gateway.example.com:4000/v1"
BUDGET_BODY: dict[str, Any] = {
    "error": {
        "message": "Budget has been exceeded! Tag=example/repo Current cost: 1.05, Max budget: 1.0",
        "type": "budget_exceeded",
        "param": None,
        "code": "422",
    }
}


@pytest.fixture(autouse=True)
def _public_endpoints(web: WebFake) -> None:
    """The configured endpoints are example.com URLs, which resolve to a public address."""


def test_gateway_caller_headers_sends_repo_and_global_tags() -> None:
    outside = gateway_caller_headers()
    with repo_scope("Example/Repo"):
        inside = gateway_caller_headers()
        req = httpx2.Request("POST", f"{GATEWAY_URL}/chat/completions")
        apply_gateway_caller_headers(req)
        inside_header = req.headers.get("x-litellm-tags")
    apply_gateway_caller_headers(req)

    assert outside.get("x-litellm-tags") == "devops-cli"
    assert inside.get("x-litellm-tags") == "devops-cli,example/repo"
    assert inside_header == "devops-cli,example/repo"
    assert req.headers.get("x-litellm-tags") == "devops-cli"


@pytest.mark.parametrize("status", [422, 400, 402, 403])
@pytest.mark.parametrize(
    "body",
    [BUDGET_BODY, BUDGET_BODY["error"], json.dumps(BUDGET_BODY)],
    ids=["nested", "inner", "json-text"],
)
def test_budget_exceeded_at_any_status_gives_digit_free_spend_limit_error(
    status: int, body: object
) -> None:
    err = spend_limit_error(status, body)
    text = str(err)

    assert type(err) is AIKeySpendLimitError
    assert text == ERRORS.ai.gateway_budget_spend_limit
    assert "budget" in text.lower()
    assert "reset" in text.lower()
    assert re.search(r"\d", text) is None
    assert "key" not in text.lower()


def test_clients_and_agent_run_map_422_budget_exceeded_to_spend_limit(web: WebFake) -> None:
    sent = serve_llm(web, lambda request: httpx2.Response(422, json=BUDGET_BODY))
    client = LLMClient(
        AIConfig(
            provider="gateway",
            gateway_url=GATEWAY_URL,
            model="local/qwen3.8:27b",
        ),
        api_key="test-token",
    )

    with repo_scope("example/repo"), pytest.raises(AIKeySpendLimitError) as client_exc:
        client.chat("You are terse.", "hello", use_cache=False)
    assert str(client_exc.value) == ERRORS.ai.gateway_budget_spend_limit
    assert len(sent) == 1
    assert sent[0].headers.get("x-litellm-tags") == "devops-cli,example/repo"

    req = httpx2.Request("POST", f"{GATEWAY_URL}/messages")
    resp = httpx2.Response(422, request=req, json=BUDGET_BODY)
    api_err = anthropic.APIStatusError("Budget exceeded", response=resp, body=BUDGET_BODY)
    with pytest.raises(AIKeySpendLimitError) as claude_exc:
        with _map_anthropic_errors(type("_Stub", (), {"_api_key": "k"})(), "chat"):
            raise api_err
    assert str(claude_exc.value) == ERRORS.ai.gateway_budget_spend_limit

    run_err = model_call_error(ModelHTTPError(422, "devops-coder", BUDGET_BODY), "The refine's")
    assert (type(run_err), str(run_err)) == (
        AIKeySpendLimitError,
        ERRORS.ai.gateway_budget_spend_limit,
    )


def test_failure_classifier_reads_gateway_budget_text_in_job_log() -> None:
    klass = classify_failure(
        FailureEvidence(text=f"model call stopped: {ERRORS.ai.gateway_budget_spend_limit}")
    )

    assert klass is FailureClass.SPEND_LIMIT
