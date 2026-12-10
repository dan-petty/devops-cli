"""Tests for the deterministic `retitle` sweep step (`src/devops_cli/roadmap/steps/retitle.py`)
and the removal of the old `retitle` model row and command (#5507)."""

from __future__ import annotations

import base64
import inspect
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_RETITLE_FORMS_CACHE_SECONDS,
)
from devops_cli.roadmap.job_result import FIRST_PASS, SUCCESS_RESULTS, RoadmapJob
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    MODEL_ROWS,
    NO_MODEL_ROWS,
    build_stub_table,
)
from devops_cli.roadmap.steps.retitle import (
    RULE_MISSING_SECTION_PREFIX,
    RULE_TITLE_LENGTH,
    RULE_UNLISTED_TYPE,
    reset_forms_reads,
    run_retitle_step,
)
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey
from devops_cli.telemetry.instruments import (
    ROADMAP_RETITLE_ERRORS_TOTAL,
    ROADMAP_RETITLE_FAULTS_TOTAL,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.model import ModelFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_result import result_lines

REPO = "example/roadmap"
LONG_TITLE = "fix(roadmap): " + "very long summary word " * 5
JOB_COMMENT = "<!-- devops roadmap intake: reason -->\nPlaced."


def _route_issue_form(api: GitHubApiFake, form_yaml: str, filename: str = "bug.yml") -> None:
    encoded = base64.b64encode(form_yaml.encode("utf-8")).decode("ascii")
    api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/ISSUE_TEMPLATE",
        github_json([{"name": filename, "type": "file"}]),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/contents/.github/ISSUE_TEMPLATE/{filename}",
        github_json({"type": "file", "encoding": "base64", "content": encoded}),
    )


def test_retitle_step_rule_faults_table(caplog: pytest.LogCaptureFixture) -> None:
    """Table of four items: long summary, unlisted type, missing required section, and valid."""
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(
        ".github/ISSUE_TEMPLATE/bug.yml",
        "name: Bug\nbody:\n"
        "  - type: textarea\n    id: desc\n"
        "    attributes:\n      label: Problem Description\n"
        "    validations:\n      required: true\n",
    )
    valid_body = "### Problem Description\n\nSomething broke."

    num_long = store.seed_issue(
        LONG_TITLE, body=valid_body, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    num_unlisted = store.seed_issue(
        "security(ssh): rotate key", body=valid_body, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    num_missing = store.seed_issue(
        "fix(roadmap): short ok",
        body="No template headings here.",
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    num_clear = store.seed_issue(
        "fix(roadmap): valid short item", body=valid_body, fields={ItemField.PRIORITY: "P2-Medium"}
    )

    with caplog.at_level(logging.INFO):
        report = run_retitle_step(store, repo=REPO)

    assert len(report.lines) == 4
    assert RULE_TITLE_LENGTH in (store.item(num_long).job_record.get(RetitleRecordKey.FAULT) or "")  # type: ignore[union-attr]
    assert RULE_UNLISTED_TYPE in (
        store.item(num_unlisted).job_record.get(RetitleRecordKey.FAULT) or ""
    )  # type: ignore[union-attr]
    missing_fault = store.item(num_missing).job_record.get(RetitleRecordKey.FAULT) or ""  # type: ignore[union-attr]
    assert missing_fault == f"{RULE_MISSING_SECTION_PREFIX}Problem Description"
    assert store.item(num_clear).job_record.get(RetitleRecordKey.FAULT) is None  # type: ignore[union-attr]

    lines = [
        line for line in result_lines(caplog) if line.startswith("roadmap job result: job=retitle")
    ]
    assert len(lines) == 4
    assert any(f"item=#{num_long}" in line and "result=fault" in line for line in lines)
    assert any(f"item=#{num_clear}" in line and "result=clear" in line for line in lines)


def test_retitle_step_person_edit_writes_skipped_no_fault(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unlisted type whose title was edited by a person after the last job comment gets
    `retitle.skipped`, no `retitle.fault`, and a `skipped` result line (#4620, #5507)."""
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    clock_time = [now - timedelta(hours=3)]
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: clock_time[0])
    num = store.seed_issue(
        "security(ssh): edited by person", fields={ItemField.PRIORITY: "P2-Medium"}
    )
    clock_time[0] = now - timedelta(hours=2)
    store.comment(num, JOB_COMMENT)
    clock_time[0] = now - timedelta(minutes=30)
    store.rename_by_hand(num, "custom(ssh): edited by person")

    with caplog.at_level(logging.INFO):
        run_retitle_step(store, repo=REPO)

    item = store.item(num)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.SKIPPED)
    assert item.job_record.get(RetitleRecordKey.FAULT) is None
    lines = [
        line for line in result_lines(caplog) if line.startswith("roadmap job result: job=retitle")
    ]
    assert any(f"item=#{num}" in line and "result=skipped" in line for line in lines)


def test_retitle_step_dry_run_no_model_and_no_unit(
    cli: Callable[..., Any],
    github_api_and_gh: tuple[GitHubApiFake, Any],
    cluster: FakeCluster,
    model_fake: ModelFake,
) -> None:
    """`--dry-run` sends 0 requests, creates 0 Jobs, exits 0 with one JSON result line, and status
    lane runs make 0 model calls and 0 cluster Jobs (#5507)."""
    api, _ = github_api_and_gh
    dry = cli("roadmap", "step", "retitle", "--repo", REPO, "--dry-run")
    assert dry.exit_code == 0, dry.output
    assert api.sent == []
    assert model_fake.factory_calls == []
    assert cluster.custom_objects.objects.get(("batch", "v1", "jobs"), []) == []
    payload = json.loads(dry.stdout.strip().splitlines()[-1])
    assert payload["job"] == "retitle"

    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue(LONG_TITLE, fields={ItemField.PRIORITY: "P2-Medium"})
    retitle_row = next(row for row in NO_MODEL_ROWS if row.name == "retitle")
    retitle_row.runner(store=store, repo=REPO)
    assert model_fake.factory_calls == []
    assert cluster.custom_objects.objects.get(("batch", "v1", "jobs"), []) == []
    assert store.item(num).job_record.get(RetitleRecordKey.FAULT) == RULE_TITLE_LENGTH  # type: ignore[union-attr]


def test_due_table_stub_table_and_first_pass_contract() -> None:
    """`MODEL_ROWS` holds no `retitle`; `NO_MODEL_ROWS` holds `retitle`; `build_stub_table` omits
    `include_retitle` and `retitle`; `FIRST_PASS` holds no `RETITLE`; `SUCCESS_RESULTS` holds
    `fault`, `clear`, `skipped` (#5507)."""
    assert all(row.name != "retitle" for row in MODEL_ROWS)
    assert any(row.name == "retitle" for row in NO_MODEL_ROWS)
    assert any(row.name == "retitle" for row in DEFAULT_DUE_TABLE)
    assert "include_retitle" not in inspect.signature(build_stub_table).parameters
    assert all(row.name != "retitle" for row in build_stub_table())
    assert RoadmapJob.RETITLE not in FIRST_PASS
    assert SUCCESS_RESULTS[RoadmapJob.RETITLE] == frozenset({"fault", "clear", "skipped"})


def test_retitle_step_candidate_limit_and_telemetry(
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    otlp: FakeCollector,
) -> None:
    """More candidates than `limit`: pass 1 checks `limit`, pass 2 checks the rest; faults and
    unexpected errors emit counters (#5507)."""
    store = InMemoryRoadmapStore(repo=REPO)
    nums = [
        store.seed_issue(LONG_TITLE, fields={ItemField.PRIORITY: "P2-Medium"}) for _ in range(4)
    ]

    r1 = run_retitle_step(store, repo=REPO, limit=2)
    r2 = run_retitle_step(store, repo=REPO, limit=2)

    assert len(r1.lines) == 2
    assert len(r2.lines) == 2
    assert {line.item for line in (*r1.lines, *r2.lines)} == set(nums)
    assert (
        sum(
            val
            for attrs, val in otlp.points(ROADMAP_RETITLE_FAULTS_TOTAL.name)
            if attrs == {"repo": REPO, "rule": RULE_TITLE_LENGTH}
        )
        == 4
    )

    class _BrokenStore:
        def issues(self) -> list[Any]:
            raise RuntimeError("boom")

        def open_items(self) -> list[Any]:
            raise RuntimeError("boom")

    monkeypatch.setattr(
        "devops_cli.roadmap.stores.store.get_roadmap_store", lambda _repo: _BrokenStore()
    )
    res = cli("roadmap", "step", "retitle", "--repo", REPO, "--confirm")
    assert res.exit_code == 1
    assert (
        sum(
            val
            for attrs, val in otlp.points(ROADMAP_RETITLE_ERRORS_TOTAL.name)
            if attrs == {"repo": REPO}
        )
        == 1
    )


def test_old_retitle_command_removed_config_and_env_docs_clean(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """Old `devops roadmap retitle` is removed; `devops roadmap step retitle` exists; settings
    refuse `ai.tasks.retitle.model`; `docs/ENV_VARS.md` and ConfigMaps hold no retitle task (#5507)."""
    old = cli("roadmap", "retitle", "--help")
    assert old.exit_code == 2
    step = cli("roadmap", "step", "retitle", "--help")
    assert step.exit_code == 0

    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("config_version: 2\n", encoding="utf-8")
    cfg = cli(
        "config",
        "set",
        "ai.tasks.retitle.model",
        "example",
        env={"DEVOPS_CLI_CONFIG": str(cfg_path)},
    )
    assert cfg.exit_code != 0
    assert "retitle" in cfg.output.lower()

    env_doc = (REPO_ROOT / "docs" / "ENV_VARS.md").read_text(encoding="utf-8")
    assert "DEVOPS_CLI_AI_TASK_RETITLE_" not in env_doc

    for name in ("configmap.yaml", "configmap-sandbox.yaml"):
        cm = yaml.safe_load((REPO_ROOT / "k8s" / "devops" / name).read_text(encoding="utf-8"))
        cfg_data = yaml.safe_load(cm["data"]["devops-cli.yaml"])
        assert "retitle" not in cfg_data.get("ai", {}).get("tasks", {})


def test_retitle_step_form_parsing_clear_and_dry_run_edges(tmp_path: Path) -> None:
    """Cover YAML form edge cases, heading extraction, clearing prior faults, and dry run (#5507)."""
    from devops_cli.exceptions.git import GitHubFileNotFoundError, GitHubOperationError
    from devops_cli.roadmap.steps.retitle import (
        _body_sections,
        _forms_from_directory,
        _forms_from_store,
        _required_labels_from_yaml,
    )

    assert _required_labels_from_yaml("not: [valid") == ()
    assert _required_labels_from_yaml("- list") == ()
    assert _required_labels_from_yaml("body: not-a-list") == ()
    assert (
        _required_labels_from_yaml("body:\n  - just-a-string\n  - validations: {required: false}")
        == ()
    )

    missing_dir = tmp_path / "missing"
    assert _forms_from_directory(missing_dir) == ()
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "config.yml").write_text("blank_issues_enabled: false\n", encoding="utf-8")
    (tdir / "notes.txt").write_text("ignored\n", encoding="utf-8")
    (tdir / "bug.yml").write_text(
        "body:\n  - attributes:\n      label: Summary\n    validations:\n      required: true\n",
        encoding="utf-8",
    )
    assert _forms_from_directory(tdir) == (("Summary",),)

    sections = _body_sections("### Summary\nLine 1\n\n### Acceptance\nDone\n")
    assert sections["summary"] == "Line 1"
    assert sections["acceptance"] == "Done"

    class _StoreWithMissingForm(InMemoryRoadmapStore):
        def repository_files(self, path: str) -> list[str]:
            return [f"{path}/config.yml", f"{path}/missing.yml", f"{path}/feature.yml"]

        def repository_file(self, path: str) -> str:
            if path.endswith("missing.yml"):
                raise GitHubFileNotFoundError("gone")
            return "body:\n  - attributes:\n      label: Motivation\n    validations:\n      required: true\n"

    store = _StoreWithMissingForm(repo=REPO)
    num = store.seed_issue(
        "feat(roadmap): clear existing fault now",
        body="### Motivation\nBecause it is fixed.",
        fields={ItemField.PRIORITY: "P2-Medium", RetitleRecordKey.FAULT: "title_length"},
    )
    assert _forms_from_store(store, REPO) == (("Motivation",),)
    assert run_retitle_step(store, repo=REPO, dry_run=True).status == "dry_run"

    report = run_retitle_step(store, repo=REPO)
    assert report.lines[0].result == "clear"
    assert store.item(num).job_record.get(RetitleRecordKey.FAULT) is None  # type: ignore[union-attr]

    class _FailingStore(InMemoryRoadmapStore):
        def issues(self, *args: Any, **kwargs: Any) -> list[Any]:
            raise GitHubOperationError("gh down")

    with pytest.raises(GitHubOperationError, match="gh down"):
        run_retitle_step(_FailingStore(repo=REPO), repo=REPO, required_sections_by_form=())


FORM = (
    "name: Bug\nbody:\n"
    "  - type: textarea\n    id: desc\n"
    "    attributes:\n      label: Problem Description\n"
    "    validations:\n      required: true\n"
)
PERSON_TEXT = "### Problem Description\n\nSomething broke."


def _with_refine_section(person_text: str, sha: str, section: str = "## Proposed design") -> str:
    """The body of an item after a refine round: the text of a person, then the section of the
    refine job with its `checked-at` line (#9196)."""
    return (
        f"{person_text}\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n"
        f"<!-- checked-at: sha={sha} -->\n{section}\n{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )


def _store_with_form() -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore(repo=REPO)
    store.seed_file(".github/ISSUE_TEMPLATE/bug.yml", FORM)
    return store


def test_retitle_step_checked_at_change_sends_no_second_write() -> None:
    """A refine round that changes only the `checked-at` line leaves the digest as it was, so the
    next sweep checks the item no more (#9196)."""
    store = _store_with_form()
    num = store.seed_issue(
        "fix(roadmap): short ok",
        body=_with_refine_section("No template headings here.", "a" * 40),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    first = run_retitle_step(store, repo=REPO)
    checked = store.item(num).job_record.get(RetitleRecordKey.CHECKED)  # type: ignore[union-attr]

    store.write_issue_body(num, _with_refine_section("No template headings here.", "b" * 40))
    second = run_retitle_step(store, repo=REPO)

    assert (len(first.lines), second.lines) == (1, ())
    assert store.item(num).job_record.get(RetitleRecordKey.CHECKED) == checked  # type: ignore[union-attr]


def test_retitle_step_section_heading_only_in_refine_section_is_missing() -> None:
    """The check reads the text that the digest covers, so a heading that only the refine
    section holds does not count (#9196)."""
    store = _store_with_form()
    num = store.seed_issue(
        "fix(roadmap): short ok",
        body=_with_refine_section("No template headings here.", "a" * 40, PERSON_TEXT),
        fields={ItemField.PRIORITY: "P2-Medium"},
    )

    report = run_retitle_step(store, repo=REPO)

    assert report.lines[0].fault == f"{RULE_MISSING_SECTION_PREFIX}Problem Description"
    assert store.item(num).job_record.get(RetitleRecordKey.FAULT) == (  # type: ignore[union-attr]
        f"{RULE_MISSING_SECTION_PREFIX}Problem Description"
    )


def test_retitle_step_changed_title_or_person_text_checks_again() -> None:
    """A new title or a new text of a person changes the digest, so the item gets a new check."""
    store = _store_with_form()
    num = store.seed_issue(
        "fix(roadmap): short ok", body=PERSON_TEXT, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    run_retitle_step(store, repo=REPO)
    marks = [store.item(num).job_record.get(RetitleRecordKey.CHECKED)]  # type: ignore[union-attr]

    store.rename_by_hand(num, "fix(roadmap): another short title")
    renamed = run_retitle_step(store, repo=REPO)
    marks.append(store.item(num).job_record.get(RetitleRecordKey.CHECKED))  # type: ignore[union-attr]
    store.write_issue_body(num, PERSON_TEXT + "\n\nMore.")
    edited = run_retitle_step(store, repo=REPO)
    marks.append(store.item(num).job_record.get(RetitleRecordKey.CHECKED))  # type: ignore[union-attr]

    assert (len(renamed.lines), len(edited.lines), len(set(marks))) == (1, 1, 3)


def test_retitle_step_no_item_to_check_reads_no_form() -> None:
    """A run with no item that needs a check lists no template folder (#9196)."""
    store = _store_with_form()
    num = store.seed_issue(
        "fix(roadmap): short ok", body=PERSON_TEXT, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    run_retitle_step(store, repo=REPO)
    reset_forms_reads()
    store.listed.clear()

    report = run_retitle_step(store, repo=REPO)

    assert (report.lines, store.listed, store.item(num) is not None) == ((), [], True)


def test_retitle_step_forms_cache_serves_a_second_run(clock: ClockFake) -> None:
    """Two runs inside the hour read the template folder once, and a run after the hour reads
    it again (#9196)."""
    store = _store_with_form()
    store.seed_issue(
        "fix(roadmap): first ok", body=PERSON_TEXT, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    run_retitle_step(store, repo=REPO)
    store.seed_issue(
        "fix(roadmap): second ok", body="No headings.", fields={ItemField.PRIORITY: "P2-Medium"}
    )
    second = run_retitle_step(store, repo=REPO)
    inside = list(store.listed)
    clock.sleep(CONST_ROADMAP_RETITLE_FORMS_CACHE_SECONDS + 1)
    store.seed_issue(
        "fix(roadmap): third ok", body=PERSON_TEXT, fields={ItemField.PRIORITY: "P2-Medium"}
    )
    run_retitle_step(store, repo=REPO)

    assert (second.lines[0].result, inside, store.listed) == (
        "fault",
        [".github/ISSUE_TEMPLATE"],
        [".github/ISSUE_TEMPLATE"] * 2,
    )
