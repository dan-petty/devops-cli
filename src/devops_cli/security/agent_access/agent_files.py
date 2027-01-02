"""The files that coding agents read from a repository and obey."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Final


class AgentFileKind(StrEnum):
    """What an agent takes from a file."""

    INSTRUCTIONS = "instructions"
    SETTINGS = "settings"
    TOOLS = "tools"


# The file names that an agent reads in every folder of a repository.
_NAMES_IN_ANY_FOLDER: Final[dict[str, AgentFileKind]] = {
    "AGENTS.md": AgentFileKind.INSTRUCTIONS,
    "AGENTS.override.md": AgentFileKind.INSTRUCTIONS,
    "CLAUDE.md": AgentFileKind.INSTRUCTIONS,
    "GEMINI.md": AgentFileKind.INSTRUCTIONS,
    "SKILL.md": AgentFileKind.INSTRUCTIONS,
    ".cursorrules": AgentFileKind.INSTRUCTIONS,
    ".windsurfrules": AgentFileKind.INSTRUCTIONS,
    ".clinerules": AgentFileKind.INSTRUCTIONS,
    ".mcp.json": AgentFileKind.TOOLS,
}

# The paths from the root of a repository. `*` matches each character, `/` too. The first match
# gives the kind, so a tool or settings file goes before the folder that holds it.
_PATHS_FROM_ROOT: Final[tuple[tuple[str, AgentFileKind], ...]] = (
    (".cursor/mcp.json", AgentFileKind.TOOLS),
    (".vscode/mcp.json", AgentFileKind.TOOLS),
    (".claude/settings.json", AgentFileKind.SETTINGS),
    (".claude/hooks/*", AgentFileKind.SETTINGS),
    (".codex/config.toml", AgentFileKind.SETTINGS),
    (".gemini/settings.json", AgentFileKind.SETTINGS),
    (".cursor/hooks.json", AgentFileKind.SETTINGS),
    (".claude/agents/*", AgentFileKind.INSTRUCTIONS),
    (".claude/commands/*", AgentFileKind.INSTRUCTIONS),
    (".claude/rules/*", AgentFileKind.INSTRUCTIONS),
    (".claude/skills/*/*", AgentFileKind.INSTRUCTIONS),
    (".agents/skills/*/*", AgentFileKind.INSTRUCTIONS),
    (".cursor/rules/*", AgentFileKind.INSTRUCTIONS),
    (".windsurf/rules/*", AgentFileKind.INSTRUCTIONS),
    (".clinerules/*", AgentFileKind.INSTRUCTIONS),
    (".github/copilot-instructions.md", AgentFileKind.INSTRUCTIONS),
    (".github/instructions/*", AgentFileKind.INSTRUCTIONS),
    (".github/agents/*", AgentFileKind.INSTRUCTIONS),
    (".github/prompts/*", AgentFileKind.INSTRUCTIONS),
)


def agent_file_kind(path: str) -> AgentFileKind | None:
    """What an agent takes from the file at `path`, or None when no agent reads it by itself."""
    for pattern, kind in _PATHS_FROM_ROOT:
        if fnmatchcase(path, pattern):
            return kind
    return _NAMES_IN_ANY_FOLDER.get(PurePosixPath(path).name)


def agent_files(paths: Iterable[str]) -> dict[str, AgentFileKind]:
    """The agent files in `paths`, each with its kind, those nearest the root first."""
    ordered = sorted(paths, key=lambda path: (path.count("/"), path))
    kinds = ((path, agent_file_kind(path)) for path in ordered)
    return {path: kind for path, kind in kinds if kind is not None}
