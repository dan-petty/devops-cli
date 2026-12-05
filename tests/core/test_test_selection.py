"""Unit tests for mapping changed source files onto their covering test modules."""

from __future__ import annotations

from pathlib import Path
from typing import NoReturn

import pytest

from devops_cli.core.test_selection import (
    SuiteImports,
    forces_full_run,
    module_path_for_source,
    select_tests_for_sources,
)
from tests.support.paths import REPO_ROOT


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a miniature project with a source tree and a matching test tree, as the current
    directory and so the root that `devops test` verifies."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "src" / "devops_cli"
    (src / "security").mkdir(parents=True)
    (src / "security" / "secrets.py").write_text("VALUE = 1\n", encoding="utf-8")
    (src / "security" / "__init__.py").write_text("", encoding="utf-8")
    (src / "orphan.py").write_text("UNCOVERED = True\n", encoding="utf-8")

    tests = tmp_path / "tests"
    tests.mkdir()
    # Covers by import, but its name matches no convention.
    (tests / "test_credential_flow.py").write_text(
        "from devops_cli.security.secrets import VALUE\n", encoding="utf-8"
    )
    # Covers by naming convention, without importing the module.
    (tests / "test_secrets.py").write_text("def test_noop() -> None: ...\n", encoding="utf-8")
    # Unrelated.
    (tests / "test_unrelated.py").write_text(
        "from devops_cli.other import thing\n", encoding="utf-8"
    )
    return tmp_path


def test_module_path_derived_from_source_layout(project: Path) -> None:
    """A source file maps to its importable dotted module path."""
    path = project / "src" / "devops_cli" / "security" / "secrets.py"
    assert module_path_for_source(path, project) == "devops_cli.security.secrets"


def test_package_init_maps_to_the_package(project: Path) -> None:
    """An `__init__.py` addresses its package, not a module named `__init__`."""
    path = project / "src" / "devops_cli" / "security" / "__init__.py"
    assert module_path_for_source(path, project) == "devops_cli.security"


def test_non_source_paths_have_no_module_path(project: Path) -> None:
    """Files outside the source tree, or that are not Python, map to nothing."""
    (project / "README.md").write_text("# docs\n", encoding="utf-8")
    assert module_path_for_source(project / "README.md", project) is None
    assert module_path_for_source(project / "tests" / "test_secrets.py", project) is None


# ─────────────────────────────────────────────────────────────────────────────
# 2. Selection
# ─────────────────────────────────────────────────────────────────────────────


def test_selection_unions_convention_and_import_matches(project: Path) -> None:
    """Both naming convention and actual imports contribute covering tests.

    Convention alone misses a test whose name does not follow the module, and imports
    alone miss a conventionally named test that exercises behaviour indirectly.
    """
    selection = select_tests_for_sources(["src/devops_cli/security/secrets.py"], project)

    assert selection.pytest_targets() == [
        "tests/test_credential_flow.py",
        "tests/test_secrets.py",
    ]
    assert selection.unmapped_sources == []


def test_unrelated_tests_are_not_selected(project: Path) -> None:
    """A test covering a different module is left out of the narrowed run."""
    selection = select_tests_for_sources(["src/devops_cli/security/secrets.py"], project)
    assert "tests/test_unrelated.py" not in selection.pytest_targets()


def test_source_without_covering_tests_is_reported(project: Path) -> None:
    """An uncovered source is surfaced rather than silently yielding an empty run."""
    selection = select_tests_for_sources(["src/devops_cli/orphan.py"], project)

    assert (selection.pytest_targets(), selection.unmapped_sources) == (
        [],
        ["src/devops_cli/orphan.py"],
    )
    assert selection.has_selection is False


def test_test_files_pass_straight_through(project: Path) -> None:
    """A test file supplied directly is run as given."""
    selection = select_tests_for_sources(["tests/test_unrelated.py"], project)
    assert selection.pytest_targets() == ["tests/test_unrelated.py"]


def test_non_python_files_are_ignored_without_being_flagged(project: Path) -> None:
    """Docs and manifests are neither run nor reported as uncovered code."""
    (project / "README.md").write_text("# docs\n", encoding="utf-8")
    selection = select_tests_for_sources(["README.md"], project)

    assert (selection.pytest_targets(), selection.unmapped_sources) == ([], [])


def test_multiple_sources_deduplicate_shared_tests(project: Path) -> None:
    """Two sources covered by one test module produce a single pytest target."""
    selection = select_tests_for_sources(
        ["src/devops_cli/security/secrets.py", "tests/test_secrets.py"], project
    )
    assert selection.pytest_targets().count("tests/test_secrets.py") == 1


def test_absolute_paths_are_accepted(project: Path) -> None:
    """Pre-commit may pass absolute paths; they resolve the same as relative ones."""
    absolute = project / "src" / "devops_cli" / "security" / "secrets.py"
    assert select_tests_for_sources([absolute], project).pytest_targets() == [
        "tests/test_credential_flow.py",
        "tests/test_secrets.py",
    ]


def test_missing_tests_tree_yields_no_targets(tmp_path: Path) -> None:
    """A project without a tests directory selects nothing rather than raising."""
    (tmp_path / "src" / "devops_cli").mkdir(parents=True)
    (tmp_path / "src" / "devops_cli" / "mod.py").write_text("X = 1\n", encoding="utf-8")

    selection = select_tests_for_sources(["src/devops_cli/mod.py"], tmp_path)
    assert (selection.pytest_targets(), selection.unmapped_sources) == (
        [],
        ["src/devops_cli/mod.py"],
    )


def test_a_module_selects_no_test_module_only_for_sitting_in_its_package_directory(
    project: Path,
) -> None:
    """A test module in the directory under `tests/` that mirrors a module's package runs only
    when it names or imports the module: replayed over 15 commits, the ones it added beside it
    never ran it (#1312)."""
    mirror = project / "tests" / "security"
    mirror.mkdir()
    (mirror / "test_policy.py").write_text("def test_policy() -> None: ...\n", encoding="utf-8")
    sources = ["src/devops_cli/security/secrets.py", "src/devops_cli/security/__init__.py"]
    assert [select_tests_for_sources([source], project).pytest_targets() for source in sources] == [
        ["tests/test_credential_flow.py", "tests/test_secrets.py"],
        ["tests/test_credential_flow.py"],
    ]


_FIXTURES_ONLY = "import pytest\n\n\n@pytest.fixture\ndef policy() -> str:\n    return 'deny'\n"
_HOOK = "\n\ndef pytest_collection_modifyitems(config, items):\n    items.reverse()\n"


@pytest.mark.parametrize(
    ("text", "selected"),
    [
        pytest.param(_FIXTURES_ONLY, ["tests/security"], id="fixtures-only"),
        pytest.param(_FIXTURES_ONLY + _HOOK, ["tests"], id="hook"),
        pytest.param(
            "from tests.support.hooks import pytest_runtest_setup\n", ["tests"], id="imported-hook"
        ),
        pytest.param("from tests.support.hooks import *\n", ["tests"], id="star-import"),
        pytest.param("def broken(:\n", ["tests"], id="unparsable"),
        pytest.param(None, ["tests"], id="deleted"),
    ],
)
def test_a_nested_conftest_selects_the_whole_suite_when_it_binds_a_hook(
    project: Path, text: str | None, selected: list[str]
) -> None:
    """pytest calls a `pytest_*` hook of every conftest for every test, so one bound in
    `tests/security/conftest.py`, defined or imported, can change a test in any directory; a
    conftest of fixtures only reaches its own directory. It is read with `ast`, and one it
    cannot read, or that imports `*`, counts as binding a hook (#1312)."""
    (project / "tests" / "security").mkdir()
    if text is not None:
        (project / "tests" / "security" / "conftest.py").write_text(text, encoding="utf-8")
    targets = select_tests_for_sources(["tests/security/conftest.py"], project).pytest_targets()
    assert targets == selected


_FIXTURE_MODULE = (
    "import pytest\n\n\n@pytest.fixture\ndef identity() -> str:\n    return 'nobody'\n"
)
_HOOK_MODULE = "def pytest_runtest_setup(item: object) -> None:\n    pass\n"
_PLAIN_MODULE = '"""Rows that a fixture would read; the word registers nothing."""\n\nROWS = 1\n'
_ROWS_IMPORTER = "from tests.support.rows import ROWS\n"
_MID_IMPORTER = "from tests.support.mid import MID\n"
_CONFTEST_IMPORTING_ROWS = (
    "import pytest\n\n\n@pytest.fixture\ndef rows() -> int:\n"
    "    from tests.support.rows import ROWS\n\n    return ROWS\n"
)
_FIXTURE_FROM_PYTEST = (
    "from pytest import fixture\n\n\n@fixture\ndef identity() -> str:\n    return 'nobody'\n"
)


@pytest.mark.parametrize(
    ("files", "selected"),
    [
        pytest.param(
            {"tests/support/rows.py": _PLAIN_MODULE, "tests/test_rows.py": _ROWS_IMPORTER},
            ["tests/test_rows.py"],
            id="plain-helper",
        ),
        pytest.param({"tests/support/rows.py": _FIXTURE_MODULE}, ["tests"], id="fixture-module"),
        pytest.param(
            {"tests/support/rows.py": _FIXTURE_FROM_PYTEST, "tests/test_rows.py": _ROWS_IMPORTER},
            ["tests"],
            id="fixture-imported-from-pytest",
        ),
        pytest.param({"tests/support/rows.py": _HOOK_MODULE}, ["tests"], id="hook-module"),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE,
                "tests/support/identity.py": _ROWS_IMPORTER + _FIXTURE_MODULE,
                "tests/test_rows.py": _ROWS_IMPORTER,
            },
            ["tests"],
            id="imported-by-a-fixture-module",
        ),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE,
                "tests/support/mid.py": _ROWS_IMPORTER + "MID = ROWS\n",
                "tests/support/identity.py": _MID_IMPORTER + _FIXTURE_MODULE,
                "tests/test_rows.py": _ROWS_IMPORTER,
            },
            ["tests"],
            id="imported-two-hops-from-a-fixture-module",
        ),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE,
                "tests/support/builders.py": _ROWS_IMPORTER,
                "tests/test_builders.py": "from tests.support.builders import ROWS\n",
                "tests/test_rows.py": "import tests.support.rows\n",
            },
            ["tests/test_builders.py", "tests/test_rows.py"],
            id="transitive-importer",
        ),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE + _MID_IMPORTER,
                "tests/support/mid.py": _ROWS_IMPORTER + "MID = ROWS\n",
                "tests/test_mid.py": _MID_IMPORTER,
            },
            ["tests/test_mid.py"],
            id="import-cycle",
        ),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE,
                "tests/security/conftest.py": _ROWS_IMPORTER,
                "tests/test_rows.py": _ROWS_IMPORTER,
            },
            ["tests"],
            id="imported-by-a-plain-conftest",
        ),
        pytest.param(
            {
                "tests/support/rows.py": _PLAIN_MODULE,
                "tests/security/conftest.py": _CONFTEST_IMPORTING_ROWS,
                "tests/test_rows.py": _ROWS_IMPORTER,
            },
            ["tests"],
            id="imported-inside-a-conftest-fixture",
        ),
        pytest.param({"tests/test_rows.py": _ROWS_IMPORTER}, ["tests"], id="deleted"),
    ],
)
def test_a_support_module_reaches_every_test_by_what_it_registers_who_imports_it_or_when_unread(
    project: Path, files: dict[str, str], selected: list[str]
) -> None:
    """Every submodule and subpackage of `tests.support` is registered as a plugin, so one that
    defines a fixture or a `pytest_*` hook reaches every test, as does one that such a module or
    a conftest imports, directly or through other modules, inside a function too; any other
    reaches only the test modules that import it, directly or through another module, an import
    cycle included. `ast` reads the tree, so a docstring naming a fixture registers nothing, and
    a module it cannot read, as one deleted, reaches every test (#1312)."""
    _write(project, files)
    targets = select_tests_for_sources(["tests/support/rows.py"], project).pytest_targets()
    assert targets == selected


def _write(project: Path, files: dict[str, str]) -> None:
    """Write each file of `files` under the project."""
    for relative, text in files.items():
        (project / relative).parent.mkdir(parents=True, exist_ok=True)
        (project / relative).write_text(text, encoding="utf-8")


def test_a_package_init_selects_the_test_modules_importing_its_modules_not_its_empty_directory(
    project: Path,
) -> None:
    """Importing a module of a package runs the package's `__init__.py` first, so a change to it
    selects the test modules that import any of its modules; the package's own directory holds no
    test module, so it is not handed to pytest, which would collect nothing there (#1312)."""
    _write(
        project,
        {
            "tests/support/__init__.py": "",
            "tests/support/fakes/__init__.py": "",
            "tests/support/fakes/github.py": "SESSION = None\n",
            "tests/test_github.py": "from tests.support.fakes.github import SESSION\n",
        },
    )
    selection = select_tests_for_sources(["tests/support/fakes/__init__.py"], project)
    assert selection.pytest_targets() == ["tests/test_github.py"]


def test_the_tests_package_init_reaches_every_test_through_the_conftest(project: Path) -> None:
    """The root conftest runs `tests/__init__.py` first, as its package, so a change to it forces
    a full run (#1312)."""
    _write(project, {"tests/__init__.py": "", "tests/conftest.py": ""})
    assert forces_full_run("tests/__init__.py", SuiteImports(project)) is True


@pytest.mark.parametrize(
    "trigger",
    [
        "tests/conftest.py",
        "conftest.py",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
    ],
)
def test_a_change_that_forces_a_full_run_selects_the_suite_without_reading_the_tests(
    project: Path, trigger: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change `forces_full_run` names reaches every test, so the selector returns `tests` at
    once, listing and reading no test module for the source changed beside it (#1312)."""

    def unread(self: Path, *args: object, **kwargs: object) -> NoReturn:
        raise AssertionError(f"the selector read {self}")

    for method in ("glob", "rglob", "read_text"):
        monkeypatch.setattr(Path, method, unread)
    selection = select_tests_for_sources(["src/devops_cli/security/secrets.py", trigger], project)
    assert (selection.pytest_targets(), selection.unmapped_sources) == (["tests"], [])


# ─────────────────────────────────────────────────────────────────────────────
# 3. CLI behaviour
# ─────────────────────────────────────────────────────────────────────────────


def test_testmondata_is_listed_in_gitignore() -> None:
    """`.testmondata` is ignored beside pytest artifacts in `.gitignore` (#7511)."""
    ignore_lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".testmondata" in ignore_lines
