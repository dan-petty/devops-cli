"""A clone below the `repos/` folder of a workspace, and a linked worktree of the clone, with no
git process. The workspace holds a `pyproject.toml` and no `.git`, as a workspace folder does."""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple


class WorkspaceClone(NamedTuple):
    """The three folders that hold sources: the workspace, the clone, and the worktree of it."""

    workspace: Path
    clone: Path
    worktree: Path


def make_workspace_clone(base: Path) -> WorkspaceClone:
    """Write the three folders below `base`, each with `src/<name of the folder>_only.py`."""
    workspace = base / "workspace"
    clone = workspace / "repos" / "org" / "app"
    worktree = clone / ".data" / "agent" / "worktrees" / "w-1"
    gitdir = clone / ".git" / "worktrees" / "w-1"
    for folder in (worktree, gitdir):
        folder.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (gitdir / "gitdir").write_text(f"{worktree / '.git'}\n", encoding="utf-8")
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    trees = WorkspaceClone(workspace.resolve(), clone.resolve(), worktree.resolve())
    for name, tree in trees._asdict().items():
        (tree / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n', encoding="utf-8")
        (tree / ".gitignore").write_text(".data/\nignored/\n", encoding="utf-8")
        for folder in ("src", "src/ignored"):
            (tree / folder).mkdir()
        (tree / "src" / f"{name}_only.py").write_text("def size() -> int:\n    return 1\n")
        (tree / "src" / "ignored" / "built.py").write_text("def built() -> int:\n    return 1\n")
    (workspace / ".gitignore").unlink()
    return trees
