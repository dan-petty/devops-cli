"""A `devops ...` command line in a manifest of k8s/devops/ names only options that exist (#10674).

The check uses the real Click command objects of the CLI, so a manifest that passes `--path` to a
command that takes a positional argument fails here and not in a cluster run.
"""

from __future__ import annotations

import re
import shlex
from importlib import import_module
from pathlib import Path
from typing import Any

import typer.main

from devops_cli.main import _COMMAND_SPECS

MANIFESTS = Path(__file__).resolve().parents[2] / "k8s" / "devops"
DEVOPS_LINE = re.compile(r"(?:^|[\s\"'(;&|])devops\s+(\S.*)$")
SHELL_STOPS = frozenset({";", "|", "||", "&&", "&", ")"})


def _words(rest: str) -> list[str]:
    try:
        tokens = shlex.split(rest, comments=True)
    except ValueError:
        tokens = rest.split()
    words: list[str] = []
    for token in tokens:
        token = token.rstrip(";")
        if token in SHELL_STOPS or not token:
            break
        words.append(token)
    return words


def _options_of(words: list[str]) -> tuple[Any | None, list[str]]:
    """The leaf command that `words` name, and the options after it (None when it is not a
    command of the CLI)."""
    if not words or words[0] not in _COMMAND_SPECS:
        return None, []
    command: Any = typer.main.get_command(import_module(_COMMAND_SPECS[words[0]][0]).app)
    index = 1
    while hasattr(command, "commands") and index < len(words):
        child = command.commands.get(words[index])
        if child is None:
            break
        command, index = child, index + 1
    options = [
        w.split("=", 1)[0] for w in words[index:] if re.fullmatch(r"--[A-Za-z][\w-]*(=.*)?", w)
    ]
    return command, options


def _known(command: Any) -> set[str]:
    known = {"--help", "-h"}
    for param in command.params:
        known.update(getattr(param, "opts", []))
        known.update(getattr(param, "secondary_opts", []))
    return known


def _used_options() -> list[tuple[str, int, str, str]]:
    found = []
    for manifest in sorted(MANIFESTS.glob("*.yaml")):
        for number, line in enumerate(manifest.read_text().splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            match = DEVOPS_LINE.search(line)
            if match is None:
                continue
            command, options = _options_of(_words(match.group(1)))
            if command is None:
                continue
            found.extend(
                (manifest.name, number, command.name or "", o)
                for o in options
                if o not in _known(command)
            )
    return found


def test_a_manifest_names_no_option_that_its_command_lacks() -> None:
    unknown = _used_options()
    assert not unknown, "\n".join(f"{m}:{n}: `{c}` has no option {o}" for m, n, c, o in unknown)


def test_the_check_finds_an_unknown_option() -> None:
    command, options = _options_of(_words('review fetch-databases --path "$clone";'))
    assert command is not None
    assert options == ["--path"]
    assert "--path" not in _known(command)
