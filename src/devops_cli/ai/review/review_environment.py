"""Review execution environment and criteria validation helpers."""

from __future__ import annotations

import ast
import shlex
import warnings
from collections.abc import Callable, Sequence
from pathlib import Path

from devops_cli.config.constants import (
    CONST_ALLOWED_CRITERIA_BINARIES,
    CONST_ALLOWED_GIT_SUBCOMMANDS,
    CONST_DISALLOWED_SHELL_TOKENS,
    CONST_FORBIDDEN_FIND_ACTIONS,
    CONST_FORBIDDEN_PYTHON_CRITERIA_MODULES,
    CONST_IMPORT_BY_NAME_CALLS,
    CONST_PYTEST_MODULES,
    CONST_PYTEST_RUNNER_FUNCTIONS,
    CONST_PYTHON_CRITERIA_BINARIES,
)


def _repo_root(directory: Path) -> Path | None:
    for candidate in (directory, *directory.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def reviewed_tree(target: Path) -> Path:
    """The tree a review of `target` reads: the checkout holding it, or outside one its directory.

    Everything inside it is the reviewed tree's to write, so nothing a review trusts may come
    from there, unless it is devops-cli's own repository (#972). A file target counts its whole
    checkout, not only its folder.
    """
    resolved = target.resolve()
    directory = resolved if resolved.is_dir() else resolved.parent
    return _repo_root(directory) or directory


# ── Executable Verification Criteria Sandbox ─────────────────────────────────


def _check_shell_tokens(args: list[str]) -> str | None:
    is_py = bool(args and args[0] in CONST_PYTHON_CRITERIA_BINARIES)
    for arg in args:
        if arg in CONST_DISALLOWED_SHELL_TOKENS:
            return f"Command contains forbidden shell operator: {arg!r}"
        if any(c in arg for c in ("`", "$(")):
            return "Command contains forbidden command substitution or shell expansion"
        if not is_py and any(c in arg for c in (">", "<", "|", ";", "&")):
            return f"Command argument contains forbidden shell character: {arg!r}"
    return None


def _check_git_subcommand(args: list[str]) -> str | None:
    subcmd: str | None = None
    for arg in args[1:]:
        if not arg.startswith("-"):
            subcmd = arg
            break
    if not subcmd or subcmd not in CONST_ALLOWED_GIT_SUBCOMMANDS:
        return f"Git subcommand {subcmd!r} is not in allowed read-only subcommands"
    return None


def _is_safe_ast_node(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return not any(
            alias.name.split(".")[0] in CONST_FORBIDDEN_PYTHON_CRITERIA_MODULES
            for alias in node.names
        )
    if isinstance(node, ast.ImportFrom):
        mod = node.module.split(".")[0] if node.module else ""
        return mod not in CONST_FORBIDDEN_PYTHON_CRITERIA_MODULES
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in {"exec", "eval", "open"}:
            return False
        if isinstance(func, ast.Attribute) and func.attr in {
            "remove",
            "unlink",
            "rmdir",
            "mkdir",
            "rename",
            "system",
            "popen",
            "spawn",
        }:
            return False
    return True


def _is_pytest_module(name: str) -> bool:
    """Whether a module is pytest, its implementation package `_pytest`, or one of theirs."""
    return name.partition(".")[0] in CONST_PYTEST_MODULES


def _imports_pytest_by_name(node: ast.AST) -> bool:
    """Whether a call imports a pytest module by its name as a string, as in
    `__import__('pytest')` or `importlib.import_module('_pytest.config')`."""
    if not isinstance(node, ast.Call) or not node.args:
        return False
    func, name = node.func, node.args[0]
    called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
    return (
        called in CONST_IMPORT_BY_NAME_CALLS
        and isinstance(name, ast.Constant)
        and isinstance(name.value, str)
        and _is_pytest_module(name.value)
    )


def _reaches_pytest(node: ast.expr, pytest_names: set[str]) -> bool:
    """Whether an attribute chain starts at a pytest module: a name the script binds to one, or
    a call that imports one by its name."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return (isinstance(node, ast.Name) and node.id in pytest_names) or _imports_pytest_by_name(node)


def _names_pytest_runner(node: ast.AST, pytest_names: set[str]) -> bool:
    """Whether a node imports pytest's test runner, or refers to it through a pytest module."""
    if isinstance(node, ast.ImportFrom):
        return (
            node.module is not None
            and _is_pytest_module(node.module)
            and any(alias.name in CONST_PYTEST_RUNNER_FUNCTIONS | {"*"} for alias in node.names)
        )
    return (
        isinstance(node, ast.Attribute)
        and node.attr in CONST_PYTEST_RUNNER_FUNCTIONS
        and _reaches_pytest(node.value, pytest_names)
    )


def _pytest_names(nodes: list[ast.AST]) -> set[str]:
    """The names a script binds to pytest modules: `pytest` and `_pytest` themselves, and what it
    imports them or their submodules as (`import pytest as p`, `from _pytest import config`)."""
    names = set(CONST_PYTEST_MODULES)
    for node in nodes:
        if isinstance(node, ast.Import):
            names.update(
                alias.asname
                for alias in node.names
                if alias.asname and _is_pytest_module(alias.name)
            )
        elif isinstance(node, ast.ImportFrom) and node.module and _is_pytest_module(node.module):
            names.update(alias.asname or alias.name for alias in node.names)
    return names


def _starts_pytest(tree: ast.AST) -> bool:
    """Whether a script reaches pytest's test runner (`pytest.main`, `from pytest import main`,
    `from _pytest.config import main`, `__import__('pytest').main`), under any name it imports a
    pytest module as. Importing pytest for `pytest.raises` is fine.

    Only names the script spells out are read: one it builds at run time
    (`getattr(pytest, 'ma' + 'in')`) or a module run by name (`runpy`) is not seen."""
    nodes = list(ast.walk(tree))
    pytest_names = _pytest_names(nodes)
    return any(_names_pytest_runner(node, pytest_names) for node in nodes)


def _check_python_script(script: str) -> str | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(script)
    except SyntaxError as exc:
        return f"SyntaxError in python script: {exc}"
    for node in ast.walk(tree):
        if not _is_safe_ast_node(node):
            return "Python script contains forbidden module or mutating call"
    if _starts_pytest(tree):
        return "Python script runs pytest; a criterion asserts on the cited code itself"
    return None


def python_invocation(args: Sequence[str]) -> tuple[str, str] | None:
    """What a `python -c <script>` or `python -m <module>` command runs: the option, and the
    script or module; None for any other command.

    Python reads its own options up to the first `-c` or `-m`, inside a cluster too, and passes
    the rest to the script or module: `python -Bc pass -c <script>` and `python -m X -c <script>`
    never run `<script>`. Only `-c` or `-m` as the first argument is read, so the criteria
    validator checks what Python runs.
    """
    if (
        len(args) < 3
        or Path(args[0]).name not in CONST_PYTHON_CRITERIA_BINARIES
        or args[1] not in {"-c", "-m"}
    ):
        return None
    return args[1], args[2]


def _check_python_command(args: list[str]) -> str | None:
    # Only a leading `-c` or `-m` is read: one later in the command, or inside an
    # option cluster such as `-Bc`, would leave unchecked what Python runs.
    invocation = python_invocation(args)
    if invocation is None:
        return (
            "A python criterion is `python -c <script>` or `python -m <module>`, "
            "with -c or -m as its first argument"
        )
    option, argument = invocation
    if option == "-c":
        return _check_python_script(argument)
    if argument.partition(".")[0] in CONST_FORBIDDEN_PYTHON_CRITERIA_MODULES:
        return "Forbidden module after -m"
    if _is_pytest_module(argument):
        return "Python module pytest runs tests; a criterion asserts on the cited code itself"
    return None


def _check_find_actions(args: list[str]) -> str | None:
    action = next((arg for arg in args[1:] if arg in CONST_FORBIDDEN_FIND_ACTIONS), None)
    if action is None:
        return None
    return f"find action {action!r} runs a command or writes a file; a criterion only searches"


# The checks an allowlisted binary's arguments must pass, by the binary's name.
_ARGUMENT_CHECKS: dict[str, Callable[[list[str]], str | None]] = {
    "find": _check_find_actions,
    "git": _check_git_subcommand,
    **dict.fromkeys(CONST_PYTHON_CRITERIA_BINARIES, _check_python_command),
}


def validate_criteria_command(command: str) -> tuple[bool, str | None, list[str] | None]:
    """Validate whether a command belongs to the closed read-only allowlist."""
    cmd_str = command.strip()
    if not cmd_str:
        return False, "Command string is empty", None

    try:
        args = shlex.split(cmd_str)
    except ValueError as exc:
        return False, f"Malformed command syntax: {exc}", None

    if not args:
        return False, "Command has no tokens", None

    if token_err := _check_shell_tokens(args):
        return False, token_err, None

    binary = Path(args[0]).name
    if binary not in CONST_ALLOWED_CRITERIA_BINARIES:
        return False, f"Binary {binary!r} is not in allowed criteria binaries", None

    if (check := _ARGUMENT_CHECKS.get(binary)) and (argument_err := check(args)):
        return False, argument_err, None

    return True, None, args
