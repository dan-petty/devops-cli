"""Each `devops` command that a pod template of `k8s/devops/` starts names its repository and row
in the GitHub request counter (#11663).

The test reads the manifests, resolves each command to its Click leaf, and walks the call graph of
its callback with `ast`. A command whose code reaches no `request_scope(repo=..., row=<row>)` call
fails here, unless `_NOT_A_ROW_POD` names the command with its reason.
"""

from __future__ import annotations

import ast
from collections import deque
from importlib import import_module
from pathlib import Path
from typing import Any

import typer.main
import yaml

from devops_cli.main import _COMMAND_SPECS

MANIFESTS = Path(__file__).resolve().parents[2] / "k8s" / "devops"
SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "devops_cli"
CLI_IMAGE = "ghcr.io/dan-petty/devops-cli/"
_REQUEST_SCOPE = ("devops_cli.github.request_scope", "request_scope")

# The commands of the pod templates that reach `request_scope(repo=..., row=...)`, with their row.
_SCOPED_ROW = {
    "ai rag ingest": "rag_ingest",
    "roadmap alternatives": "alternatives",
    "roadmap implement": "implement",
    "roadmap refine": "refine",
    "roadmap resolve": "resolve",
    "roadmap review due": "project_review",
    "roadmap split": "split",
    "roadmap stage": "stage",
    "roadmap step docs-audit": "docs_audit",
    "roadmap step grade-check": "grade_check",
    "roadmap step incident": "incident",
    "roadmap step intake": "intake",
    "roadmap step outcome-fit": "outcome_fit",
    "roadmap step pages-health": "pages_health",
    "roadmap step task": "task",
    "roadmap step usage-errors": "usage_errors",
    "roadmap sweep": "sweep",
}

# The commands of the pod templates that stay outside this issue, with their reason.
_NOT_A_ROW_POD = {
    "ai spend reconcile-openrouter": "sends no counted GitHub request: it calls the OpenRouter API",
    "config get": "sends no GitHub request: it reads the settings",
    "infra drift": "sends no counted GitHub request: OpenTofu runs its own HTTP",
    "k8s browser-check": "sends no GitHub request: it reads the cluster",
    "k8s valkey-roadmap-check": "sends no GitHub request: it reads the cluster and Valkey",
    "mcp serve": "the MCP server of a person's session, not a row pod",
    "repos clone": "sends no counted GitHub request: it clones with git",
    "repos onboard": "outside this issue: the CronJob repos-drift runs it",
    "research sweep": "outside this issue: the CronJob research-sweep runs it",
    "roadmap brain daily": "outside this issue: a CronWorkflow job of the brain, not a row pod",
    "roadmap brain purge": "sends no GitHub request: it drops entries of the brain store",
    "roadmap brain weekly": "outside this issue: a CronWorkflow job of the brain, not a row pod",
    "roadmap eval funnel": "outside this issue: the funnel job is no row pod",
    "roadmap metrics": "outside this issue: #11645 is open and corrects it",
    "serve": "the Service deployment, not a row pod",
    "tf drift-stacks": "sends no counted GitHub request: OpenTofu runs its own HTTP",
}


def _load(root: Path) -> dict[Path, Any]:
    docs: dict[Path, Any] = {}
    for path in sorted(root.rglob("*.yaml")):
        try:
            docs[path] = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
    return docs


def _template_parameters(docs: dict[Path, Any]) -> dict[str, dict[str, set[str]]]:
    """The values that the manifests give the parameters of each WorkflowTemplate."""
    params: dict[str, dict[str, set[str]]] = {}
    template_of: dict[Path, str] = {}
    for path, doc in docs.items():
        if isinstance(doc, dict) and doc.get("kind") == "WorkflowTemplate":
            name = doc["metadata"]["name"]
            template_of[path] = name
            for parameter in (doc["spec"].get("arguments") or {}).get("parameters") or []:
                if "value" in parameter:
                    params.setdefault(name, {}).setdefault(parameter["name"], set()).add(
                        str(parameter["value"])
                    )
    for doc in docs.values():
        if not (isinstance(doc, dict) and doc.get("kind") == "CronWorkflow"):
            continue
        spec = doc["spec"]["workflowSpec"]
        name = spec.get("workflowTemplateRef", {}).get("name")
        if not name:
            continue
        for parameter in (spec.get("arguments") or {}).get("parameters") or []:
            if "value" in parameter:
                params.setdefault(name, {}).setdefault(parameter["name"], set()).add(
                    str(parameter["value"])
                )
    return params


def _template_name(path: Path, docs: dict[Path, Any]) -> str | None:
    doc = docs[path]
    if isinstance(doc, dict) and doc.get("kind") == "WorkflowTemplate":
        return str(doc["metadata"]["name"])
    if isinstance(doc, dict) and doc.get("kind") == "CronWorkflow":
        name = doc["spec"]["workflowSpec"].get("workflowTemplateRef", {}).get("name")
        return str(name) if name else None
    return None


def _container_tokens(container: dict[str, Any]) -> list[str] | None:
    command, args = container.get("command"), container.get("args")
    image = str(container.get("image", ""))
    if args == ["--version"]:
        return None
    if isinstance(command, list) and command:
        words = list(command)
        while words and words[0] == "tini":
            words = words[3:]
        if words and words[0] == "devops":
            return words[1:] + [str(arg) for arg in (args or [])]
        return None
    if command is None and isinstance(args, list) and CLI_IMAGE in image:
        if any("\n" in str(arg) for arg in args):
            return None
        return [str(arg) for arg in args]
    return None


def _variants(
    tokens: list[str], params: dict[str, dict[str, set[str]]], template: str | None
) -> list[list[str]]:
    """Each command that a `{{workflow.parameters.<name>}}` word of the words expands to."""
    for index, token in enumerate(tokens):
        if token.startswith("-"):
            break
        if token.startswith("{{workflow.parameters."):
            name = token.removeprefix("{{workflow.parameters.").removesuffix("}}")
            values = (params.get(template or "") or {}).get(name)
            if not values:
                return []
            return [tokens[:index] + [value] + tokens[index + 1 :] for value in sorted(values)]
    return [tokens]


def _click_path(tokens: list[str]) -> str | None:
    """The Click leaf command path of the words, or None when they name no command of the CLI."""
    if not tokens or tokens[0] not in _COMMAND_SPECS:
        return None
    command: Any = typer.main.get_command(import_module(_COMMAND_SPECS[tokens[0]][0]).app)
    path = [tokens[0]]
    for word in tokens[1:]:
        if word.startswith("-"):
            break
        child = command.commands.get(word) if hasattr(command, "commands") else None
        if child is None:
            break
        command = child
        path.append(word)
    return " ".join(path)


def _container_commands(
    node: dict[str, Any], path: Path, docs: dict[Path, Any], params: dict[str, dict[str, set[str]]]
) -> set[str]:
    """The Click command paths that one container of the manifest `path` starts."""
    tokens = _container_tokens(node)
    if tokens is None:
        return set()
    template = _template_name(path, docs)
    commands = (_click_path(variant) for variant in _variants(tokens, params, template))
    return {command for command in commands if command is not None}


def _manifest_commands(root: Path) -> dict[str, set[str]]:
    """The Click command path of each container of each pod template under `root`, with its file."""
    docs = _load(root)
    params = _template_parameters(docs)
    found: dict[str, set[str]] = {}

    def walk(node: Any, path: Path) -> None:
        if isinstance(node, dict) and "image" in node:
            for command in _container_commands(node, path, docs, params):
                found.setdefault(command, set()).add(path.name)
        if isinstance(node, dict | list):
            children = node.values() if isinstance(node, dict) else node
            for value in children:
                walk(value, path)

    for path, doc in docs.items():
        for item in doc if isinstance(doc, list) else [doc]:
            walk(item, path)
    return found


class _Sources:
    """The syntax trees and the top-level functions of `src/devops_cli`."""

    def __init__(self) -> None:
        self.trees: dict[str, ast.Module] = {}
        self.functions: dict[tuple[str, str], ast.AST] = {}
        self.imports: dict[str, dict[str, tuple[str, ...]]] = {}
        for path in SOURCE_ROOT.rglob("*.py"):
            relative = path.relative_to(SOURCE_ROOT.parent).with_suffix("")
            module = ".".join(relative.parts)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.trees[module] = tree
            self.imports[module] = self._names(tree.body)
            for node in tree.body:
                if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    self.functions[(module, node.name)] = node

    @staticmethod
    def _names(body: list[ast.stmt]) -> dict[str, tuple[str, ...]]:
        names: dict[str, tuple[str, ...]] = {}
        for item in body:
            if isinstance(item, ast.Import):
                for alias in item.names:
                    local = alias.asname or alias.name.split(".")[0]
                    names[local] = ("module", alias.name if alias.asname else local)
            elif isinstance(item, ast.ImportFrom) and item.module and not item.level:
                for alias in item.names:
                    local = alias.asname or alias.name
                    names[local] = ("from", item.module, alias.name)
        return names

    def callable_names(self, module: str, node: ast.AST) -> dict[str, tuple[str, ...]]:
        names = dict(self.imports[module])
        for item in ast.walk(node):
            if isinstance(item, ast.Import | ast.ImportFrom):
                names.update(self._names([item]))
        return names

    def target(
        self, func: ast.AST, module: str, names: dict[str, tuple[str, ...]]
    ) -> tuple[str, str] | None:
        if isinstance(func, ast.Name):
            found = names.get(func.id)
            if found is None:
                return (module, func.id) if (module, func.id) in self.functions else None
            if found[0] == "module":
                return None
            candidate = (found[1], found[2])
            return candidate if candidate in self.functions else None
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            found = names.get(func.value.id)
            if found is None:
                return None
            if found[0] == "module":
                return (found[1], func.attr)
            return (f"{found[1]}.{found[2]}", func.attr)
        return None


def _row_of(call: ast.Call) -> str | None:
    for keyword in call.keywords:
        if (
            keyword.arg == "row"
            and isinstance(keyword.value, ast.Constant)
            and isinstance(keyword.value.value, str)
        ):
            return keyword.value.value
    return None


def _scoped(sources: _Sources, module: str, name: str) -> str | None:
    """The row of the nearest `request_scope(repo=..., row=<row>)` call that the function reaches."""
    queue: deque[tuple[str, str]] = deque([(module, name)])
    visited: set[tuple[str, str]] = set()
    while queue:
        key = queue.popleft()
        if key in visited or key not in sources.functions:
            continue
        visited.add(key)
        node = sources.functions[key]
        names = sources.callable_names(key[0], node)
        targets: list[tuple[str, str]] = []
        for call in ast.walk(node):
            if not isinstance(call, ast.Call):
                continue
            target = sources.target(call.func, key[0], names)
            if target is None:
                continue
            if target == _REQUEST_SCOPE:
                row = _row_of(call)
                if row is not None:
                    return row
                continue
            targets.append(target)
        queue.extend(sorted(targets))
    return None


def _row_of_command(path: str, sources: _Sources | None = None) -> str | None:
    """The row that the callback of the Click command `path` reaches, or None."""
    words = path.split()
    command: Any = typer.main.get_command(import_module(_COMMAND_SPECS[words[0]][0]).app)
    for word in words[1:]:
        command = command.commands[word]
    callback = command.callback
    return _scoped(sources or _Sources(), callback.__module__, callback.__name__)


def test_each_pod_command_names_its_scope() -> None:
    commands = _manifest_commands(MANIFESTS)
    known = set(_SCOPED_ROW) | set(_NOT_A_ROW_POD)

    assert not set(_SCOPED_ROW) & set(_NOT_A_ROW_POD)
    assert set(commands) == known, sorted(set(commands) ^ known)
    sources = _Sources()
    found = {path: _row_of_command(path, sources) for path in _SCOPED_ROW}
    assert found == _SCOPED_ROW


def test_the_walk_finds_a_command_with_no_scope(tmp_path: Path) -> None:
    manifest = tmp_path / "cronjob-sample.yaml"
    manifest.write_text(
        "apiVersion: batch/v1\n"
        "kind: CronJob\n"
        "metadata:\n"
        "  name: sample\n"
        "spec:\n"
        "  jobTemplate:\n"
        "    spec:\n"
        "      template:\n"
        "        spec:\n"
        "          containers:\n"
        "            - name: sample\n"
        "              image: ghcr.io/dan-petty/devops-cli/service:set-by-environment\n"
        "              command: [devops]\n"
        "              args: [config, show]\n",
        encoding="utf-8",
    )

    commands = _manifest_commands(tmp_path)

    assert set(commands) == {"config show"}
    assert "config show" not in _SCOPED_ROW
    assert "config show" not in _NOT_A_ROW_POD
