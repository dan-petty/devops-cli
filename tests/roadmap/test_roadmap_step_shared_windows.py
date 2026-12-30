"""Each roadmap step module that creates a GitHub session installs shared RequestWindows (#11526).

The guard reads the AST of every module of `src/devops_cli/commands/roadmap_step_*.py` and
`src/devops_cli/roadmap/steps/*.py`. A module that calls `get_github_session` must also call
`install_shared_windows`, or be an allowlist entry with its reason.
"""

from __future__ import annotations

import ast

from tests.support.paths import REPO_ROOT
from tests.support.trees import parse_python_file

_SOURCE = REPO_ROOT / "src" / "devops_cli"

# Each roadmap step module that creates a GitHub session without a call to install_shared_windows,
# with the module that installs the windows in the same process or the fact that the step installs
# none.
ALLOWLIST: dict[str, str] = {
    "src/devops_cli/commands/roadmap_step_fix_checks.py": (
        "the `--phase` path creates the client, then `roadmap/steps/fix_checks_phases.py:338` or "
        "`:742` installs the windows before the first request"
    ),
    "src/devops_cli/commands/roadmap_step_fix_conflict.py": (
        "the `--phase` path creates the client, then `roadmap/steps/fix_conflict_phases.py:269` or "
        "`:611` installs the windows before the first request"
    ),
    "src/devops_cli/roadmap/steps/comment.py": (
        "runs inside `roadmap/steps/open.py`; the `open` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/docs_audit.py": "the `docs-audit` step installs no shared window",
    "src/devops_cli/roadmap/steps/fix_checks.py": (
        "the plan path of `devops roadmap step fix-checks` installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/fix_conflict.py": (
        "the plan path of `devops roadmap step fix-conflict` installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/grade_check.py": (
        "the `grade-check` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/infra_apply.py": (
        "the `infra-apply` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/open.py": "the `open` step installs no shared window",
    "src/devops_cli/roadmap/steps/outcome_fit.py": (
        "the `outcome-fit` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/pages_health.py": (
        "the `pages-health` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/ready.py": "the `ready` step installs no shared window",
    "src/devops_cli/roadmap/steps/release_check.py": (
        "the `release-check` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/review.py": (
        "the `--phase` path installs the windows at `roadmap/steps/review_phases.py:297` and "
        "`:554`; the one-process `run_review` path of `devops roadmap step review` installs none"
    ),
    "src/devops_cli/roadmap/steps/review_facts.py": (
        "runs inside `roadmap/steps/review_phases.py`, which installs the windows at `:297` and "
        "`:554`"
    ),
    "src/devops_cli/roadmap/steps/usage_errors.py": (
        "the `usage-errors` step installs no shared window"
    ),
    "src/devops_cli/roadmap/steps/watch.py": "the `watch` step installs no shared window",
}


def _step_modules() -> dict[str, ast.Module]:
    """The parsed AST of each roadmap step module, keyed by its repo-relative path."""
    paths = [
        *sorted((_SOURCE / "commands").glob("roadmap_step_*.py")),
        *sorted((_SOURCE / "roadmap" / "steps").glob("*.py")),
    ]
    return {path.relative_to(REPO_ROOT).as_posix(): parse_python_file(path) for path in paths}


def _called_names(tree: ast.Module) -> set[str]:
    """Each name of a call in `tree`: its id for a name, or its attr for an attribute."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            names.add(func.id)
        elif isinstance(func, ast.Attribute):
            names.add(func.attr)
    return names


def _session_modules(modules: dict[str, ast.Module] | None = None) -> set[str]:
    """The repo-relative paths of the step modules that call `get_github_session`."""
    trees = _step_modules() if modules is None else modules
    return {path for path, tree in trees.items() if "get_github_session" in _called_names(tree)}


def test_every_step_module_that_creates_a_github_session_installs_the_shared_windows() -> None:
    """A step module that creates a GitHub session also installs the shared request windows."""
    modules = _step_modules()
    missing = sorted(
        path
        for path in _session_modules(modules)
        if "install_shared_windows" not in _called_names(modules[path]) and path not in ALLOWLIST
    )

    assert missing == [], (
        "These roadmap step modules create a GitHub session without a call to "
        f"install_shared_windows: {missing}. Call install_shared_windows before the first "
        "request, or add an entry with its reason to ALLOWLIST."
    )


def test_each_allowlist_entry_is_a_session_module_without_the_shared_windows() -> None:
    """An allowlist entry names a step module that still needs it."""
    modules = _step_modules()
    session_modules = _session_modules(modules)
    stale = sorted(
        path
        for path in ALLOWLIST
        if path not in modules
        or path not in session_modules
        or "install_shared_windows" in _called_names(modules[path])
    )

    assert stale == [], (
        "These ALLOWLIST entries are stale: the module is not a step module, creates no GitHub "
        f"session, or already calls install_shared_windows: {stale}"
    )


def test_each_allowlist_entry_names_its_reason() -> None:
    """An allowlist entry has a non-empty reason."""
    assert [path for path, reason in ALLOWLIST.items() if not reason.strip()] == []
