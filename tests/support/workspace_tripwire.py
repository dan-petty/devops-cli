"""The workspace isolation tripwire: a run that leaves the project's `config.yaml`, a tracked file,
a test-only path or a worker's home changed fails (#749, #1311).

The xdist controller snapshots the project when the session starts and compares it when the
session finishes, so parallel workers do not race. The project is pytest's root directory, read
from the session's config rather than from `tests.support.paths`: a hook module that imported
the paths would make every change to them reach every test (#1312).

A session that started a test with the `record` mark may change a tracked file under
`tests/fixtures/`, because each recorder writes its fixture there and a default run deselects the
mark (#9510). Every other tracked file fails a record run as it fails a normal one. The worker
that starts the test writes the marker `.record_run` in the run's temporary root, which the
controller reads at its finish: a worker's flag on its own config cannot reach the controller,
and the controller holds no item at its finish (#9510).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.support.bootstrap import is_xdist_worker


def get_git_tracked_files(repo_root: Path) -> list[str]:
    """Return relative paths of all git-tracked files in the repository."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files"],
            check=True,
            capture_output=True,
            text=True,
        )
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    except Exception:  # noqa: BLE001
        return []


def snapshot_tracked_files(repo_root: Path, tracked_files: list[str]) -> dict[str, tuple[int, int]]:
    """Capture mtime and size for all tracked files."""
    stamps: dict[str, tuple[int, int]] = {}
    for rel_path in tracked_files:
        full_path = repo_root / rel_path
        try:
            st = full_path.stat()
            stamps[rel_path] = (st.st_mtime_ns, st.st_size)
        except OSError:
            pass
    return stamps


def check_config_diff(repo_root: Path, initial_bytes: bytes | None) -> str | None:
    """Detect changes to workspace config.yaml."""
    cfg = repo_root / "config.yaml"
    curr = cfg.read_bytes() if cfg.exists() else None
    if initial_bytes is None and curr is not None:
        return "config.yaml (created by tests)"
    if initial_bytes is not None and curr is None:
        return "config.yaml (deleted by tests)"
    if initial_bytes != curr:
        return "config.yaml (content modified by tests)"
    return None


def is_git_file_modified(repo_root: Path, rel_path: str) -> bool:
    """Check if a tracked file has uncommitted changes relative to the git index.

    git finds the index itself, also in a linked worktree, where `.git` is a file; a git error
    exits non-zero and counts as a change.
    """
    try:
        res = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--quiet", "--", rel_path],
            check=False,
            capture_output=True,
        )
        return res.returncode != 0
    except Exception:  # noqa: BLE001
        return True


def _is_snapshot_path(rel_path: str, snapshot_dirname: str) -> bool:
    """Whether `rel_path` sits inside a configured syrupy snapshot directory (#8352)."""
    target_parts = Path(snapshot_dirname).parts
    if not target_parts:
        return False
    parent_parts = Path(rel_path).parent.parts
    width = len(target_parts)
    return any(
        parent_parts[idx : idx + width] == target_parts
        for idx in range(len(parent_parts) - width + 1)
    )


_RECORD_FIXTURE_PARTS: tuple[str, ...] = ("tests", "fixtures")
_RECORD_RUN_MARKER = ".record_run"


def _is_record_fixture_path(rel_path: str) -> bool:
    """Whether `rel_path` sits in the fixture tree that a record run writes (#9510)."""
    return Path(rel_path).parts[:2] == _RECORD_FIXTURE_PARTS


def check_tracked_diff(
    repo_root: Path,
    snapshot: dict[str, tuple[int, int]],
    *,
    update_snapshots: bool = False,
    snapshot_dirname: str = "__snapshots__",
    record_run: bool = False,
) -> list[str]:
    """Detect modifications or deletions in git-tracked files. A record run skips each path of
    the fixture tree, which its recorder writes (#9510)."""
    diffs: list[str] = []
    for rel_path, (init_mtime, init_size) in snapshot.items():
        if record_run and _is_record_fixture_path(rel_path):
            continue
        if update_snapshots and _is_snapshot_path(rel_path, snapshot_dirname):
            continue
        full = repo_root / rel_path
        if not full.exists():
            diffs.append(f"{rel_path} (deleted by tests)")
            continue
        try:
            st = full.stat()
            if (st.st_mtime_ns, st.st_size) != (init_mtime, init_size):
                if is_git_file_modified(repo_root, rel_path):
                    diffs.append(f"{rel_path} (modified by tests)")
        except OSError:
            pass
    return diffs


_FORBIDDEN_PROJECT_TEST_PATHS: tuple[str, ...] = (
    "test_config.yaml",
    "test_data",
    "test_llm_cache",
    "gh-config",
    ".data/test_llm_cache",
)


def check_forbidden_test_paths(repo_root: Path) -> list[str]:
    """Detect explicit test-only paths created in the project repository."""
    diffs: list[str] = []
    for rel in _FORBIDDEN_PROJECT_TEST_PATHS:
        target = repo_root / rel
        if target.exists():
            diffs.append(f"{rel} (test path found in project directory)")
    return diffs


def worker_home_locations(home: Path) -> tuple[Path, ...]:
    """Return the devops-cli locations inside a worker home (#1311)."""
    from devops_cli.config.constants import CONST_APP_NAME

    return (
        home / ".config" / CONST_APP_NAME,
        home / ".local" / "share" / CONST_APP_NAME,
        home / ".ssh",
        home / ".local" / "bin",
    )


def find_location_leaks(loc: Path) -> list[Path]:
    """Find all files or non-empty directories left at *loc* (#1311)."""
    if not loc.exists():
        return []
    if loc.is_file() or loc.is_symlink():
        return [loc]
    entries = sorted(p for p in loc.rglob("*") if not p.is_dir())
    return entries or [loc]


def get_snapshot_homes(snapshot: dict[str, Any]) -> list[Path]:
    """Retrieve list of unique worker home paths recorded during session (#1311)."""
    if "worker_homes" in snapshot:
        return [Path(h) for h in snapshot["worker_homes"]]
    basetemp = snapshot.get("basetemp")
    if not basetemp:
        return []
    reg = Path(basetemp) / ".worker_homes"
    if not reg.exists():
        return []
    return [
        Path(line.strip()) for line in reg.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def check_worker_home_leaks(snapshot: dict[str, Any]) -> list[str]:
    """Detect state left in devops-cli locations within worker homes (#1311)."""
    homes = get_snapshot_homes(snapshot)
    diffs: list[str] = []
    for home in sorted(set(homes)):
        for loc in worker_home_locations(home):
            for leaked in find_location_leaks(loc):
                diffs.append(f"{leaked} (state left in worker home)")
    return diffs


def evaluate_workspace_tripwire(snapshot: dict[str, Any], *, record_run: bool = False) -> list[str]:
    """Evaluate all workspace isolation tripwire checks against initial session snapshot. A
    record run may change a tracked fixture (#9510)."""
    repo_root = snapshot["repo_root"]
    failures: list[str] = []
    cfg_diff = check_config_diff(repo_root, snapshot.get("config_state"))
    if cfg_diff is not None:
        failures.append(cfg_diff)
    failures.extend(
        check_tracked_diff(
            repo_root,
            snapshot.get("tracked_snapshot", {}),
            update_snapshots=bool(snapshot.get("update_snapshots", False)),
            snapshot_dirname=str(snapshot.get("snapshot_dirname", "__snapshots__")),
            record_run=record_run,
        )
    )
    failures.extend(check_forbidden_test_paths(repo_root))
    failures.extend(check_worker_home_leaks(snapshot))
    return failures


def _record_run_marker(config: pytest.Config) -> bool:
    """Whether a test with the `record` mark started in this run (#9510)."""
    basetemp = getattr(config, "_tripwire_basetemp", None)
    return basetemp is not None and (Path(basetemp) / _RECORD_RUN_MARKER).exists()


def pytest_runtest_setup(item: pytest.Item) -> None:
    """Mark the run of a test with the `record` mark, whose fixtures may change (#9510)."""
    if item.get_closest_marker("record") is None:
        return
    basetemp = getattr(item.config, "_tripwire_basetemp", None)
    if basetemp is None:
        return
    try:
        (Path(basetemp) / _RECORD_RUN_MARKER).touch()
    except OSError:
        pass


def pytest_sessionstart(session: pytest.Session) -> None:
    """Snapshot workspace config and tracked files on xdist controller."""
    if is_xdist_worker(session.config):
        return
    repo_root = session.config.rootpath
    tracked = get_git_tracked_files(repo_root)
    cfg_path = repo_root / "config.yaml"
    getoption = getattr(session.config, "getoption", None)
    update_snapshots = (
        bool(getoption("update_snapshots", default=False)) if callable(getoption) else False
    )
    snapshot_dirname = (
        str(getoption("snapshot_dirname", default="__snapshots__"))
        if callable(getoption)
        else "__snapshots__"
    )
    session.config._tripwire_snapshot = {  # type: ignore[attr-defined]
        "repo_root": repo_root,
        "config_state": cfg_path.read_bytes() if cfg_path.exists() else None,
        "tracked_snapshot": snapshot_tracked_files(repo_root, tracked),
        "basetemp": getattr(session.config, "_tripwire_basetemp", None),
        "update_snapshots": update_snapshots,
        "snapshot_dirname": snapshot_dirname,
    }


def pytest_sessionfinish(session: pytest.Session, exitstatus: int | pytest.ExitCode) -> None:
    """Verify no tests wrote to workspace config, tracked files, or left test paths. A record run
    may change a tracked fixture (#9510)."""
    if is_xdist_worker(session.config):
        return
    snapshot = getattr(session.config, "_tripwire_snapshot", None)
    if snapshot is None:
        return
    failures = evaluate_workspace_tripwire(snapshot, record_run=_record_run_marker(session.config))
    if failures:
        session.config._tripwire_failures = failures  # type: ignore[attr-defined]
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter: Any, exitstatus: Any, config: pytest.Config) -> None:
    """Print prominent error section if test isolation tripwire detected leaks."""
    if is_xdist_worker(config):
        return
    failures = getattr(config, "_tripwire_failures", [])
    if failures:
        terminalreporter.section(
            "TRIPWIRE FAILURE: Workspace mutated during test run", red=True, bold=True
        )
        for f in failures:
            terminalreporter.write_line(f"  - {f}", red=True)
