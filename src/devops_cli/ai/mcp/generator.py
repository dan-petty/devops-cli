"""Dynamic FastMCP tool generation from Typer/Click CLI command metadata."""

from __future__ import annotations

import inspect
import types
from collections.abc import Callable
from enum import Enum
from functools import cache
from pathlib import Path, PurePath
from typing import Annotated, Any, Final, Literal, get_args, get_origin

from fastmcp import FastMCP
from pydantic import Field

from devops_cli.config.constants import (
    CONST_MCP_EAGER_DOMAINS,
    CONST_MCP_EXPOSURE_TABLE,
    CONST_MCP_LAZY_DOMAINS,
    CONST_MCP_WITHHELD_TAG,
)
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE
from devops_cli.core.command_resolver import module_click_command
from devops_cli.docs.generator import _clean_text
from devops_cli.lang import HELP
from devops_cli.main import _COMMAND_SPECS

_IGNORED_PARAM_NAMES: frozenset[str] = frozenset({"help", "install_completion", "show_completion"})
# `watch` and `follow` run until a person stops the command, so a tool call that sets one holds
# the client until the tool timeout and then fails (#9786). The command keeps both options.
_GLOBALLY_DENIED_PARAM_NAMES: frozenset[str] = frozenset({"watch", "follow"})
# The most characters of a `repo` option of a GitHub tool. The role endpoints use the same bound
# (`src/devops_cli/ai/mcp/remote.py`).
REPO_MAX_LENGTH: Final = 200
_JSON_PARAM_NAMES: frozenset[str] = frozenset({"format", "output_format", "json"})
_INTEGER_ID_PARAM_NAMES: frozenset[str] = frozenset(
    {"number", "pr_number", "issue_number", "run_id"}
)
# The description of an option in the schema of a tool, where the help text of the command does not
# fit a model that calls the tool. The command keeps its own help text for a person. The key is the
# command path and the option name.
_PARAM_DESCRIPTIONS: dict[tuple[tuple[str, ...], str], str] = {
    (("ai", "benchmark"), "models"): HELP.mcp.benchmark_models,
}

# The options of a command that its MCP tool publishes. A command lists an option here when the
# other options are for a person at the command line. A URL option is input from the model that
# calls the tool, so the tool does not publish it. The tool queries the service that the
# configuration names. A `denied` set names options that the tool never publishes, whether an
# `allowed` set exists or not: it covers a free-text option that copies a value into an
# environment, a file or a store, which a model could fill with a secret (#3230).
_PATH_PARAM_RESTRICTIONS: dict[tuple[str, ...], dict[str, Any]] = {
    ("telemetry", "profile"): {
        "allowed": frozenset({"trace_id"}),
        "required": frozenset({"trace_id"}),
    },
    # Text-only comment bodies for remote callers: no `--body-file` or stdin (#4855).
    ("pr", "comment"): {
        "allowed": frozenset({"number", "body", "repo", "dry_run"}),
        "required": frozenset({"body"}),
    },
    ("gh", "issue", "comment"): {
        "allowed": frozenset({"number", "body", "repo", "dry_run"}),
        "required": frozenset({"body"}),
    },
    # Issue writes stay narrow: no body_file, project, recover, editor, or web (#5226).
    ("gh", "issue", "create"): {
        "allowed": frozenset(
            {"title", "body", "assignee", "milestone", "label", "repo", "dry_run"}
        ),
        "required": frozenset(),
    },
    ("gh", "issue", "edit"): {
        "allowed": frozenset(
            {
                "number",
                "title",
                "body",
                "milestone",
                "remove_milestone",
                "add_label",
                "remove_label",
                "add_assignee",
                "remove_assignee",
                "repo",
                "dry_run",
            }
        ),
        "required": frozenset({"number"}),
    },
    ("gh", "issue", "close"): {
        "allowed": frozenset(
            {"number", "reason", "duplicate_of", "comment", "confirm", "repo", "dry_run"}
        ),
        "required": frozenset({"number"}),
    },
    # Read-only pass-through flags; `-w/--web` omitted and `-L` capped at 100 (#4848).
    ("gh", "issue", "view"): {
        "allowed": frozenset(
            {"number", "comments", "json_fields", "jq_expr", "template", "repo", "dry_run"}
        ),
        "required": frozenset({"number"}),
    },
    ("gh", "issue", "list"): {
        "allowed": frozenset(
            {
                "repo",
                "state",
                "author",
                "assignee",
                "mention",
                "app",
                "issue_type",
                "milestone",
                "label",
                "search",
                "json_fields",
                "jq_expr",
                "template",
                "limit",
                "dry_run",
            }
        ),
        "required": frozenset(),
        "bounds": {
            "limit": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE},
            "repo": {"max_length": REPO_MAX_LENGTH},
            "state": {"max_length": 32},
            "author": {"max_length": 200},
            "assignee": {"max_length": 200},
            "mention": {"max_length": 200},
            "app": {"max_length": 200},
            "issue_type": {"max_length": 200},
            "milestone": {"max_length": 200},
            "search": {"max_length": 512},
            "json_fields": {"max_length": 512},
            "jq_expr": {"max_length": 512},
            "template": {"max_length": 512},
        },
    },
    ("pr", "list"): {
        "allowed": frozenset(
            {
                "state",
                "limit",
                "author",
                "assignee",
                "label",
                "draft",
                "app",
                "search",
                "head",
                "base",
                "json_fields",
                "jq_expr",
                "template",
                "repo",
                "dry_run",
            }
        ),
        "required": frozenset(),
        "bounds": {
            "limit": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE},
            "state": {"max_length": 32},
            "author": {"max_length": 200},
            "assignee": {"max_length": 200},
            "app": {"max_length": 200},
            "search": {"max_length": 512},
            "head": {"max_length": 200},
            "base": {"max_length": 200},
            "json_fields": {"max_length": 512},
            "jq_expr": {"max_length": 512},
            "template": {"max_length": 512},
            "repo": {"max_length": REPO_MAX_LENGTH},
        },
    },
    ("pr", "diff"): {
        "allowed": frozenset(
            {"number", "name_only", "patch", "exclude", "color", "repo", "dry_run"}
        ),
        "required": frozenset({"number"}),
        "bounds": {"color": {"max_length": 32}, "repo": {"max_length": REPO_MAX_LENGTH}},
    },
    ("pr", "checks"): {
        "allowed": frozenset(
            {"number", "json_fields", "jq_expr", "template", "required", "repo", "dry_run"}
        ),
        "required": frozenset({"number"}),
        "bounds": {
            "json_fields": {"max_length": 512},
            "jq_expr": {"max_length": 512},
            "template": {"max_length": 512},
            "repo": {"max_length": REPO_MAX_LENGTH},
        },
    },
    # Read-only pass-through flags for status, label list, and secret list (#5228).
    ("gh", "status"): {
        "allowed": frozenset({"org", "exclude", "json_fields", "jq_expr", "template", "dry_run"}),
        "required": frozenset(),
    },
    ("gh", "label", "list"): {
        "allowed": frozenset(
            {
                "repo",
                "search",
                "sort",
                "order",
                "limit",
                "json_fields",
                "jq_expr",
                "template",
                "dry_run",
            }
        ),
        "required": frozenset(),
        "bounds": {"limit": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE}},
    },
    ("gh", "secret", "list"): {
        "allowed": frozenset(
            {
                "repo",
                "environment",
                "org",
                "app",
                "json_fields",
                "jq_expr",
                "template",
                "dry_run",
            }
        ),
        "required": frozenset(),
    },
    # Run read commands mirror `gh run list` and `gh run view` allowlists (#8468).
    ("gh", "run", "list"): {
        "allowed": frozenset(
            {
                "limit",
                "branch",
                "workflow",
                "status",
                "json_fields",
                "jq_expr",
                "repo",
                "dry_run",
            }
        ),
        "required": frozenset(),
        "bounds": {
            "limit": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE},
            "branch": {"max_length": 200},
            "workflow": {"max_length": 200},
            "status": {"max_length": 64},
            "json_fields": {"max_length": 512},
            "jq_expr": {"max_length": 512},
            "repo": {"max_length": REPO_MAX_LENGTH},
        },
    },
    ("gh", "run", "view"): {
        "allowed": frozenset(
            {
                "run_id",
                "log_failed",
                "full_log",
                "job",
                "json_fields",
                "jq_expr",
                "attempt",
                "exit_status",
                "repo",
                "dry_run",
            }
        ),
        "required": frozenset({"run_id"}),
        "bounds": {
            "job": {"max_length": 200},
            "json_fields": {"max_length": 512},
            "jq_expr": {"max_length": 512},
            "attempt": {"ge": 1, "le": DEFAULT_GH_REST_PER_PAGE},
            "repo": {"max_length": REPO_MAX_LENGTH},
        },
    },
    # No `root`: the tools read the repository of the server's working directory.
    ("research", "advisories"): {"allowed": frozenset(), "required": frozenset()},
    ("research", "inventory"): {"allowed": frozenset(), "required": frozenset()},
    ("valkey", "ping"): {"allowed": frozenset(), "required": frozenset()},
    ("valkey", "stats"): {"allowed": frozenset(), "required": frozenset()},
    ("valkey", "info"): {"allowed": frozenset({"section"}), "required": frozenset()},
    ("valkey", "get"): {"allowed": frozenset({"key"}), "required": frozenset()},
    ("sandbox", "deploy"): {"denied": frozenset({"env"})},
    # An option that acts only with `watch` or `follow` does nothing once the option is gone.
    ("argo", "cd", "applications", "list"): {"denied": frozenset({"interval"})},
    ("argo", "cd", "applications", "get"): {"denied": frozenset({"interval"})},
    ("review", "path"): {"denied": frozenset({"debounce_ms"})},
    ("valkey", "flush"): {
        "allowed": frozenset({"all_databases", "dry_run"}),
        "required": frozenset(),
    },
    ("ai", "prewarm"): {
        "allowed": frozenset(
            {"model", "keep_alive", "all_nodes", "evict", "output_format", "json_output"}
        ),
        "required": frozenset(),
    },
    # No `output`, `document` or `code`: a path that the model chose would make the command write
    # a file or read one (#2704). The tool prints its report and ranks the built-in corpus.
    ("ai", "benchmark"): {
        "allowed": frozenset(
            {
                "models",
                "provider",
                "benchmark_type",
                "tasks_filter",
                "concurrency",
                "format_type",
                "dry_run",
                "explain",
                "samples",
            }
        ),
        "required": frozenset(),
    },
    # No `output_path`: the command prints its graph, so the model needs no file.
    ("ai", "ast", "graph"): {
        "allowed": frozenset({"target_dir", "max_files", "fmt"}),
        "required": frozenset(),
    },
    # No `output_file`: the command prints its report, so the model needs no file.
    ("scan", "sbom"): {
        "allowed": frozenset({"target", "format_type"}),
        "required": frozenset(),
    },
    ("scan", "aibom"): {
        "allowed": frozenset({"target", "format_type"}),
        "required": frozenset(),
    },
    # No `sarif`: the command prints its findings, so the model needs no file (#3235).
    ("scan", "injection"): {
        "allowed": frozenset(
            {
                "target",
                "min_severity",
                "fail_on",
                "output_format",
                "json_output",
            }
        ),
        "required": frozenset(),
    },
    # No `decline` or `confirm`: they write the decline of a group to GitHub. The tool runs the plan
    # path only, which writes the local plan file and nothing on GitHub (#3745).
    ("roadmap", "consolidate"): {
        "allowed": frozenset({"repo", "ref", "limit", "dry_run"}),
        "required": frozenset(),
    },
    # No `phase` or `work`: phased execution is for the cluster pod WorkflowTemplate (#10265).
    ("roadmap", "refine"): {
        "allowed": frozenset({"repo", "source", "item", "job_item", "limit", "dry_run", "confirm"}),
        "required": frozenset(),
    },
    # No `output`: the command appends to the configured feedback dataset, so a path that the
    # model gives would make it write a file (#3480).
    ("review", "export-feedback"): {
        "allowed": frozenset({"reviews_dir", "status", "dry_run"}),
        "required": frozenset(),
    },
    # No `store`: read-only OpenSpec commands operate on the local workspace (#5227).
    ("openspec", "validate"): {
        "allowed": frozenset(
            {
                "item",
                "all_items",
                "changes",
                "specs",
                "archived",
                "report",
                "item_type",
                "strict",
                "json_output",
                "concurrency",
                "no_interactive",
                "dry_run",
            }
        ),
        "required": frozenset(),
    },
    ("openspec", "list"): {
        "allowed": frozenset(
            {
                "specs",
                "changes",
                "archived",
                "all_items",
                "sort",
                "json_output",
                "dry_run",
            }
        ),
        "required": frozenset(),
    },
    # No `out`: a path that the model gives would make the command write a file (#3235).
    ("tf", "plan"): {
        "allowed": frozenset({"directory", "var_file", "destroy", "dry_run"}),
        "required": frozenset(),
    },
    # No `output`: the command prints the stream, so the model needs no file.
    ("k8s", "security-stream"): {
        "allowed": frozenset(
            {
                "namespace",
                "label",
                "severity",
                "tail",
                "simulate",
                "dry_run",
                "output_format",
                "json_output",
            }
        ),
        "required": frozenset(),
    },
    # No `cert_path` or `key_path`: the command reads the certificate from its configured store.
    ("k8s", "create-tls-secret"): {
        "allowed": frozenset({"secret_name", "namespace", "context", "dry_run"}),
        "required": frozenset({"secret_name"}),
    },
    # No `tls_dir`: the command reads the certificate from its configured store.
    ("k8s", "enable-tls"): {
        "allowed": frozenset({"context", "secret_name", "stack", "overwrite", "dry_run"}),
        "required": frozenset(),
    },
    # No `key_dir`: the command reads the keys from the configured SSH directory.
    ("ssh", "audit"): {
        "allowed": frozenset({"prefix", "all_projects"}),
        "required": frozenset(),
    },
    ("ssh", "status"): {"allowed": frozenset({"prefix"}), "required": frozenset()},
    ("ai", "gateway", "status"): {"allowed": frozenset({"provider"}), "required": frozenset()},
    ("ai", "gateway", "model", "info"): {
        "allowed": frozenset({"provider"}),
        "required": frozenset(),
    },
    ("ai", "gateway", "probe-backend"): {
        "allowed": frozenset({"backend"}),
        "required": frozenset(),
    },
    ("k8s", "logs"): {
        "allowed": frozenset(
            {
                "pod",
                "query_arg",
                "query",
                "container",
                "namespace",
                "tail",
                "limit",
                "since",
                "dry_run",
            }
        ),
        "required": frozenset(),
    },
    ("vault", "health"): {"allowed": frozenset({"dry_run"}), "required": frozenset()},
    # No `show`: it prints the secret in plain text, and a tool never returns a credential (#3222).
    ("vault", "read"): {
        "allowed": frozenset({"path", "key", "dry_run"}),
        "required": frozenset(),
    },
}


@cache
def resolve_click_command(path: tuple[str, ...]) -> Any:
    """Resolve Click command object corresponding to a command path tuple."""
    top_name = path[0]
    spec = _COMMAND_SPECS.get(top_name)
    if not spec:
        raise LookupError(f"Unknown root command '{top_name}'")
    top_cmd = module_click_command(spec[0])
    if top_cmd is None:
        raise LookupError(f"Could not load module for '{top_name}'")
    curr = top_cmd
    curr_name = top_name
    for seg in path[1:]:
        if not hasattr(curr, "resolve_command"):
            raise LookupError(f"Command '{curr_name}' has no subcommands")
        ctx = curr.make_context(curr_name, [seg], resilient_parsing=True)
        sub_name, sub_cmd, _ = curr.resolve_command(ctx, [seg])
        if sub_cmd is None:
            raise LookupError(f"Unknown subcommand '{seg}' under '{curr_name}'")
        curr = sub_cmd
        curr_name = sub_name
    return curr


def reset_click_command_cache() -> None:
    """Clear the cached Click command resolutions."""
    resolve_click_command.cache_clear()


def _is_sequence_param(param: Any) -> bool:
    """Determine whether parameter accepts multiple values."""
    return bool(getattr(param, "multiple", False) or getattr(param, "nargs", 1) != 1)


def _deduce_parameter_type(param: Any) -> Any:
    """Map Click parameter type to appropriate Python type annotation."""
    param_type = getattr(param, "type", None)
    type_name = type(param_type).__name__ if param_type is not None else ""
    td = getattr(param, "type_descriptor", None)
    ann = td.annotation if td is not None else None
    origin = get_origin(ann)
    args = get_args(ann)
    elem = args[0] if origin is list and args else ann

    py_type: Any
    if isinstance(elem, type) and issubclass(elem, Enum):
        choices = tuple(e.value for e in elem)
        py_type = Literal.__getitem__(choices)
    elif "Bool" in type_name or getattr(param, "is_flag", False) or elem is bool:
        py_type = bool
    elif "Int" in type_name or elem is int:
        py_type = int
    elif "Float" in type_name or elem is float:
        py_type = float
    else:
        py_type = str

    if _is_sequence_param(param):
        return types.GenericAlias(list, (py_type,))
    return py_type


def _normalize_default(default_val: Any) -> Any:
    """Convert default values into primitive JSON-serializable types.

    Absolute paths or paths within user home are sanitized to empty strings to avoid
    environment-dependent schema leakage and maintain deterministic documentation.
    """
    if default_val is None:
        return None
    if isinstance(default_val, (Path, PurePath)):
        return "" if default_val.is_absolute() else str(default_val)
    if isinstance(default_val, Enum):
        return default_val.value
    return default_val


def _build_parameter_field(
    param: Any,
    default_val: Any,
    is_required: bool = False,
    description: str | None = None,
    bounds: dict[str, int | float] | None = None,
) -> Any:
    """Construct Pydantic Field instance for Click parameter."""
    field_kwargs: dict[str, Any] = {
        "description": description or _clean_text(getattr(param, "help", None) or ""),
    }
    is_seq = _is_sequence_param(param)
    if not is_seq:
        min_val = getattr(param, "min", None)
        max_val = getattr(param, "max", None)
        if min_val is not None:
            field_kwargs["ge"] = min_val
        if max_val is not None:
            field_kwargs["le"] = max_val
        if bounds:
            field_kwargs.update(bounds)
        if param.name in _INTEGER_ID_PARAM_NAMES and "ge" not in field_kwargs:
            field_kwargs["ge"] = 1
            field_kwargs["strict"] = True
    if not is_required:
        field_kwargs["default"] = default_val
    return Field(**field_kwargs)


def _introspect_command_parameters(
    click_cmd: Any, format_json: bool, path: tuple[str, ...] = ()
) -> tuple[list[inspect.Parameter], dict[str, Any]]:
    """Generate inspect.Parameter list and typing annotations for a Click command."""
    parameters: list[inspect.Parameter] = []
    annotations: dict[str, Any] = {}
    restrictions = _PATH_PARAM_RESTRICTIONS.get(path)
    param_bounds = restrictions.get("bounds", {}) if restrictions else {}
    for p in click_cmd.params:
        if p.name in _IGNORED_PARAM_NAMES or p.name in _GLOBALLY_DENIED_PARAM_NAMES:
            continue
        if format_json and p.name in _JSON_PARAM_NAMES:
            continue
        if restrictions and (
            p.name in restrictions.get("denied", ())
            or p.name not in restrictions.get("allowed", {p.name})
        ):
            continue
        py_type = _deduce_parameter_type(p)
        default_val = _normalize_default(getattr(p, "default", None))
        is_required = bool(
            p.required or (restrictions and p.name in restrictions.get("required", ()))
        )
        field = _build_parameter_field(
            p,
            default_val,
            is_required,
            _PARAM_DESCRIPTIONS.get((path, p.name)),
            bounds=param_bounds.get(p.name),
        )
        ann: Any
        if is_required:
            param_default = inspect.Parameter.empty
            ann = Annotated.__getitem__((py_type, field))
        else:
            param_default = default_val
            ann_type = py_type if default_val is not None else py_type | None
            ann = Annotated.__getitem__((ann_type, field))
        annotations[p.name] = ann
        parameters.append(
            inspect.Parameter(
                p.name,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                default=param_default,
                annotation=ann,
            )
        )
    annotations["return"] = str
    return parameters, annotations


def _append_argument_tokens(argv: list[str], param: Any, val: Any) -> None:
    """Append positional argument values to CLI token list."""
    if isinstance(val, (list, tuple)):
        argv.extend(str(v) for v in val)
    elif str(val) != "" or param.required:
        argv.append(str(val))


def _append_option_tokens(argv: list[str], param: Any, val: Any) -> None:
    """Append option flag and values to CLI token list."""
    flag = param.opts[0]
    param_type = getattr(param, "type", None)
    type_name = type(param_type).__name__ if param_type is not None else ""
    if "Bool" in type_name or getattr(param, "is_flag", False):
        if val is True:
            argv.append(flag)
        elif val is False and getattr(param, "secondary_opts", None):
            argv.append(param.secondary_opts[0])
    elif getattr(param, "multiple", False):
        if isinstance(val, (list, tuple)):
            for v in val:
                argv.extend([flag, str(v)])
    else:
        if str(val) != "" or param.required:
            argv.extend([flag, str(val)])


def _validate_arg_hyphen(name: str, value: Any) -> None:
    """Reject tool argument values starting with a hyphen to prevent CLI flag injection."""
    if isinstance(value, str) and value.startswith("-"):
        from devops_cli.exceptions import ValidationError
        from devops_cli.lang import ERRORS

        raise ValidationError(
            ERRORS.mcp.hyphen_prefixed_argument.format(name=name),
            field=name,
        )
    if isinstance(value, (list, tuple)):
        for item in value:
            _validate_arg_hyphen(name, item)


def _validate_all_args(kwargs: dict[str, Any]) -> None:
    """Validate that kwargs values do not contain hyphen-prefixed strings."""
    for k, v in kwargs.items():
        if k != "command" and v is not None:
            _validate_arg_hyphen(k, v)


def _validate_mcp_sandbox_workspace(workspace: str) -> None:
    """Refuse a sandbox workspace through the commands' shared check before any command runs."""
    from devops_cli.config.settings import load_settings
    from devops_cli.sandbox.engine import validate_sandbox_workspace

    exclude_home_dir = load_settings().sandbox.exclude_home_dir
    validate_sandbox_workspace(Path(workspace), exclude_home_dir=exclude_home_dir)


def _check_sandbox_preconditions(path: tuple[str, ...], kwargs: dict[str, Any]) -> None:
    """Run sandbox workspace validation before command dispatch if required."""
    if path in {("docker", "sandbox"), ("sandbox", "deploy")} and (ws := kwargs.get("workspace")):
        _validate_mcp_sandbox_workspace(str(ws))


def _check_model_endpoints(path: tuple[str, ...], kwargs: dict[str, Any]) -> None:
    """Refuse a `model@url` entry of the benchmark tool before any command runs.

    The command reads `model@url` as the server that gets that model's requests. A person types it.
    A model that calls the tool must not choose a server, so the tool takes model names only (#2638).
    """
    if path != ("ai", "benchmark") or not (models := kwargs.get("models")):
        return
    from devops_cli.ai.benchmark.model_spec import parse_model_list, parse_model_spec
    from devops_cli.exceptions import ValidationError
    from devops_cli.lang import ERRORS

    if any(parse_model_spec(entry)[1] is not None for entry in parse_model_list(str(models))):
        raise ValidationError(ERRORS.mcp.model_names_endpoint, field="models")


def _check_oidc_token_reference(path: tuple[str, ...], kwargs: dict[str, Any]) -> None:
    """Refuse an OIDC token of the sign tool that is not a `keyring:<name>` reference.

    The model writes the arguments of a call, so a token in one passes through the model context,
    the provider and the run trace. The command resolves the reference from the OS keyring (#3222).
    """
    if path != ("docker", "sign") or not (token := kwargs.get("oidc_token")):
        return
    if not str(token).startswith("keyring:"):
        from devops_cli.exceptions import ValidationError
        from devops_cli.lang import ERRORS

        raise ValidationError(ERRORS.mcp.oidc_token_not_reference, field="oidc_token")


def _check_path_confinement(tool_name: str, arguments: dict[str, Any]) -> None:
    """Resolve each kept path argument under the work tree, and refuse an escape (#3300)."""
    from devops_cli.ai.mcp.path_confinement import confine_tool_paths

    confine_tool_paths(tool_name, arguments)


def _check_repo_argument(path: tuple[str, ...], kwargs: dict[str, Any]) -> None:
    """Refuse a host-qualified or URL `repo` argument on GitHub tools before execution (#8891)."""
    if path and path[0] in {"gh", "pr"} and (repo := kwargs.get("repo")):
        from devops_cli.core.passthrough import validate_owner_repo

        validate_owner_repo(str(repo))


def _append_options(
    argv: list[str],
    opts: list[Any],
    format_json: bool,
    kwargs: dict[str, Any],
) -> None:
    """Append option flags and values to argv."""
    for p in opts:
        if p.name in _IGNORED_PARAM_NAMES:
            continue
        if format_json and p.name in _JSON_PARAM_NAMES:
            continue
        if p.name in kwargs and kwargs[p.name] is not None:
            _append_option_tokens(argv, p, kwargs[p.name])


def _append_format_flags(argv: list[str], click_cmd: Any) -> None:
    """Append format json flag based on command's accepted format flags."""
    all_opts = [opt for p in click_cmd.params for opt in getattr(p, "opts", [])]
    if "--format" in all_opts:
        argv.extend(["--format", "json"])
    elif "--json" in all_opts:
        argv.append("--json")


def _append_command_tokens(argv: list[str], val: Any) -> None:
    """Append trailing command tokens separated by option terminator."""
    argv.append("--")
    if isinstance(val, (list, tuple)):
        argv.extend(str(v) for v in val)
    else:
        argv.append(str(val))


def _build_command_argv(
    path: tuple[str, ...],
    click_cmd: Any,
    format_json: bool,
    kwargs: dict[str, Any],
) -> list[str]:
    """Translate tool keyword arguments into CLI argv tokens."""
    _validate_all_args(kwargs)
    argv: list[str] = list(path)
    params = list(click_cmd.params)
    args = [p for p in params if not any(opt.startswith("-") for opt in getattr(p, "opts", []))]
    opts = [p for p in params if any(opt.startswith("-") for opt in getattr(p, "opts", []))]

    regular_args = [p for p in args if p.name != "command"]
    for p in regular_args:
        if p.name in kwargs and kwargs[p.name] is not None:
            _append_argument_tokens(argv, p, kwargs[p.name])

    _append_options(argv, opts, format_json, kwargs)

    command_param = next((p for p in args if p.name == "command"), None)
    if command_param and command_param.name in kwargs and kwargs[command_param.name] is not None:
        _append_command_tokens(argv, kwargs[command_param.name])

    if format_json:
        _append_format_flags(argv, click_cmd)

    return argv


def _create_tool_function(
    path: tuple[str, ...],
    timeout: float,
    format_json: bool,
    tool_name: str,
    click_cmd: Any,
) -> Callable[..., str]:
    """Create executable FastMCP tool function with signature and docstring metadata."""
    parameters, annotations = _introspect_command_parameters(click_cmd, format_json, path)
    sig = inspect.Signature(parameters=parameters, return_annotation=str)

    def tool_fn(*args: Any, **kwargs: Any) -> str:
        from devops_cli.ai.mcp.server import _run_mcp_cmd

        bound = sig.bind(*args, **kwargs)
        bound.apply_defaults()
        # Confinement runs first, so the sandbox check reads the resolved workspace (#3480).
        _check_path_confinement(tool_name, bound.arguments)
        _check_sandbox_preconditions(path, bound.arguments)
        _check_model_endpoints(path, bound.arguments)
        _check_oidc_token_reference(path, bound.arguments)
        _check_repo_argument(path, bound.arguments)
        argv = _build_command_argv(path, click_cmd, format_json, bound.arguments)
        return _run_mcp_cmd(["uv", "run", "devops", *argv], timeout=timeout)

    tool_fn.__name__ = tool_name
    doc_source = click_cmd.help or click_cmd.short_help or f"Execute devops {' '.join(path)}"
    tool_fn.__doc__ = _clean_text(doc_source)
    setattr(tool_fn, "__signature__", sig)
    setattr(tool_fn, "__annotations__", annotations)
    return tool_fn


def domain_tags(tool_name: str) -> set[str] | None:
    """Return the tags that keep a tool out of a client's listing, or None for an eager tool.

    A tool of a lazy domain carries the name of its domain, which a hydration enables. A tool of
    no known domain carries the withheld tag, which nothing enables, so a new prefix is hidden
    until someone lists it as eager or lazy.
    """
    domain = tool_name.split("_", 1)[0]
    if domain in CONST_MCP_EAGER_DOMAINS:
        return None
    return {domain} if domain in CONST_MCP_LAZY_DOMAINS else {CONST_MCP_WITHHELD_TAG}


def generate_mcp_tools(server: FastMCP) -> dict[str, Callable[..., str]]:
    """Register all exposed CLI commands as FastMCP tools onto the server."""
    generated: dict[str, Callable[..., str]] = {}
    for path, timeout, read_only, format_json in CONST_MCP_EXPOSURE_TABLE:
        tool_name = "_".join(path).replace("-", "_")
        click_cmd = resolve_click_command(path)
        tool_fn = _create_tool_function(path, timeout, format_json, tool_name, click_cmd)
        server.tool(
            name=tool_name,
            description=tool_fn.__doc__,
            annotations={"readOnlyHint": read_only},
            tags=domain_tags(tool_name),
        )(tool_fn)
        generated[tool_name] = tool_fn
    return generated
