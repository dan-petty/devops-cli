"""Verify the `devops roadmap` command module split and group help (#3186)."""

from __future__ import annotations

import ast
from typing import Any

from typer.testing import CliRunner

from devops_cli.commands import roadmap, roadmap_items, roadmap_jobs, roadmap_shared
from devops_cli.lang import HELP
from tests.support.paths import REPO_ROOT

_JOB_COMMANDS = frozenset(
    {
        "intake",
        "refine",
        "alternatives",
        "resolve",
        "consolidate",
        "stage",
        "run",
        "implement",
        "repair",
        "finding-issues",
        "pause",
        "resume",
    }
)
_ITEM_COMMANDS = frozenset(
    {
        "explain",
        "follow",
        "inbox",
        "intake-timing",
        "registries",
        "return",
        "claim",
        "release",
    }
)
_SHARED_HELPERS = ("_open_store", "_target", "_exit_on_failure", "_one_mode", "_refuse")


def _imported_from_shared(path: str) -> set[str]:
    tree = ast.parse((REPO_ROOT / path).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "devops_cli.commands.roadmap_shared":
            imported.update(alias.name for alias in node.names)
    return imported


def test_job_and_item_callbacks_live_in_dedicated_modules() -> None:
    """Every job callback belongs to roadmap_jobs and every item callback to roadmap_items."""
    modules = {
        cmd.name: cmd.callback.__module__
        for cmd in roadmap.app.registered_commands
        if cmd.name is not None and cmd.callback is not None
    }

    assert {name: modules[name] for name in _JOB_COMMANDS} == dict.fromkeys(
        _JOB_COMMANDS, roadmap_jobs.__name__
    )
    assert {name: modules[name] for name in _ITEM_COMMANDS} == dict.fromkeys(
        _ITEM_COMMANDS, roadmap_items.__name__
    )


def test_shared_helpers_are_defined_in_roadmap_shared_and_imported() -> None:
    """The shared helpers live in roadmap_shared and are imported by roadmap_jobs and roadmap_items."""
    helper_modules = {name: getattr(roadmap_shared, name).__module__ for name in _SHARED_HELPERS}
    jobs_imports = _imported_from_shared("src/devops_cli/commands/roadmap_jobs.py")
    items_imports = _imported_from_shared("src/devops_cli/commands/roadmap_items.py")

    assert (
        helper_modules,
        all(name in jobs_imports for name in _SHARED_HELPERS),
        all(name in items_imports for name in _SHARED_HELPERS),
    ) == (dict.fromkeys(_SHARED_HELPERS, roadmap_shared.__name__), True, True)


def test_roadmap_group_help_names_pipeline() -> None:
    """HELP.roadmap.app and `devops roadmap --help` name the plan and implement pipeline."""
    result = CliRunner().invoke(roadmap.app, ["--help"])

    assert (
        result.exit_code,
        "plan and implement pipeline" in HELP.roadmap.app,
        "plan and implement pipeline" in result.stdout,
    ) == (0, True, True)


def test_explain_cmd_opens_store_with_intake_listing(
    tmp_path: Any,
    monkeypatch: Any,
) -> None:
    """`explain_cmd` opens the store with `intake_listing()` via `_open_store` (#8449)."""
    from devops_cli.roadmap.stores import store as roadmap_store
    from devops_cli.roadmap.stores.listing_snapshot import IncrementalListing, intake_listing
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
    from tests.support.roadmap_github_store import REPO

    seen_listings: list[Any] = []
    fake = InMemoryRoadmapStore(repo=REPO)

    def _capture_store(repo: str, *, runner: Any = None, listing: Any = None) -> Any:
        seen_listings.append(listing)
        return fake

    monkeypatch.setattr(roadmap_store, "get_roadmap_store", _capture_store)
    monkeypatch.setattr("devops_cli.roadmap.explain.explain_item", lambda *a, **kw: object())
    monkeypatch.setattr("devops_cli.roadmap.explain.render_explanation", lambda *_: "ok")
    monkeypatch.setattr("devops_cli.roadmap.run.model_clone", lambda *_: tmp_path)

    roadmap_items.explain_cmd(1, repo=REPO)

    assert len(seen_listings) == 1
    assert isinstance(seen_listings[0], IncrementalListing)
    assert seen_listings[0] == intake_listing()


def test_open_store_reuses_snapshot_on_second_run(
    tmp_path: Any,
    github_api: Any,
    shared_valkey: Any,
    monkeypatch: Any,
) -> None:
    """A second `_open_store` run with a saved snapshot requests only changed issues (#8449)."""
    from datetime import UTC, datetime

    import time_machine

    from devops_cli.roadmap.stores import listing_snapshot
    from devops_cli.roadmap.stores.listing_shared import reset_shared_snapshots
    from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings
    from tests.support.fakes.github import github_json
    from tests.support.gh_process import fresh_quota
    from tests.support.roadmap_github_store import REPO, issue_payload

    reset_held_listings()
    reset_shared_snapshots()
    monkeypatch.setattr(listing_snapshot, "snapshot_root", lambda *_a, **_kw: tmp_path)
    monkeypatch.setattr(
        "devops_cli.roadmap.stores.github_store.GitHubRoadmapStore.repository_is_private",
        lambda *_a, **_kw: True,
    )
    with time_machine.travel(datetime(2026, 1, 1, 10, 0, tzinfo=UTC), tick=False):
        fresh_quota()
        github_api.route(
            "GET",
            f"/repos/{REPO}/issues?state=all&per_page=100",
            github_json(
                [
                    issue_payload(
                        1,
                        updated_at="2026-01-01T09:00:00Z",
                        repository_url=f"https://api.github.com/repos/{REPO}",
                    )
                ]
            ),
        )
        _, store1 = roadmap_shared._open_store(REPO)
        assert [i.number for i in store1.issues()] == [1]

        reset_held_listings()
        reset_shared_snapshots()
        github_api.sent.clear()
        github_api.route(
            "GET",
            f"/repos/{REPO}/issues?state=all&sort=updated&direction=desc&since=2026-01-01T08:59:00Z&per_page=100",
            github_json([]),
        )
        _, store2 = roadmap_shared._open_store(REPO)
        assert [i.number for i in store2.issues()] == [1]
        assert len(github_api.sent) == 1
        assert dict(github_api.sent[0].url.params)["since"] == "2026-01-01T08:59:00Z"
