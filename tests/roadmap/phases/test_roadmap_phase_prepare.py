"""Prepare phase of the phased alternatives unit (#5506, ADR 0061)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
)
from devops_cli.roadmap.alternatives_phases import (
    AlternativesInput,
    AlternativesState,
    prepare_alternatives,
)
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stores.store import ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


@pytest.fixture
def web_on(config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})


def test_prepare_writes_agent_input_and_private_state_to_run_folders(
    tmp_path: Path,
    web_on: None,
) -> None:
    """`prepare_alternatives` reads the item and writes `work/input.json` (in the shared
    `emptyDir`) and `state/state.json` (private to `prepare` and `publish`) (#5506)."""
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    number = store.seed_issue(
        "feat(cli): add a directory scanner",
        body="Scan a directory and report each file.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    work_dir = tmp_path / "run"

    report = prepare_alternatives(
        store,
        repo=REPO,
        item_number=number,
        work_dir=work_dir,
        source=tmp_path,
        now=NOW,
    )

    folders = RunFolders(work_dir)
    input_path = folders.work / CONST_ROADMAP_PHASE_INPUT_FILE
    state_path = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    assert report.status == "prepared"
    assert input_path.is_file()
    assert state_path.is_file()

    agent_input = AlternativesInput.model_validate_json(input_path.read_text(encoding="utf-8"))
    state = AlternativesState.model_validate_json(state_path.read_text(encoding="utf-8"))
    assert agent_input.item == number
    assert agent_input.repo == REPO
    assert "add a directory scanner" in agent_input.title
    assert "Scan a directory" in agent_input.request
    assert state.selected is True
    assert state.item == number
    assert state.skip_class is None


def test_prepare_skip_class_writes_state_and_no_agent_input(
    tmp_path: Path,
    web_on: None,
) -> None:
    """A skip-class item (such as `docs:`) records `skip_class` in `state/state.json` and writes
    no `work/input.json`, so `agent` makes no model call (#5506)."""
    store = InMemoryRoadmapStore(repo=REPO, is_private=False)
    number = store.seed_issue(
        "docs(readme): clarify setup steps",
        body="Update README wording.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )
    work_dir = tmp_path / "run"

    report = prepare_alternatives(
        store,
        repo=REPO,
        item_number=number,
        work_dir=work_dir,
        source=tmp_path,
        now=NOW,
    )

    folders = RunFolders(work_dir)
    assert report.status == "skip_class"
    assert not (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists()
    raw = json.loads((folders.state / CONST_ROADMAP_PHASE_STATE_FILE).read_text(encoding="utf-8"))
    assert raw["selected"] is True
    assert raw["skip_class"] == "docs"
