"""Publish phase of the phased alternatives unit: schema validation, item/kind scoping, and
per-kind write caps (#5506, ADR 0061)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_STATE_FILE,
)
from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    CheckFailure,
    Verdict,
    failure_marks,
)
from devops_cli.roadmap.alternatives_phases import (
    ALTERNATIVES_RESULT_FILE,
    AlternativesWriteKind,
    CappedAlternativesPublisher,
    WriteProposal,
    agent_alternatives,
    prepare_alternatives,
    publish_alternatives,
)
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stores.store import ItemField, RepositoryFacts
from tests.support.fakes.http import WebFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.scripted_model import Script, call

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
TOOL_URL = "https://github.com/example/scanner"


@pytest.fixture
def web_on(config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, web: WebFake) -> None:
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    results = [{"title": "Scanner", "url": TOOL_URL, "description": "A directory scanner."}]
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps({"success": True, "data": {"web": results}}).encode(),
    )


def _store_with_item() -> tuple[InMemoryRoadmapStore, int]:
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    store.seed_repository(
        RepositoryFacts(
            full_name="example/scanner",
            url=TOOL_URL,
            license="MIT",
            pushed_at=NOW - timedelta(days=5),
            stars=120,
            latest_release="v1.2.0",
            released_at=NOW - timedelta(days=9),
        )
    )
    number = store.seed_issue(
        "feat(cli): add a directory scanner",
        body="Scan a directory and report each file.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    return store, number


def test_publish_refuses_invalid_alternatives_reply_and_makes_no_github_write(
    tmp_path: Path,
    web_on: None,
) -> None:
    """`publish_alternatives` validates `out/result.json` against `AlternativesReply` and makes no
    GitHub write when the file is invalid (#5506)."""
    store, number = _store_with_item()
    work_dir = tmp_path / "run"
    prepare_alternatives(
        store, repo=REPO, item_number=number, work_dir=work_dir, source=tmp_path, now=NOW
    )
    folders = RunFolders(work_dir)
    folders.make_out()
    (folders.out / ALTERNATIVES_RESULT_FILE).write_text(
        json.dumps({"status": "ok", "reply": {"verdict": "not-a-real-verdict"}}),
        encoding="utf-8",
    )
    writes_before = len(store.job_writes())

    with pytest.raises(PhaseOutputError, match="result"):
        publish_alternatives(store, repo=REPO, work_dir=work_dir, confirm=True)

    assert len(store.job_writes()) == writes_before


def test_publish_refuses_another_item_and_an_undeclared_write_kind() -> None:
    """`CappedAlternativesPublisher` refuses a proposal targeting another item and a proposal of a
    kind that the alternatives job does not declare, making no GitHub write for either (#5506)."""
    store, number = _store_with_item()
    other = store.seed_issue(
        "feat(cli): other item",
        body="Unrelated item.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    publisher = CappedAlternativesPublisher(store, REPO, expected_item=number)
    writes_before = len(store.job_writes())

    outcome = publisher.publish_proposals(
        [
            WriteProposal(
                kind=AlternativesWriteKind.COMMENT.value,
                item=other,
                payload={"body": "Cross-item comment", "key": f"alternatives-{other}", "facts": {}},
            ),
            WriteProposal(
                kind="close_issue",
                item=number,
                payload={"reason": "completed"},
            ),
        ]
    )

    assert outcome.applied == ()
    assert len(outcome.refused) == 2
    assert outcome.refused[0][1] == "wrong_item"
    assert outcome.refused[1][1] == "undeclared_kind"
    assert len(store.job_writes()) == writes_before
    assert store.comments_on(other) == []


def test_publish_caps_each_write_kind_and_logs_kind_cap_and_count(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When a batch holds one more comment proposal than the cap of kind `comment`, the publisher
    applies the proposals within the cap, refuses the rest, and logs one line with the kind, the
    cap, and the count (#5506)."""
    store, number = _store_with_item()
    publisher = CappedAlternativesPublisher(
        store,
        REPO,
        expected_item=number,
        caps={AlternativesWriteKind.COMMENT.value: 2},
    )
    proposals = [
        WriteProposal(
            kind=AlternativesWriteKind.COMMENT.value,
            item=number,
            payload={"body": f"Comment {i}", "key": f"alternatives-{number}-{i}", "facts": {}},
        )
        for i in range(1, 4)
    ]

    with caplog.at_level(logging.WARNING):
        outcome = publisher.publish_proposals(proposals)

    assert len(outcome.applied) == 2
    assert len(outcome.refused) == 1
    assert outcome.refused[0][1] == "cap_exceeded"
    assert len(store.comments_on(number)) == 2
    cap_logs = [
        record.getMessage()
        for record in caplog.records
        if "kind=comment" in record.getMessage()
        and "cap=2" in record.getMessage()
        and "count=3" in record.getMessage()
    ]
    assert len(cap_logs) == 1


def test_phased_alternatives_end_to_end_hydrates_github_facts_in_publish(
    tmp_path: Path,
    web_on: None,
) -> None:
    """Full `prepare` -> `agent` (no GitHub store) -> `publish` (hydrates GitHub repository facts
    and applies capped body + comment writes) (#5506). The written check clears each key of an
    earlier failure (#11686)."""
    store, number = _store_with_item()
    seeded = store.item(number)
    assert seeded is not None
    failure = CheckFailure(
        seeded, "x", "AIClientError", NOW - timedelta(hours=2), FailureClass.PROVIDER
    )
    store.set_marks(seeded, failure_marks(failure))
    work_dir = tmp_path / "run"

    prepare_alternatives(
        store, repo=REPO, item_number=number, work_dir=work_dir, source=tmp_path, now=NOW
    )

    reply = AlternativesReply(
        verdict=Verdict.COVERS,
        reason="The scanner tool reads directories.",
        tool_url=TOOL_URL,
        tool_name="scanner",
        covers=["Scans directories"],
        lacks=[],
        sources=[TOOL_URL],
    )
    model = Script(call("search_web", query="directory scanner tool"), reply).model()
    agent_report = agent_alternatives(work_dir=work_dir, investigator=model, now=NOW)
    assert agent_report.status == "ok"

    plan = publish_alternatives(store, repo=REPO, work_dir=work_dir, confirm=True)

    assert len(plan.checks) == 1
    assert plan.checks[0].verdict is Verdict.COVERS
    assert plan.checks[0].tool is not None
    assert plan.checks[0].tool.license == "MIT"
    item = store.item(number)
    assert item is not None
    assert "Alternatives check of" in item.body
    assert [key for key in failure_marks(failure) if item.job_record.get(key)] == []
    assert len(store.comments_on(number)) == 1
    assert (RunFolders(work_dir).state / CONST_ROADMAP_PHASE_STATE_FILE).is_file()


def test_phased_alternatives_skip_class_off_unselected_and_failed_publish(
    tmp_path: Path,
    web_on: None,
) -> None:
    """`prepare` + `publish` handle skip-class items, private-repo off state, unselected items,
    and failed agent results cleanly (#5506)."""
    from devops_cli.roadmap.alternatives import AlternativesTools
    from devops_cli.roadmap.alternatives_phases import AlternativesAgentResult

    # Skip-class end-to-end
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    skip_num = store.seed_issue(
        "docs(readme): clarify setup",
        body="Update docs.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    skip_dir = tmp_path / "skip"
    prep = prepare_alternatives(
        store, repo=REPO, item_number=skip_num, work_dir=skip_dir, source=tmp_path, now=NOW
    )
    assert prep.status == "skip_class"
    skip_plan = publish_alternatives(store, repo=REPO, work_dir=skip_dir, confirm=True)
    assert len(skip_plan.checks) == 1
    assert skip_plan.checks[0].verdict is Verdict.NOT_APPLICABLE

    # Private repo off state
    priv_store = InMemoryRoadmapStore(repo=REPO, is_private=True)
    priv_num = priv_store.seed_issue(
        "feat(cli): private item",
        body="Body.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    off_dir = tmp_path / "off"
    off_prep = prepare_alternatives(
        priv_store, repo=REPO, item_number=priv_num, work_dir=off_dir, source=tmp_path, now=NOW
    )
    assert off_prep.status == "off"
    off_plan = publish_alternatives(priv_store, repo=REPO, work_dir=off_dir, confirm=True)
    assert off_plan.off_reason

    # Unselected item
    unsel_dir = tmp_path / "unsel"
    unsel_prep = prepare_alternatives(
        store, repo=REPO, item_number=9999, work_dir=unsel_dir, source=tmp_path, now=NOW
    )
    assert unsel_prep.status == "not_selected"
    unsel_plan = publish_alternatives(store, repo=REPO, work_dir=unsel_dir, confirm=True)
    assert unsel_plan.checks == []
    assert unsel_plan.failures == []

    # Failed agent result publishes record_failure
    f_store, f_num = _store_with_item()
    fail_dir = tmp_path / "fail"
    prepare_alternatives(
        f_store, repo=REPO, item_number=f_num, work_dir=fail_dir, source=tmp_path, now=NOW
    )
    out = RunFolders(fail_dir).make_out()
    (out / ALTERNATIVES_RESULT_FILE).write_text(
        AlternativesAgentResult(
            status="failed",
            error="AIClientError",
            error_class="AIClientError",
            reason="Provider error",
            failure_class="provider",
        ).model_dump_json(),
        encoding="utf-8",
    )
    fail_plan = publish_alternatives(f_store, repo=REPO, work_dir=fail_dir, confirm=True)
    assert len(fail_plan.failures) == 1
    f_item = f_store.item(f_num)
    assert f_item is not None
    assert f_item.job_record.get("alternatives.failed_error") == "AIClientError"
    assert f_item.job_record.get("alternatives.failed_class") == "provider"
    assert f_item.job_record.get("alternatives.infra_failures") == "1"  # #11686

    # Credential-free AlternativesTools omits github_repository tool
    tools = AlternativesTools(store=None)
    assert "github_repository" not in [tool.name for tool in tools.tools()]
    assert "NoGitHubStore" in tools.github_repository("example/scanner")


def test_alternatives_cli_phase_flags_validate_and_route(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    web_on: None,
) -> None:
    """`devops roadmap alternatives --phase` validates required flags and routes `prepare`,
    `agent`, and `publish` (#5506)."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app

    runner = CliRunner()
    # Missing --work
    bad_work = runner.invoke(
        roadmap_app,
        ["alternatives", "--repo", REPO, "--item", "1", "--phase", "prepare"],
    )
    assert bad_work.exit_code != 0

    # Missing --item / --job-item
    bad_item = runner.invoke(
        roadmap_app,
        ["alternatives", "--repo", REPO, "--phase", "prepare", "--work", str(tmp_path / "w")],
    )
    assert bad_item.exit_code != 0

    # Full CLI prepare -> agent (skipped on skip-class) -> publish
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    num = store.seed_issue(
        "docs(cli): update guide",
        body="Update guide.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_jobs._open_store",
        lambda target, **_kw: (target, store),
    )
    for name in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    work_dir = tmp_path / "cli-run"
    r_prep = runner.invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--item",
            str(num),
            "--source",
            str(tmp_path),
            "--confirm",
            "--phase",
            "prepare",
            "--work",
            str(work_dir),
        ],
    )
    assert r_prep.exit_code == 0, r_prep.output
    assert '"result": "skip_class"' in r_prep.output

    r_agent = runner.invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--item",
            str(num),
            "--confirm",
            "--phase",
            "agent",
            "--work",
            str(work_dir),
        ],
    )
    assert r_agent.exit_code == 0, r_agent.output
    assert '"result": "skipped"' in r_agent.output

    r_pub = runner.invoke(
        roadmap_app,
        [
            "alternatives",
            "--repo",
            REPO,
            "--item",
            str(num),
            "--confirm",
            "--phase",
            "publish",
            "--work",
            str(work_dir),
        ],
    )
    assert r_pub.exit_code == 0, r_pub.output


def test_prepare_and_publish_stay_under_state_limit_with_large_deployed_tree(
    tmp_path: Path,
    web_on: None,
) -> None:
    """`prepare_alternatives` serializes extracted slugs and installed packages rather than raw
    deployed files, so a >1 MiB `k8s/` tree still fits under `CONST_ROADMAP_PHASE_JSON_MAX_BYTES`
    and `publish_alternatives` still detects in-use tools (#10060)."""
    from devops_cli.config.constants import CONST_ROADMAP_PHASE_JSON_MAX_BYTES
    from devops_cli.roadmap.alternatives_phases import AlternativesState

    store, number = _store_with_item()
    source = tmp_path / "repo"
    (source / "k8s" / "dashboards").mkdir(parents=True)
    # Exceed 1 MiB of non-tool dashboard JSON alongside real deployed image and install references.
    (source / "k8s" / "dashboards" / "big.json").write_text(
        '{"panels": ["' + ("x" * 1_200_000) + '"]}\n',
        encoding="utf-8",
    )
    (source / "k8s" / "deploy.yaml").write_text(
        "image: ghcr.io/example/scanner:v1.2.0\n",
        encoding="utf-8",
    )
    (source / ".devcontainer").mkdir(parents=True)
    (source / ".devcontainer" / "Dockerfile").write_text(
        "RUN apt-get install -y --no-install-recommends jq\n",
        encoding="utf-8",
    )

    work_dir = tmp_path / "run"
    report = prepare_alternatives(
        store, repo=REPO, item_number=number, work_dir=work_dir, source=source, now=NOW
    )
    assert report.status == "prepared"

    folders = RunFolders(work_dir)
    state_path = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    assert state_path.stat().st_size < CONST_ROADMAP_PHASE_JSON_MAX_BYTES

    state = AlternativesState.model_validate_json(state_path.read_text(encoding="utf-8"))
    assert state.inventory is not None
    rebuilt = state.inventory.to_inventory()
    assert rebuilt.uses("https://github.com/example/scanner", "github.com/example/scanner") is True
    assert rebuilt.uses("https://github.com/jqlang/jq", "github.com/jqlang/jq") is True
    assert rebuilt.uses("https://github.com/other/unused", "github.com/other/unused") is False

    folders.make_out()
    (folders.out / ALTERNATIVES_RESULT_FILE).write_text(
        json.dumps(
            {
                "status": "ok",
                "reply": {
                    "verdict": "covers",
                    "tool_name": "example/scanner",
                    "tool_url": TOOL_URL,
                    "reason": "Covers the need.",
                    "sources": [TOOL_URL],
                    "covers": ["Scans directories"],
                    "lacks": ["None"],
                },
                "searches": [{"query": "scanner", "results": 1}],
                "facts": [
                    {
                        "name": "example/scanner",
                        "url": TOOL_URL,
                        "license": "MIT",
                        "last_activity": (NOW - timedelta(days=5)).isoformat(),
                        "archived": False,
                        "project": "github.com/example/scanner",
                    }
                ],
                "allowed_urls": [TOOL_URL],
            }
        ),
        encoding="utf-8",
    )

    plan = publish_alternatives(store, repo=REPO, work_dir=work_dir, confirm=True)
    assert len(plan.checks) == 1
    assert plan.checks[0].verdict is Verdict.IN_USE


def test_serialized_inventory_extracts_dotted_slugs_and_keeps_legacy_deployed_fallback() -> None:
    """Extracted slugs match `.git` URLs and dotted repo names, while legacy `deployed` text
    continues to match via fallback (#10060)."""
    from devops_cli.roadmap.alternatives_phases import SerializedInventory
    from devops_cli.roadmap.inventory import Inventory

    inv = Inventory(
        deployed="url: https://github.com/Example/Chart.js.git\n",
    )
    serialized = SerializedInventory.from_inventory(inv)
    assert serialized.deployed == ""
    rebuilt = serialized.to_inventory()
    assert rebuilt.uses("https://github.com/example/chart.js", "github.com/example/chart.js")
    assert rebuilt.uses("https://github.com/example/chart", "github.com/example/chart")

    legacy = SerializedInventory(deployed="image: ghcr.io/example/scanner:v1\n").to_inventory()
    assert legacy.uses("https://github.com/example/scanner", "github.com/example/scanner")
    # Prefix before a hyphen still falls back to deployed when deployed text is present.
    prefixed = Inventory(deployed="image: ghcr.io/org/repo-extra:v1\n")
    assert prefixed.uses("https://github.com/org/repo", "github.com/org/repo")


def _publish_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, work_name: str, result: Any
) -> tuple[InMemoryRoadmapStore, int, Any]:
    """Run the phases `prepare` and `publish` of the command for one item, with `result` as the
    `out/result.json` of the phase `agent`, and return the store, the item and the publish run."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap import app as roadmap_app

    store, number = _store_with_item()
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_jobs._open_store",
        lambda target, **_kw: (target, store),
    )
    for name in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    runner = CliRunner()
    work_dir = tmp_path / work_name
    common = ["alternatives", "--repo", REPO, "--item", str(number), "--confirm"]
    r_prep = runner.invoke(
        roadmap_app,
        [*common, "--source", str(tmp_path), "--phase", "prepare", "--work", str(work_dir)],
    )
    assert r_prep.exit_code == 0, r_prep.output
    (RunFolders(work_dir).make_out() / ALTERNATIVES_RESULT_FILE).write_text(
        result.model_dump_json(), encoding="utf-8"
    )
    r_pub = runner.invoke(roadmap_app, [*common, "--phase", "publish", "--work", str(work_dir)])
    return store, number, r_pub


def test_the_publish_phase_exits_zero_for_a_refused_result_with_no_infra_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, web_on: None
) -> None:
    from devops_cli.roadmap.alternatives_phases import AlternativesAgentResult

    result = AlternativesAgentResult(
        status="stopped",
        error="OutputLimitExceeded",
        error_class="OutputLimitExceeded",
        reason="the model's run stopped (OutputLimitExceeded)",
        reason_code="output_limit",
    )

    store, number, r_pub = _publish_cli(tmp_path, monkeypatch, "refused", result)

    assert r_pub.exit_code == 0, r_pub.output
    item = store.item(number)
    assert item is not None
    assert item.job_record["alternatives.failed_reason"] == "output_limit"


def test_the_publish_phase_exits_one_for_an_infrastructure_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, web_on: None
) -> None:
    from devops_cli.roadmap.alternatives_phases import AlternativesAgentResult

    result = AlternativesAgentResult(
        status="failed",
        error="AIClientError",
        error_class="AIClientError",
        reason="Provider error",
        failure_class="provider",
    )

    _store, _number, r_pub = _publish_cli(tmp_path, monkeypatch, "infra", result)

    assert r_pub.exit_code == 1, r_pub.output
    assert "no check was written" in r_pub.output
