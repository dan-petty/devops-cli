"""The task run reads pages and sends searches up to the limits of `roadmap.task` (#12081).

Refine's tools keep 3 page fetches and 10 searches. The task job gives its own limits to those
tools: 30 page fetches and 40 searches by default, from `roadmap.task.page_fetch_max` and
`roadmap.task.max_search_queries`.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.settings import load_settings
from devops_cli.roadmap.stores.store import Item
from devops_cli.roadmap.task_agent import run_task_agent
from tests.support.fakes.browser import BrowserFake
from tests.support.fakes.http import WebFake
from tests.support.model_script import ModelScript, tool_call

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_SERVER = "ws://127.0.0.1:3000/"
_FIRECRAWL_URL = "https://api.firecrawl.dev/v2/search"
_SEARCH_RESULT = {
    "title": "Gitleaks",
    "url": "https://example.com/gitleaks",
    "description": "Scans.",
}
_SEARCH_ANSWER = "Gitleaks\nhttps://example.com/gitleaks\nScans."
_FINDING = "The run read each page that the item names and found the answer."


@pytest.fixture(autouse=True)
def _no_research_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("devops_cli.roadmap.ask_tools._try_build_store", lambda: None)


@pytest.fixture
def checkout(tmp_path: Path) -> tuple[Path, str]:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("import tomllib\n", encoding="utf-8")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "HOME": str(tmp_path)}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, env=env)
    sha = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return tmp_path, sha


def _answer(**changes: Any) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "finding": _FINDING,
        "verdict": "cannot_answer",
        "sources": [],
        "actions": [],
    }
    return reply | changes


def _run(script: ModelScript, checkout: tuple[Path, str], body: str) -> Any:
    source, sha = checkout
    return run_task_agent(
        model=script.model(),
        number=77,
        title="task(research): compare 31 tools",
        body=body,
        source=source,
        sha=sha,
        token_budget=4_000_000,
        time_limit_minutes=60,
        max_actions=5,
        fetch=True,
    )


def test_the_default_task_settings_show_both_web_limits() -> None:
    task = load_settings().roadmap.task

    assert (task.page_fetch_max, task.max_search_queries) == (30, 40)


def test_a_configured_task_limit_reaches_the_settings(config: Callable[..., Path]) -> None:
    config(roadmap={"task": {"page_fetch_max": 5, "max_search_queries": 8}})

    task = load_settings().roadmap.task

    assert (task.page_fetch_max, task.max_search_queries) == (5, 8)


def test_a_task_run_fetches_30_named_pages_and_refuses_the_31st(
    config: Callable[..., Path], browser_server: BrowserFake, checkout: tuple[Path, str]
) -> None:
    config(browser={"url": _SERVER})
    browser_server.serve_all("The page text.")
    urls = [f"https://example.com/page/{n}" for n in range(31)]
    script = ModelScript(
        *[tool_call("fetch_page", url=url) for url in urls],
        tool_call("final_result", **_answer()),
    )

    _run(script, checkout, "Read each page: " + " ".join(urls))

    answers = script.tool_answers()
    assert len(answers) == 31
    assert "The page text." in answers[0]
    assert "The page text." in answers[29]
    assert answers[30] == "The page fetch limit for this item is reached."
    assert len(browser_server.visits) == 30


def test_a_task_run_sends_40_searches_and_refuses_the_41st(
    config: Callable[..., Path], web: WebFake, checkout: tuple[Path, str]
) -> None:
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    web.content(
        _FIRECRAWL_URL, json.dumps({"success": True, "data": {"web": [_SEARCH_RESULT]}}).encode()
    )
    script = ModelScript(
        *[tool_call("search_web", query="gitleaks dir") for _ in range(41)],
        tool_call("final_result", **_answer()),
    )

    _run(script, checkout, "Search for the license of each tool.")

    answers = script.tool_answers()
    assert len(answers) == 41
    assert (answers[0], answers[39], answers[40]) == (
        _SEARCH_ANSWER,
        _SEARCH_ANSWER,
        "The search limit for this item is reached.",
    )
    assert len(web.sent) == 40


def test_the_task_step_passes_the_configured_web_limits_to_its_run(
    config: Callable[..., Path], checkout: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.commands.roadmap_step_task import _agent_of
    from devops_cli.roadmap.task_agent import TaskRun
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

    config(roadmap={"task": {"page_fetch_max": 5, "max_search_queries": 8}})
    received: list[dict[str, Any]] = []

    def record(**kwargs: Any) -> TaskRun:
        received.append(kwargs)
        return TaskRun(result="planned")

    status_clone = lambda *_, **__: checkout[0]  # noqa: E731
    monkeypatch.setattr("devops_cli.roadmap.run.status_clone", status_clone)
    monkeypatch.setattr("devops_cli.roadmap.task_agent.run_task_agent", record)
    monkeypatch.setattr("devops_cli.ai.client.factory.get_task_model", lambda _task: object())
    monkeypatch.setattr("devops_cli.github.session.get_github_session", lambda: object())
    monkeypatch.setattr("devops_cli.roadmap.task_due.follow_ups", lambda _store, _number: ())
    store = InMemoryRoadmapStore(repo="example-org/example-repo")
    item = Item(
        number=1,
        title="task: check it",
        url="https://example.com/issues/1",
        body="Read https://example.com/page/1.",
    )

    _agent_of(store, "example-org/example-repo", None)(item)

    assert [(call["page_fetch_max"], call["max_search_queries"]) for call in received] == [(5, 8)]
