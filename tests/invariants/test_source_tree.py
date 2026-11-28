"""Source-tree invariants: rules that hold over every module under `src/`."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

from tests.gate.tree_checks.source_tree import (
    _mock_attribute_probes_in_src,
    _time_sleep_calls_in_src,
    _unreachable_calls_in_src,
    find_devops_cli_string_patches,
    find_module_level_cli_runners,
    find_private_devops_cli_imports,
)
from tests.support.paths import REPO_ROOT
from tests.support.trees import parse_python_file, tree_guard


def test_mock_attribute_probe_in_src_fails_ban() -> None:
    """A mock attribute probe in src/ fails the ban and cites docs/TESTING.md (#1336)."""
    source = (
        "def fn(x):\n"
        "    if hasattr(x, 'mock_calls'):\n"
        "        return True\n"
        "    return x == 'unittest.mock'\n"
    )
    tree = ast.parse(source)
    trees = {REPO_ROOT / "src" / "devops_cli" / "probe.py": tree}
    violations = _mock_attribute_probes_in_src(trees)
    assert len(violations) == 2
    assert "devops_cli/probe.py:2" in violations[0]
    assert "docs/TESTING.md # Doubles" in violations[0]
    assert "devops_cli/probe.py:4" in violations[1]
    assert "docs/TESTING.md # Doubles" in violations[1]


def test_unreachable_call_in_src_fails_ban() -> None:
    """An unreachable() call in src/ fails the ban and cites docs/TESTING.md (#1336)."""
    source = "def fn():\n    unreachable('not implemented')\n"
    tree = ast.parse(source)
    trees = {REPO_ROOT / "src" / "devops_cli" / "interim.py": tree}
    violations = _unreachable_calls_in_src(trees)
    assert len(violations) == 1
    assert "devops_cli/interim.py:2" in violations[0]
    assert "docs/TESTING.md # Doubles" in violations[0]


def test_tree_guard_skips_when_parsed_source_passes_size_bound(tmp_path: Path) -> None:
    """The tree guard skips with 'generated tree' and size in MiB when parsed source passes 128 MiB (#6475)."""
    small_file = tmp_path / "small.py"
    small_file.write_text("x = 1\n", encoding="utf-8")
    tree_guard({small_file: ast.parse("x = 1\n")})

    large_file = tmp_path / "large.py"
    with open(large_file, "wb") as f:
        f.truncate(130 * 1024 * 1024)
    with pytest.raises(pytest.skip.Exception) as exc_info:
        tree_guard({large_file: ast.parse("")})
    msg = exc_info.value.msg or ""
    assert "generated tree" in msg
    assert "130 MiB" in msg


def test_tree_walking_tests_use_tree_guard() -> None:
    """The moved `test-tree` checks that walk `src/devops_cli` call `tree_guard` (#6475)."""
    telemetry_path = REPO_ROOT / "tests" / "gate" / "tree_checks" / "telemetry_instruments.py"
    invariants_path = REPO_ROOT / "tests" / "gate" / "tree_checks" / "source_tree.py"

    telemetry_tree = parse_python_file(telemetry_path)
    invariants_tree = parse_python_file(invariants_path)

    def _calls_tree_guard(tree: ast.Module, func_name: str) -> bool:
        func = next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == func_name),
            None,
        )
        if func is None:
            return False
        for node in ast.walk(func):
            if isinstance(node, ast.Call):
                name = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else getattr(node.func, "attr", "")
                )
                if name in ("tree_guard", "guard_parsed_trees"):
                    return True
        return False

    assert _calls_tree_guard(telemetry_tree, "collect_telemetry_tables"), (
        "collect_telemetry_tables must call tree_guard"
    )
    assert _calls_tree_guard(invariants_tree, "check_no_unreachable_calls_in_src"), (
        "check_no_unreachable_calls_in_src must call tree_guard"
    )


def test_direct_time_sleep_in_src_fails_ban() -> None:
    """A direct time.sleep() call in src/ outside clock.py fails the ban (#4669)."""
    source = "import time\ndef fn():\n    time.sleep(1.0)\n"
    tree = ast.parse(source)
    trees = {(REPO_ROOT / "src" / "devops_cli" / "waiter.py").resolve(): tree}
    violations = _time_sleep_calls_in_src(trees)
    assert len(violations) == 1
    assert "devops_cli/waiter.py:3" in violations[0]


_TEST_RESERVED_DIRECTORIES = frozenset(
    {"fixtures", "golden", "__snapshots__", "__pycache__", "support", "invariants", "gate"}
)


def find_loose_root_test_files(repo_root: Path) -> list[str]:
    """Find any .py files directly in tests/ other than conftest.py and __init__.py (#1336)."""
    tests_dir = repo_root / "tests"
    if not tests_dir.is_dir():
        return []
    allowed = {"conftest.py", "__init__.py"}
    violations: list[str] = []
    for path in sorted(tests_dir.glob("*.py")):
        if path.name not in allowed:
            violations.append(
                f"{path.relative_to(repo_root).as_posix()}: loose file directly in tests/ (docs/TESTING.md # Layout)"
            )
    return violations


def find_root_test_files(repo_root: Path) -> list[str]:
    """Find all test_*.py files located directly in the tests/ directory."""
    tests_dir = repo_root / "tests"
    return sorted(p.name for p in tests_dir.glob("test_*.py"))


def find_non_mirror_test_files(repo_root: Path) -> list[str]:
    """Find test_*.py files situated in invalid or non-mirror directories."""
    tests_dir = repo_root / "tests"
    src_dir = repo_root / "src" / "devops_cli"
    violations: list[str] = []
    for path in sorted(tests_dir.rglob("test_*.py")):
        rel = path.relative_to(tests_dir)
        if len(rel.parts) == 1:
            violations.append(rel.as_posix())
            continue
        if rel.parts[0] == "invariants":
            continue
        if rel.parts[0] == "support":
            violations.append(rel.as_posix())
            continue
        if not (src_dir / rel.parent).is_dir():
            violations.append(rel.as_posix())
    return sorted(violations)


def find_orphan_test_directories(repo_root: Path) -> list[str]:
    """Find test directories that do not mirror a package in src/devops_cli/."""
    tests_dir = repo_root / "tests"
    src_dir = repo_root / "src" / "devops_cli"
    orphans: list[str] = []
    for path in sorted(tests_dir.rglob("*")):
        if not path.is_dir():
            continue
        rel = path.relative_to(tests_dir)
        if rel.parts[0] in _TEST_RESERVED_DIRECTORIES:
            continue
        if any(part in ("__pycache__", "__snapshots__") for part in rel.parts):
            continue
        if not (src_dir / rel).is_dir():
            orphans.append(rel.as_posix())
    return sorted(orphans)


def test_tests_mirror_source_tree_layout() -> None:
    """Every test file sits in a directory mirroring its devops_cli package or in tests/invariants/ (#1313, #1336)."""
    assert find_root_test_files(REPO_ROOT) == []
    assert find_non_mirror_test_files(REPO_ROOT) == []
    assert find_orphan_test_directories(REPO_ROOT) == []


def test_no_loose_files_directly_in_tests() -> None:
    """Shared helpers live in tests/support/, not directly in tests/ (#1336)."""
    assert find_loose_root_test_files(REPO_ROOT) == []


def test_loose_files_directly_in_tests_fails(tmp_path: Path) -> None:
    """A helper file directly in tests/ fails the ban and cites docs/TESTING.md (#1336)."""
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "helper.py").touch()
    violations = find_loose_root_test_files(tmp_path)
    assert len(violations) == 1
    assert "tests/helper.py" in violations[0]
    assert "docs/TESTING.md # Layout" in violations[0]


def test_layout_ratchet_flags_root_test_file(tmp_path: Path) -> None:
    """The layout ratchet rejects test files located directly in the tests/ directory."""
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_orphan.py").touch()
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    assert find_root_test_files(tmp_path) == ["test_orphan.py"]


def test_layout_ratchet_flags_test_file_under_support(tmp_path: Path) -> None:
    """The layout ratchet rejects test files placed under tests/support/."""
    support_dir = tmp_path / "tests" / "support"
    support_dir.mkdir(parents=True)
    (support_dir / "test_helper.py").touch()
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    assert "support/test_helper.py" in find_non_mirror_test_files(tmp_path)


def test_layout_ratchet_flags_non_mirror_directory(tmp_path: Path) -> None:
    """The layout ratchet rejects test files placed under directories without a src/devops_cli/ counterpart."""
    pkg_tests = tmp_path / "tests" / "unknown_pkg"
    pkg_tests.mkdir(parents=True)
    (pkg_tests / "test_unknown.py").touch()
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    assert "unknown_pkg/test_unknown.py" in find_non_mirror_test_files(tmp_path)
    assert "unknown_pkg" in find_orphan_test_directories(tmp_path)


def test_layout_ratchet_flags_orphan_mirror_directory(tmp_path: Path) -> None:
    """The layout ratchet rejects test directories whose counterpart in src/devops_cli/ does not exist."""
    removed_tests = tmp_path / "tests" / "legacy_module"
    removed_tests.mkdir(parents=True)
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    assert find_orphan_test_directories(tmp_path) == ["legacy_module"]


# ── The roadmap package layout (#3187) ───────────────────────────────────────

_ROADMAP_SRC = REPO_ROOT / "src" / "devops_cli" / "roadmap"
_ROADMAP_TESTS = REPO_ROOT / "tests" / "roadmap"
_ROADMAP_JOBS = ("intake", "refine", "stage", "implement")
_ROADMAP_STORE_MODULES = ("store", "github_store")


def _module_stems(directory: Path) -> list[str]:
    """The names of the modules in `directory`, without the package module."""
    return sorted(p.stem for p in directory.glob("*.py") if p.name != "__init__.py")


def test_each_roadmap_job_module_sits_in_its_subpackage() -> None:
    """No top-level roadmap module starts with a job name, and each job and the stores have a
    subpackage that holds its modules (#3187)."""
    assert [m for m in _module_stems(_ROADMAP_SRC) if m.startswith(_ROADMAP_JOBS)] == []
    for job in _ROADMAP_JOBS:
        assert _module_stems(_ROADMAP_SRC / job), job
    assert set(_ROADMAP_STORE_MODULES) <= set(_module_stems(_ROADMAP_SRC / "stores"))
    assert set(_ROADMAP_STORE_MODULES).isdisjoint(_module_stems(_ROADMAP_SRC))


def test_the_roadmap_package_module_holds_only_its_docstring() -> None:
    """The package module re-exports no name, so each caller imports a submodule (#3187)."""
    body = ast.parse((_ROADMAP_SRC / "__init__.py").read_text(encoding="utf-8")).body
    assert len(body) == 1
    assert isinstance(body[0], ast.Expr)
    assert isinstance(body[0].value, ast.Constant)
    assert isinstance(body[0].value.value, str)


def test_a_moved_roadmap_module_keeps_its_history() -> None:
    """`git log --follow` reaches the commits that touched a moved module before the move (#3187)."""
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        pytest.skip("The checkout holds no full git history.")
    log = subprocess.run(
        ["git", "log", "--follow", "--oneline", "--", "src/devops_cli/roadmap/stores/store.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert len(log.stdout.splitlines()) > 1


def test_the_roadmap_tests_mirror_the_roadmap_subpackages() -> None:
    """A test module of a job or of the stores sits in the directory of its subpackage, with its
    snapshot file beside it (#3187)."""
    flat = sorted(p.name for p in _ROADMAP_TESTS.glob("test_*.py"))
    prefixes = tuple(f"test_roadmap_{job}" for job in _ROADMAP_JOBS)
    stores = tuple(f"test_roadmap_{name}" for name in _ROADMAP_STORE_MODULES)
    assert [name for name in flat if name.startswith((*prefixes, *stores))] == []
    flat_snapshots = sorted(p.stem for p in (_ROADMAP_TESTS / "__snapshots__").glob("*.ambr"))
    assert [name for name in flat_snapshots if name.startswith(prefixes)] == []
    for package in (*_ROADMAP_JOBS, "stores"):
        directory = _ROADMAP_TESTS / package
        assert list(directory.glob("test_*.py")), package
        for snapshot in (directory / "__snapshots__").glob("*.ambr"):
            assert (directory / f"{snapshot.stem}.py").is_file(), snapshot.name


def test_patch_of_devops_cli_name_fails_ban(tmp_path: Path) -> None:
    """A test module patching a devops_cli name fails the ban and cites docs/TESTING.md (#1336)."""
    test_file = tmp_path / "test_patch.py"
    test_file.write_text(
        "from unittest.mock import patch\n"
        "def test_example(monkeypatch):\n"
        "    patch('devops_cli.config.settings.load_settings')\n"
        "    monkeypatch.setattr('devops_cli.core.cli.app', None)\n",
        encoding="utf-8",
    )
    violations = find_devops_cli_string_patches(test_file, repo_root=tmp_path)
    assert len(violations) == 2
    assert "test_patch.py:3" in violations[0]
    assert "docs/TESTING.md # Doubles" in violations[0]
    assert "test_patch.py:4" in violations[1]
    assert "docs/TESTING.md # Doubles" in violations[1]


def test_stdlib_patch_and_seam_install_are_allowed(tmp_path: Path) -> None:
    """Patching stdlib edges and installing seam fakes do not fail the patch ban (#1336)."""
    test_file = tmp_path / "test_allowed.py"
    test_file.write_text(
        "from unittest.mock import patch\n"
        "def test_allowed(git_fake):\n"
        "    patch('subprocess.run')\n"
        "    patch('socket.getaddrinfo')\n"
        "    git_fake.replay('status')\n",
        encoding="utf-8",
    )
    violations = find_devops_cli_string_patches(test_file, repo_root=tmp_path)
    assert violations == []


def test_private_devops_cli_import_fails_ban(tmp_path: Path) -> None:
    """A test module importing a private devops_cli name fails the ban and cites docs/TESTING.md (#1336)."""
    test_file = tmp_path / "test_private.py"
    test_file.write_text(
        "from devops_cli.core.cli import _lazy_proxy\n",
        encoding="utf-8",
    )
    violations = find_private_devops_cli_imports(tmp_path, repo_root=tmp_path)
    assert len(violations) == 1
    assert "test_private.py:1" in violations[0]
    assert "_lazy_proxy" in violations[0]
    assert "docs/TESTING.md # Doubles" in violations[0]


def test_module_level_cli_runner_ban_fails(tmp_path: Path) -> None:
    """A module-level CliRunner fails the ban and cites docs/TESTING.md (#1336)."""
    test_file = tmp_path / "test_runner.py"
    test_file.write_text(
        "from typer.testing import CliRunner\nrunner = CliRunner()\n",
        encoding="utf-8",
    )
    violations = find_module_level_cli_runners(tmp_path, repo_root=tmp_path)
    assert len(violations) == 1
    assert "test_runner.py:2" in violations[0]
    assert "docs/TESTING.md # CLI tests" in violations[0]


def test_the_four_heaviest_invariant_files_hold_no_parsed_source_trees_fixture() -> None:
    """The four heaviest invariant test files hold no test taking `parsed_source_trees` (#4890)."""
    target_files = (
        REPO_ROOT / "tests" / "invariants" / "test_source_tree.py",
        REPO_ROOT / "tests" / "telemetry" / "test_telemetry_instruments.py",
        REPO_ROOT / "tests" / "invariants" / "test_hermetic_floor.py",
        REPO_ROOT / "tests" / "invariants" / "test_architectural_invariants.py",
    )
    offenders: list[str] = []
    for path in target_files:
        tree = parse_python_file(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                arg_names = [arg.arg for arg in (*node.args.posonlyargs, *node.args.args)]
                if "parsed_source_trees" in arg_names:
                    offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}:{node.name}")
    assert offenders == []
