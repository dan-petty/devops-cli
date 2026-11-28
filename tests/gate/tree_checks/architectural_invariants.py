"""Whole-source architectural invariant checks moved into `test-tree` (#4890)."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from devops_cli.core.import_graph import (
    import_cycle_violations,
    interface_layer_violations,
)
from tests.support.paths import REPO_ROOT
from tests.support.trees import parse_count, parse_python_file

_DIRECT_START_FUNCTIONS = frozenset({"run", "Popen", "check_output", "check_call", "call"})
_STATUS_WRITERS: Final[tuple[str, ...]] = ("roadmap/status_sync.py", "roadmap/stores/")
_LABEL_WRITES: Final[frozenset[str]] = frozenset(
    {"label_issue", "unlabel_issue", "add_label", "remove_label"}
)
_ALLOWED_DRAFT_PULL_CREATORS = (
    "roadmap/steps/open.py",
    "github/client.py",
)
_PR_READY_WRAPPERS: Final[tuple[str, ...]] = ("roadmap/steps/ready.py",)
_FORBIDDEN_COMMENT_CALLS = frozenset({"comment_on_issue", "comment_on_pull"})
_ROADMAP_PREFIX = "devops_cli/roadmap/"
_ALLOWED_COMMENT_CALLER_REL = "devops_cli/roadmap/steps/comment.py"


def _is_review_finding_import(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.ImportFrom)
        and bool(node.module and node.module.startswith("devops_cli.review"))
        and any(alias.name == "Finding" for alias in node.names)
    )


def _find_review_finding_callers(
    src: Path,
    texts: dict[Path, str],
    trees: Mapping[Path, ast.Module] | None = None,
) -> list[str]:
    callers: list[str] = []
    for path, text in texts.items():
        if "Finding(" not in text:
            continue
        rel = path.relative_to(src).as_posix()
        tree = trees[path] if trees and path in trees else parse_python_file(path)
        if not any(_is_review_finding_import(node) for node in ast.walk(tree)):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else getattr(node.func, "attr", None)
                )
                if name == "Finding" and rel != "review/admission.py":
                    callers.append(f"{rel}:{node.lineno}")
    return callers


def _find_admission_calls_outside_admit(
    src: Path,
    trees: Mapping[Path, ast.Module] | None = None,
) -> list[int]:
    adm_path = src / "review" / "admission.py"
    adm_tree = trees[adm_path] if trees and adm_path in trees else parse_python_file(adm_path)
    calls: list[int] = []
    for node in adm_tree.body:
        if isinstance(node, ast.FunctionDef) and node.name != "admit":
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Name)
                    and sub.func.id == "Finding"
                ):
                    calls.append(sub.lineno)
    return calls


def _inspect_data_path_call(node: ast.Call, rel_path: str) -> str | None:
    func = node.func
    is_path = (isinstance(func, ast.Name) and func.id == "Path") or (
        isinstance(func, ast.Attribute) and func.attr == "Path"
    )
    if not is_path:
        return None
    for arg in node.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            if arg.value == ".data" or arg.value.startswith((".data/", "./.data")):
                return f'{rel_path}:{node.lineno}: Path("{arg.value}")'
        if isinstance(arg, ast.Name) and arg.id == "DEFAULT_DATA_DIR":
            return f"{rel_path}:{node.lineno}: Path(DEFAULT_DATA_DIR)"
    return None


def _inspect_data_path_binop(node: ast.BinOp, rel_path: str) -> str | None:
    if isinstance(node.op, ast.Div) and isinstance(node.left, ast.Name):
        if node.left.id == "DEFAULT_DATA_DIR":
            return f"{rel_path}:{node.lineno}: DEFAULT_DATA_DIR / ..."
    return None


def _inspect_data_path_node(node: ast.AST, rel_posix: str) -> str | None:
    if isinstance(node, ast.Call):
        return _inspect_data_path_call(node, rel_posix)
    if isinstance(node, ast.BinOp):
        return _inspect_data_path_binop(node, rel_posix)
    return None


def _file_data_path_violations(
    py_file: Path, repo_root: Path, tree: ast.Module | None = None
) -> list[str]:
    rel_posix = py_file.relative_to(repo_root).as_posix()
    if rel_posix == "src/devops_cli/config/defaults.py":
        return []
    parsed = tree or parse_python_file(py_file)
    return [
        violation
        for node in ast.walk(parsed)
        if (violation := _inspect_data_path_node(node, rel_posix)) is not None
    ]


def _starts_git(node: ast.Call) -> bool:
    func = node.func
    if not (
        isinstance(func, ast.Attribute)
        and func.attr in _DIRECT_START_FUNCTIONS
        and isinstance(func.value, ast.Name)
        and func.value.id == "subprocess"
        and node.args
        and isinstance(node.args[0], ast.List | ast.Tuple)
        and node.args[0].elts
    ):
        return False
    first = node.args[0].elts[0]
    return (isinstance(first, ast.Constant) and first.value == "git") or (
        isinstance(first, ast.Name) and first.id == "CONST_GIT_CLI"
    )


def _git_seam_offenders(trees: Mapping[Path, ast.Module], src: Path) -> list[str]:
    """Each `file:line` of `src` importing GitPython or starting git directly."""
    offenders: list[str] = []
    for path, tree in sorted(trees.items()):
        rel = path.relative_to(src).as_posix()
        for node in ast.walk(tree):
            line = getattr(node, "lineno", 0)
            if isinstance(node, ast.Import) and any(
                alias.name.split(".")[0] == "git" for alias in node.names
            ):
                offenders.append(f"{rel}:{line} imports GitPython")
            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and (node.module or "").split(".")[0] == "git"
            ):
                offenders.append(f"{rel}:{line} imports GitPython")
            elif isinstance(node, ast.Call) and _starts_git(node):
                offenders.append(f"{rel}:{line} starts git outside the process runner")
    return offenders


def _writes_status(node: ast.Call) -> bool:
    if not isinstance(node.func, ast.Attribute):
        return False
    arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
    if node.func.attr == "set_field":
        return any(ast.unparse(argument) == "ItemField.STATUS" for argument in arguments)
    return node.func.attr in _LABEL_WRITES and any(
        isinstance(argument, ast.Constant)
        and isinstance(argument.value, str)
        and argument.value.startswith("status/")
        for argument in arguments
    )


def _status_write_offenders(trees: Mapping[Path, ast.Module], src: Path) -> list[str]:
    """Each `file:line` of `src` writing Status outside `status_sync` / `stores/`."""
    offenders: list[str] = []
    for path, tree in sorted(trees.items()):
        rel = path.relative_to(src).as_posix()
        if rel.startswith(_STATUS_WRITERS):
            continue
        offenders += [
            f"{rel}:{node.lineno} writes a Status label outside write_status"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _writes_status(node)
        ]
    return offenders


def _calls_create_draft_pull(node: ast.Call) -> bool:
    if isinstance(node.func, ast.Attribute) and node.func.attr == "create_draft_pull":
        return True
    return isinstance(node.func, ast.Name) and node.func.id == "create_draft_pull"


def _draft_pull_creation_offenders(trees: Mapping[Path, ast.Module], src: Path) -> list[str]:
    """Each `file:line` of `src` calling `create_draft_pull` outside `open.py` and `client.py`."""
    offenders: list[str] = []
    for path, tree in sorted(trees.items()):
        rel = path.relative_to(src).as_posix()
        if rel in _ALLOWED_DRAFT_PULL_CREATORS:
            continue
        offenders += [
            f"{rel}:{node.lineno} calls create_draft_pull outside the open step"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _calls_create_draft_pull(node)
        ]
    return offenders


def _runs_gh_pr_ready(node: ast.Call) -> bool:
    for arg in node.args:
        if isinstance(arg, ast.List):
            elts = [
                elt.value
                for elt in arg.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            ]
            if "pr" in elts and "ready" in elts:
                return True
    return False


def _pr_ready_offenders(trees: Mapping[Path, ast.Module], src: Path) -> list[str]:
    """Each `file:line` of `src` executing `gh pr ready` outside `steps/ready.py` (#5021)."""
    offenders: list[str] = []
    for path, tree in sorted(trees.items()):
        rel = path.relative_to(src).as_posix()
        if rel in _PR_READY_WRAPPERS:
            continue
        offenders += [
            f"{rel}:{node.lineno} wraps gh pr ready outside steps/ready.py"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _runs_gh_pr_ready(node)
        ]
    return offenders


def check_the_source_tree_keeps_its_structural_invariants(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Import graph under `src/devops_cli` has no cycles or layer leaks (#773, #848)."""
    assert (
        import_cycle_violations(parsed_source_trees),
        interface_layer_violations(parsed_source_trees),
    ) == ([], [])


def check_no_module_runs_python_in_process(parsed_source_trees: dict[Path, ast.Module]) -> None:
    """No source module calls `exec` or `eval` builtins (#947)."""
    src = REPO_ROOT / "src" / "devops_cli"
    callers = sorted(
        {
            path.relative_to(src).as_posix()
            for path, tree in parsed_source_trees.items()
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("exec", "eval")
        }
    )
    assert tuple(callers) == ()


def check_finding_is_constructed_only_by_admission(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Frozen review `Finding` is built only by `review/admission.py::admit()` (#871)."""
    from devops_cli.review.finding import Finding

    assert Finding.model_config.get("frozen") is True

    src = REPO_ROOT / "src" / "devops_cli"
    texts = {path: path.read_text(encoding="utf-8") for path in src.rglob("*.py")}
    callers = _find_review_finding_callers(src, texts, trees=parsed_source_trees)
    calls_outside_admit = _find_admission_calls_outside_admit(src, trees=parsed_source_trees)
    assert (tuple(callers), tuple(calls_outside_admit)) == ((), ())


def check_no_direct_data_dir_path_construction_in_src(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """No `Path('.data...')` or `DEFAULT_DATA_DIR` direct construction outside `defaults.py` (#1036)."""
    src_root = REPO_ROOT / "src"
    violations = [
        v
        for py_file in sorted(src_root.rglob("*.py"))
        for v in _file_data_path_violations(
            py_file, REPO_ROOT, tree=parsed_source_trees.get(py_file)
        )
    ]
    assert violations == [], (
        f"Found direct Path construction from .data literal or DEFAULT_DATA_DIR outside "
        f"config/defaults.py: {violations}. Route through resolve_store_path instead (#1036)."
    )


def check_every_start_of_git_goes_through_the_process_runner(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """No module under `src/` imports GitPython or invokes `git` outside the process runner (#2146)."""
    src = REPO_ROOT / "src" / "devops_cli"
    assert _git_seam_offenders(parsed_source_trees, src) == []


def check_every_status_label_write_goes_through_the_status_writer(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Every Status label write routes through `status_sync` or `stores/` (#5018)."""
    src = REPO_ROOT / "src" / "devops_cli"
    assert _status_write_offenders(parsed_source_trees, src) == []


def check_every_draft_pull_creation_goes_through_open_step(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Draft PR creation goes through `roadmap.steps.open` or `github/client.py` (#5020)."""
    src = REPO_ROOT / "src" / "devops_cli"
    assert _draft_pull_creation_offenders(parsed_source_trees, src) == []


def check_the_only_gh_pr_ready_wrapper_is_steps_ready(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Only `roadmap/steps/ready.py` invokes `gh pr ready` (#5021)."""
    src = REPO_ROOT / "src" / "devops_cli"
    assert _pr_ready_offenders(parsed_source_trees, src) == []


def check_every_source_file_is_parsed_at_most_once(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """Each file under `src/` is parsed at most once per process (#1749)."""
    multiple_parses = [
        f"{path.name}: parsed {parse_count(path)} times"
        for path in parsed_source_trees
        if parse_count(path) > 1
    ]
    assert multiple_parses == []


def find_comment_callers(
    root: Path, *, trees: Mapping[Path, ast.Module] | None = None
) -> list[tuple[Path, int, str]]:
    """Find any calls to `comment_on_issue` or `comment_on_pull` under `root` (#5025)."""
    violations: list[tuple[Path, int, str]] = []
    if trees is None:
        items = [
            (path, parse_python_file(path))
            for path in root.rglob("*.py")
            if path.relative_to(root).as_posix() != "steps/comment.py"
        ]
    else:
        src = (REPO_ROOT / "src").resolve()
        items = [
            (path, tree)
            for path, tree in sorted(trees.items())
            if path.resolve().relative_to(src).as_posix().startswith(_ROADMAP_PREFIX)
            and path.resolve().relative_to(src).as_posix() != _ALLOWED_COMMENT_CALLER_REL
        ]
    for path, tree in items:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _FORBIDDEN_COMMENT_CALLS
            ):
                violations.append((path, node.lineno, node.func.attr))
    return violations


def check_no_module_outside_steps_comment_calls_comment_on_issue_or_comment_on_pull(
    parsed_source_trees: dict[Path, ast.Module],
) -> None:
    """A structural test fails when a module other than steps/comment.py calls comment_on_issue
    or comment_on_pull (#5025)."""
    violations = find_comment_callers(
        REPO_ROOT / "src" / "devops_cli" / "roadmap", trees=parsed_source_trees
    )
    assert not violations, f"Forbidden direct comment calls found: {violations}"
