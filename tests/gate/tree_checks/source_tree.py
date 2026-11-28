"""Whole-source hygiene and seam checks moved into `test-tree` (#4890)."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path

from tests.support.paths import REPO_ROOT
from tests.support.trees import ParsedTreeMap, parse_python_file, tree_guard

_STRUCTURED_OUTPUT_MODULES = frozenset(
    {"devops_cli/ai/client/structured.py", "devops_cli/ai/schema_reflection.py"}
)
_SCHEMA_REFLECTION_CALLS = frozenset(
    {"extract_schema_reflection", "build_schema_reflection_message"}
)
_ORIGIN_LOOKUP = ("devops_cli/core/repo.py", "get_repo_origin_name")
_SETTINGS_MODULE = "devops_cli/config/settings.py"
_CONFIG_PACKAGE = "devops_cli/config/"
_DEFAULTS_MODULE = "devops_cli.config.defaults"
_PYTEST_CURRENT_TEST = "PYTEST_CURRENT_TEST"
_MOCK_ATTRIBUTES = frozenset(
    {
        "mock_calls",
        "call_count",
        "call_args",
        "call_args_list",
        "method_calls",
        "assert_called",
        "assert_called_once",
        "assert_called_with",
        "assert_called_once_with",
        "assert_any_call",
        "assert_has_calls",
        "assert_not_called",
    }
)


def _called_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _field_default_expressions(value: ast.expr) -> list[ast.expr]:
    """Expressions supplying a settings field's default."""
    if not (isinstance(value, ast.Call) and _called_name(value) == "Field"):
        return [value]
    return [*value.args[:1]] + [
        keyword.value for keyword in value.keywords if keyword.arg in ("default", "default_factory")
    ]


def _setting_default_names(settings_tree: ast.Module) -> frozenset[str]:
    """Names imported from `config/defaults.py` used as settings field defaults."""
    imported = {
        alias.asname or alias.name
        for node in settings_tree.body
        if isinstance(node, ast.ImportFrom) and node.module == _DEFAULTS_MODULE
        for alias in node.names
    }
    return frozenset(
        name.id
        for cls in ast.walk(settings_tree)
        if isinstance(cls, ast.ClassDef)
        for field in cls.body
        if isinstance(field, ast.AnnAssign) and field.value is not None
        for expression in _field_default_expressions(field.value)
        for name in ast.walk(expression)
        if isinstance(name, ast.Name) and name.id in imported
    )


def _setting_default_reads_outside_config(trees: Mapping[Path, ast.Module]) -> list[str]:
    """Places outside `config/` reading a setting's default constant directly."""
    src = (REPO_ROOT / "src").resolve()
    names = _setting_default_names(trees[src / _SETTINGS_MODULE])
    reads: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        if rel.startswith(_CONFIG_PACKAGE):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
                "devops_cli.config"
            ):
                reads.extend(f"{rel}:{node.lineno} {a.name}" for a in node.names if a.name in names)
            elif isinstance(node, ast.Attribute) and node.attr in names:
                reads.append(f"{rel}:{node.lineno} {node.attr}")
    return sorted(reads)


def _origin_lookup_root_default(trees: Mapping[Path, ast.Module]) -> str:
    """Default of the root parameter of the origin lookup, `missing`, or empty string."""
    rel, name = _ORIGIN_LOOKUP
    tree = trees[(REPO_ROOT / "src").resolve() / rel]
    function = next(
        (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None
    )
    if function is None:
        return "missing"
    positional = [*function.args.posonlyargs, *function.args.args]
    if positional and len(function.args.defaults) == len(positional):
        return ast.unparse(function.args.defaults[0])
    return ""


def _schema_reflection_calls_outside(
    trees: Mapping[Path, ast.Module], allowed: frozenset[str]
) -> list[str]:
    src = (REPO_ROOT / "src").resolve()
    calls: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        if rel in allowed:
            continue
        calls.extend(
            f"{rel}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _called_name(node) in _SCHEMA_REFLECTION_CALLS
        )
    return sorted(calls)


def _reports_of_a_devops_error(node: ast.AST) -> list[tuple[int, str]]:
    """Lines where `node` reports a `DevOpsCLIError` directly."""
    if isinstance(node, ast.keyword) and node.arg == "exit_on":
        return [(node.value.lineno, "exit_on=")]
    if isinstance(node, ast.Name) and node.id == "exit_on_error":
        return [(node.lineno, "exit_on_error")]
    if not isinstance(node, ast.ExceptHandler) or node.name is None:
        return []
    exit_status = f"{node.name}.exit_code"
    return [
        (raised.lineno, f"typer.Exit({exit_status})")
        for raised in ast.walk(node)
        if isinstance(raised, ast.Raise)
        and raised.exc is not None
        and exit_status in ast.unparse(raised.exc)
    ]


def _reports_of_devops_errors_in_commands(trees: Mapping[Path, ast.Module]) -> list[str]:
    src = (REPO_ROOT / "src").resolve()
    found: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        if rel.startswith("devops_cli/commands/"):
            found.extend(
                f"{rel}:{line} {used}"
                for node in ast.walk(tree)
                for line, used in _reports_of_a_devops_error(node)
            )
    return sorted(found)


def _is_mock_import(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(
            alias.name == "unittest.mock" or alias.name.startswith("unittest.mock.")
            for alias in node.names
        )
    if isinstance(node, ast.ImportFrom):
        return bool(
            node.module == "unittest.mock"
            or (node.module is not None and node.module.startswith("unittest.mock."))
        )
    return False


def _mock_imports_in_src(trees: Mapping[Path, ast.Module]) -> list[str]:
    src = (REPO_ROOT / "src").resolve()
    found: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        for node in ast.walk(tree):
            if _is_mock_import(node) and hasattr(node, "lineno"):
                found.append(f"{rel}:{node.lineno}")
    return sorted(found)


def _pytest_current_test_reads(trees: Mapping[Path, ast.Module]) -> list[str]:
    src = (REPO_ROOT / "src").resolve()
    return sorted(
        f"{Path(path).resolve().relative_to(src).as_posix()}:{node.lineno}"
        for path, tree in trees.items()
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == _PYTEST_CURRENT_TEST
    )


def _function_identity_checks(trees: Mapping[Path, ast.Module]) -> list[str]:
    """Reads of attributes of `subprocess.run` directly or through `getattr`."""
    src = (REPO_ROOT / "src").resolve()
    return sorted(
        f"{Path(path).resolve().relative_to(src).as_posix()}:{node.lineno}"
        for path, tree in trees.items()
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Call)
            and _called_name(node) == "getattr"
            and node.args
            and ast.unparse(node.args[0]) == "subprocess.run"
        )
        or (isinstance(node, ast.Attribute) and ast.unparse(node.value) == "subprocess.run")
    )


def _probe_in_node(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call):
        name = _called_name(node)
        if name in ("hasattr", "getattr") and len(node.args) >= 2:
            arg1 = node.args[1]
            if isinstance(arg1, ast.Constant) and arg1.value in _MOCK_ATTRIBUTES:
                return f"probe of {arg1.value}"
    elif isinstance(node, ast.Compare):
        for comp in node.comparators:
            if isinstance(comp, ast.Constant) and comp.value == "unittest.mock":
                return "patch detection through unittest.mock"
    return None


def _mock_attribute_probes_in_src(trees: Mapping[Path, ast.Module]) -> list[str]:
    """Places in `src/` checking mock attributes or detecting `unittest.mock` (#1309, #1336)."""
    src = (REPO_ROOT / "src").resolve()
    violations: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        for node in ast.walk(tree):
            probe = _probe_in_node(node)
            if probe is not None:
                violations.append(f"{rel}:{node.lineno}: {probe} (docs/TESTING.md # Doubles)")
    return sorted(violations)


def _unreachable_calls_in_src(trees: Mapping[Path, ast.Module]) -> list[str]:
    """Places in `src/` calling `unreachable(...)` (#1336)."""
    src = (REPO_ROOT / "src").resolve()
    violations: list[str] = []
    for path, tree in trees.items():
        rel = Path(path).resolve().relative_to(src).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _called_name(node) == "unreachable":
                violations.append(
                    f"{rel}:{node.lineno}: call to unreachable() (docs/TESTING.md # Doubles)"
                )
    return sorted(violations)


def _time_sleep_calls_in_src(trees: Mapping[Path, ast.Module]) -> list[str]:
    """Places in `src/` outside `clock.py` calling `time.sleep(...)` (#4669)."""
    src = (REPO_ROOT / "src").resolve()
    clock_file = (src / "devops_cli" / "core" / "clock.py").resolve()
    violations: list[str] = []
    for path, tree in trees.items():
        resolved = Path(path).resolve()
        if resolved == clock_file:
            continue
        rel = resolved.relative_to(src).as_posix()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "time"
                and node.func.attr == "sleep"
            ):
                violations.append(f"{rel}:{node.lineno}")
    return sorted(violations)


def check_commands_leave_the_report_of_a_devops_error_to_the_exit_seam(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """No command under `src/devops_cli/commands/` reports or catches a `DevOpsCLIError` on exit (#2497)."""
    assert _reports_of_devops_errors_in_commands(parsed_source_trees) == []


def check_a_default_that_backs_a_setting_is_read_through_the_settings(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """A default backing a setting is imported and read through settings outside `config/` (#2447)."""
    assert _setting_default_reads_outside_config(parsed_source_trees) == []


def check_one_path_validates_a_structured_reply_and_reflects_its_errors(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """Only the structured reply and schema-reflection modules call reflection helpers (#1003)."""
    assert _schema_reflection_calls_outside(parsed_source_trees, _STRUCTURED_OUTPUT_MODULES) == []


def check_the_origin_lookup_takes_its_repository_root_from_the_caller(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """`get_repo_origin_name` requires its repository root with no cwd default (#2127)."""
    assert _origin_lookup_root_default(parsed_source_trees) == ""


def check_no_mock_imports_in_src(parsed_source_trees: ParsedTreeMap) -> None:
    """Product code under `src/` never imports `unittest.mock` (#1328)."""
    assert _mock_imports_in_src(parsed_source_trees) == []


def check_product_code_never_reads_pytest_current_test(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """No module under `src/` names `PYTEST_CURRENT_TEST` (#1333)."""
    assert _pytest_current_test_reads(parsed_source_trees) == []


def check_product_code_does_not_tell_a_replaced_subprocess_run_from_the_stdlib_one(
    parsed_source_trees: ParsedTreeMap,
) -> None:
    """Product code routes through the active process runner without probing `subprocess.run` (#1333)."""
    assert _function_identity_checks(parsed_source_trees) == []


def check_no_mock_attribute_probes_in_src(parsed_source_trees: ParsedTreeMap) -> None:
    """Product code under `src/` never probes mock attributes or detects `unittest.mock` (#1336)."""
    assert _mock_attribute_probes_in_src(parsed_source_trees) == []


def check_no_unreachable_calls_in_src(parsed_source_trees: ParsedTreeMap) -> None:
    """Product code under `src/` never calls the interim `unreachable()` marker (#1336)."""
    tree_guard(parsed_source_trees)
    assert _unreachable_calls_in_src(parsed_source_trees) == []


_INTERNAL_PATCH_CEILING = 375
_PRIVATE_IMPORT_CEILING = 428
_PATCH_FREE_COMMAND_TEST_DIRECTORIES = ("tests/commands", "tests/invariants")
_PATCH_CALLS = frozenset({"patch", "setattr"})


def _string_patches_of_devops_cli(tree: ast.Module) -> list[tuple[int, str]]:
    """The line and target of patch and setattr calls whose first argument is a string
    that names a devops_cli module, class, function, or attribute (#1336)."""
    patches: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and _called_name(node) in _PATCH_CALLS
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
            and node.args[0].value.split(".")[0] == "devops_cli"
        ):
            patches.append((node.lineno, node.args[0].value))
    return patches


def find_devops_cli_string_patches(
    test_file: Path, repo_root: Path = REPO_ROOT, *, tree: ast.Module | None = None
) -> list[str]:
    """Find string patches of devops_cli in a test file (#1336)."""
    rel = test_file.relative_to(repo_root).as_posix()
    parsed = tree if tree is not None else parse_python_file(test_file)
    return [
        f"{rel}:{line}: patch('{target}') (docs/TESTING.md # Doubles)"
        for line, target in _string_patches_of_devops_cli(parsed)
    ]


def _private_devops_cli_import_aliases(node: ast.AST) -> list[tuple[int, str, str]]:
    if not (
        isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("devops_cli")
    ):
        return []
    return [
        (node.lineno, alias.name, node.module) for alias in node.names if alias.name.startswith("_")
    ]


def find_private_devops_cli_imports(
    directory: Path,
    repo_root: Path = REPO_ROOT,
    *,
    trees: Mapping[Path, ast.Module] | None = None,
) -> list[str]:
    """Find any import from devops_cli of a name starting with '_' in directory (#1336)."""
    violations: list[str] = []
    if trees is None:
        items: list[tuple[Path, ast.Module]] = []
        for path in sorted(directory.rglob("*.py")):
            try:
                items.append((path, parse_python_file(path)))
            except Exception:
                continue
    else:
        dir_resolved = directory.resolve()
        items = [
            (path, tree)
            for path, tree in sorted(trees.items())
            if dir_resolved in path.resolve().parents
        ]
    for path, tree in items:
        rel = path.relative_to(repo_root).as_posix()
        for node in ast.walk(tree):
            for lineno, name, module in _private_devops_cli_import_aliases(node):
                violations.append(
                    f"{rel}:{lineno}: private import {name} from {module} (docs/TESTING.md # Doubles)"
                )
    return violations


def find_module_level_cli_runners(
    directory: Path,
    repo_root: Path = REPO_ROOT,
    *,
    trees: Mapping[Path, ast.Module] | None = None,
) -> list[str]:
    """Find any module-level CliRunner() assignment in directory (#1336)."""
    violations: list[str] = []
    if trees is None:
        items: list[tuple[Path, ast.Module]] = []
        for path in sorted(directory.rglob("*.py")):
            try:
                items.append((path, parse_python_file(path)))
            except Exception:
                continue
    else:
        dir_resolved = directory.resolve()
        items = [
            (path, tree)
            for path, tree in sorted(trees.items())
            if dir_resolved in path.resolve().parents
        ]
    for path, tree in items:
        rel = path.relative_to(repo_root).as_posix()
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Call)
                and _called_name(node.value) == "CliRunner"
            ):
                violations.append(
                    f"{rel}:{node.lineno}: module-level CliRunner (docs/TESTING.md # CLI tests)"
                )
    return violations


def check_no_direct_time_sleep_stays_in_src(parsed_source_trees: ParsedTreeMap) -> None:
    """Every wait in `src/` outside `clock.py` calls the clock seam, not `time.sleep` (#4669)."""
    assert _time_sleep_calls_in_src(parsed_source_trees) == []


def check_command_and_invariant_tests_patch_no_devops_cli_name(
    parsed_test_trees: ParsedTreeMap,
) -> None:
    """No test of tests/commands/ or tests/invariants/ patches a name inside devops-cli (#1336, #4086)."""
    prefixes = tuple(f"{directory}/" for directory in _PATCH_FREE_COMMAND_TEST_DIRECTORIES)
    violations = [
        violation
        for path, tree in sorted(parsed_test_trees.items())
        if path.relative_to(REPO_ROOT).as_posix().startswith(prefixes)
        for violation in find_devops_cli_string_patches(path, tree=tree)
    ]
    assert violations == []


def check_invariants_import_no_private_devops_cli_names(
    parsed_test_trees: ParsedTreeMap,
) -> None:
    """Invariant tests import only public devops_cli names (#1336)."""
    assert (
        find_private_devops_cli_imports(REPO_ROOT / "tests" / "invariants", trees=parsed_test_trees)
        == []
    )


def check_invariants_bind_no_module_level_cli_runner(
    parsed_test_trees: ParsedTreeMap,
) -> None:
    """Invariant tests bind no module-level CliRunner (#1336)."""
    assert (
        find_module_level_cli_runners(REPO_ROOT / "tests" / "invariants", trees=parsed_test_trees)
        == []
    )


def check_tests_hold_at_most_the_recorded_internal_patches(
    parsed_test_trees: ParsedTreeMap,
) -> None:
    """The string patches of devops-cli names over all of `tests/` only fall (#5248)."""
    patches = [
        violation
        for path, tree in sorted(parsed_test_trees.items())
        for violation in find_devops_cli_string_patches(path, tree=tree)
    ]
    assert len(patches) <= _INTERNAL_PATCH_CEILING


def check_tests_hold_at_most_the_recorded_private_imports(
    parsed_test_trees: ParsedTreeMap,
) -> None:
    """The private imports from devops-cli over all of `tests/` only fall (#5248)."""
    assert (
        len(find_private_devops_cli_imports(REPO_ROOT / "tests", trees=parsed_test_trees))
        <= _PRIVATE_IMPORT_CEILING
    )
