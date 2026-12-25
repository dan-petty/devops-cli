"""Tests for `devops roadmap eval alternatives` and its evaluation set (#8051)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.roadmap.adr import read_adrs
from devops_cli.roadmap.alternatives import AlternativesReply, Verdict
from devops_cli.roadmap.alternatives_eval import (
    AlternativesEvalOutput,
    load_alternatives_dataset,
)
from tests.support.fakes.http import WebFake
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_alternatives import record_deps_dev_package
from tests.support.scripted_model import Script, call

pytestmark = pytest.mark.usefixtures("keyring_store")

LOKY_URL = "https://deps.dev/pypi/loky"
CUSTOM_URL = "https://deps.dev/pypi/custom"


def _setup_edges(
    web: WebFake,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    *,
    search_hits: list[dict[str, str]],
    package_name: str | None = None,
) -> None:
    """Double web search and deps.dev at the HTTP edge."""
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps({"success": True, "data": {"web": search_hits}}).encode(),
    )
    if package_name is not None:
        record_deps_dev_package(
            web,
            "PYPI",
            package_name,
            version="3.7.0",
            published="2026-12-01T00:00:00Z",
            licenses=["BSD-3-Clause"],
        )


def test_alternatives_dataset_holds_the_8002_cpu_quota_case() -> None:
    """`load_alternatives_dataset` holds `8002-cpu-quota` expecting `in-use` with `loky` (#8051)."""
    dataset = load_alternatives_dataset()

    by_name = {case.name: case for case in dataset.cases}
    assert "8002-cpu-quota" in by_name
    case = by_name["8002-cpu-quota"]
    assert case.expected_output == AlternativesEvalOutput(verdict="in-use", tool="loky")
    assert "cgroup" in case.inputs.body.lower()


def test_eval_alternatives_cli_passes_when_covers_maps_to_in_use_loky(
    web: WebFake,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Doubled edges returning `covers` with `loky` map to `in-use` from inventory and exit 0 (#8051)."""
    _setup_edges(
        web,
        config,
        monkeypatch,
        search_hits=[{"title": "loky", "url": LOKY_URL, "description": "cgroup cpu_count"}],
        package_name="loky",
    )
    reply = AlternativesReply(
        verdict=Verdict.COVERS,
        reason="loky.cpu_count reads Linux cgroup v1/v2 CPU quotas.",
        tool_url=LOKY_URL,
        tool_name="loky",
        covers=["Reads cgroup v1 and v2 CPU quotas"],
        lacks=[],
        sources=[LOKY_URL],
    )
    model = Script(
        call("search_web", query="python cgroup cpu quota count"),
        call("deps_dev_package", system="PYPI", name="loky"),
        reply,
    ).model()
    monkeypatch.setattr("devops_cli.roadmap.alternatives.get_task_model", lambda _task: model)

    result = CliRunner().invoke(roadmap_app, ["eval", "alternatives", "--source", str(REPO_ROOT)])

    assert result.exit_code == 0, result.output
    assert "8002-cpu-quota: pass" in result.output


def test_eval_alternatives_cli_fails_on_pre_rule_none_and_passes_with_loky(
    web: WebFake,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`8002-cpu-quota` fails on the pre-rule `none` reply and passes on `covers` with `loky` (#8051)."""
    _setup_edges(
        web,
        config,
        monkeypatch,
        search_hits=[{"title": "loky", "url": LOKY_URL, "description": "cgroup cpu_count"}],
        package_name="loky",
    )
    pre_rule_reply = AlternativesReply(
        verdict=Verdict.NONE,
        reason="No tool found.",
        covers=[],
        lacks=["No cgroup CPU quota reader"],
        sources=[],
    )
    none_model = Script(
        call("search_web", query="python cgroup cpu quota count"),
        pre_rule_reply,
    ).model()
    monkeypatch.setattr("devops_cli.roadmap.alternatives.get_task_model", lambda _task: none_model)

    failed = CliRunner().invoke(roadmap_app, ["eval", "alternatives", "--source", str(REPO_ROOT)])

    assert failed.exit_code != 0
    assert "8002-cpu-quota: fail" in failed.output
    assert "expected verdict=in-use" in failed.output
    assert "actual verdict=none" in failed.output

    pass_reply = AlternativesReply(
        verdict=Verdict.COVERS,
        reason="loky.cpu_count reads Linux cgroup CPU quotas.",
        tool_url=LOKY_URL,
        tool_name="loky",
        covers=["Reads cgroup CPU quotas"],
        lacks=[],
        sources=[LOKY_URL],
    )
    pass_model = Script(
        call("search_web", query="python cgroup cpu quota count"),
        call("deps_dev_package", system="PYPI", name="loky"),
        pass_reply,
    ).model()
    monkeypatch.setattr("devops_cli.roadmap.alternatives.get_task_model", lambda _task: pass_model)

    passed = CliRunner().invoke(roadmap_app, ["eval", "alternatives", "--source", str(REPO_ROOT)])

    assert passed.exit_code == 0, passed.output
    assert "8002-cpu-quota: pass" in passed.output


def test_eval_alternatives_cli_fails_when_tool_is_not_expected(
    web: WebFake,
    config: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Returning `covers` with a different tool (`custom`) fails `8002-cpu-quota` (#8051)."""
    _setup_edges(
        web,
        config,
        monkeypatch,
        search_hits=[{"title": "custom", "url": CUSTOM_URL, "description": "other tool"}],
        package_name="custom",
    )
    wrong_reply = AlternativesReply(
        verdict=Verdict.COVERS,
        reason="custom covers it.",
        tool_url=CUSTOM_URL,
        tool_name="custom",
        covers=["Counts CPUs"],
        lacks=[],
        sources=[CUSTOM_URL],
    )
    model = Script(
        call("search_web", query="python cgroup cpu quota count"),
        call("deps_dev_package", system="PYPI", name="custom"),
        wrong_reply,
    ).model()
    monkeypatch.setattr("devops_cli.roadmap.alternatives.get_task_model", lambda _task: model)

    result = CliRunner().invoke(roadmap_app, ["eval", "alternatives", "--source", str(REPO_ROOT)])

    assert result.exit_code != 0
    assert "8002-cpu-quota: fail" in result.output
    assert "tool=loky" in result.output
    assert "tool=custom" in result.output


def test_eval_alternatives_dry_run_makes_no_network_calls(tmp_path: Path) -> None:
    """`--dry-run` lists cases and exits 0 without calling any model or search provider (#8051)."""
    result = CliRunner().invoke(
        roadmap_app, ["eval", "alternatives", "--dry-run", "--source", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "8002-cpu-quota" in result.output
    assert "verdict=in-use" in result.output
    assert "tool=loky" in result.output


def test_load_alternatives_dataset_errors_and_list_case_names(tmp_path: Path) -> None:
    """Missing or empty case folders raise `ConfigurationError`, and `list_case_names` returns sorted names."""
    from devops_cli.exceptions import ConfigurationError
    from devops_cli.roadmap.alternatives_eval import list_case_names

    with pytest.raises(ConfigurationError, match="missing"):
        load_alternatives_dataset(tmp_path / "does-not-exist")

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ConfigurationError, match="No YAML"):
        load_alternatives_dataset(empty_dir)

    assert list_case_names() == ("8002-cpu-quota",)


def test_the_eval_store_reads_only_the_wanted_files_of_a_directory(tmp_path: Path) -> None:
    """A diagram beside the ADRs is no text, so its read raised (#11445)."""
    from devops_cli.roadmap.alternatives_eval import _EvalRoadmapStore
    from devops_cli.roadmap.stores.store import Item

    folder = tmp_path / "docs/adr"
    folder.mkdir(parents=True)
    (folder / "0001-a.md").write_text("# One\n", encoding="utf-8")
    (folder / "diagram.png").write_bytes(b"\x89PNG\xff")
    item = Item(number=1, title="t", url="u", body="", priority="P2-Medium", status="New")
    store = _EvalRoadmapStore(repo="example/app", item=item, repo_root=tmp_path)

    assert [adr.title for adr in read_adrs(store)] == ["One"]


def test_eval_store_and_read_pyproject_purls_edge_cases(tmp_path: Path) -> None:
    """`_EvalRoadmapStore` and `_read_pyproject_purls` handle missing files and auxiliary store reads."""
    from devops_cli.exceptions import GitHubFileNotFoundError
    from devops_cli.roadmap.alternatives_eval import _EvalRoadmapStore, _read_pyproject_purls
    from devops_cli.roadmap.stores.store import Item

    assert _read_pyproject_purls(tmp_path) == ()

    item = Item(
        number=8002,
        title="CPU quota",
        url="https://github.com/dan-petty/devops-cli/issues/8002",
        body="Check cgroup quota",
        priority="P2-Medium",
        status="New",
    )
    store = _EvalRoadmapStore(repo="dan-petty/devops-cli", item=item, repo_root=tmp_path)
    assert store.items() == [item]
    assert store.read_issue_body(8002) == "Check cgroup quota"
    with pytest.raises(GitHubFileNotFoundError, match="9999"):
        store.read_issue_body(9999)
    with pytest.raises(GitHubFileNotFoundError, match="missing-dir"):
        store.repository_file_texts("missing-dir", wanted=lambda _path: True)
    with pytest.raises(GitHubFileNotFoundError, match=r"missing\.md"):
        store.repository_file("missing.md")
    assert store.repository_facts("dan-petty/devops-cli") is None
    assert store.search_code("loky") == ()


def test_evaluate_alternatives_failure_and_report_detail() -> None:
    """Model errors record a failed case and `render_alternatives_report` prints the detail."""
    from devops_cli.ai.client.models import AIClientError
    from devops_cli.roadmap.alternatives_eval import (
        evaluate_alternatives_dataset,
        render_alternatives_report,
    )

    dataset = load_alternatives_dataset()
    report = evaluate_alternatives_dataset(
        dataset,
        investigator=Script(AIClientError("model unavailable")).model(),
        source=REPO_ROOT,
    )
    assert report.passed is False
    assert len(report.cases) == 1
    assert report.cases[0].actual.verdict == "failed"
    assert "AIClientError" in report.cases[0].detail

    rendered = render_alternatives_report(report)
    assert "8002-cpu-quota: fail" in rendered
    assert "[the model call failed (AIClientError)]" in rendered
