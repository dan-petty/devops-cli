"""Performance and Path.relative_to allocation tests for GitignoreIndex (#5041)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from devops_cli.core.gitignore import GitignoreIndex


def _build_nested_tree(
    root: Path, *, branches: int = 50, depth: int = 10
) -> list[tuple[Path, bool]]:
    """Create a repository fixture with 500 folders, nested .gitignore files, and test paths."""
    (root / ".git").mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("*.log\nignored_dir/\n/root_only.tmp\n", encoding="utf-8")

    queries: list[tuple[Path, bool]] = []
    for idx in range(branches):
        cur = root / f"pkg_{idx}"
        cur.mkdir(parents=True, exist_ok=True)
        if idx % 5 == 0:
            (cur / ".gitignore").write_text("!keep.log\n*.secret\n", encoding="utf-8")
        for level in range(depth):
            cur = cur / f"sub_{level}"
            cur.mkdir(parents=True, exist_ok=True)
            queries.append((cur, True))
            if idx % 10 == 0 and level == 2:
                ignored_subdir = cur / "ignored_dir"
                ignored_subdir.mkdir(exist_ok=True)
                queries.append((ignored_subdir / "nested.py", False))
        queries.append((cur / "module.py", False))
        queries.append((cur / "trace.log", False))
        queries.append((cur / "keep.log", False))
        queries.append((cur / "key.secret", False))
    return queries


def _ref_verdict(scope: list[tuple[Any, Path]], path_obj: Path, folder: bool) -> bool | None:
    verdict: bool | None = None
    for spec, base in scope:
        try:
            rel = path_obj.relative_to(base).as_posix()
        except ValueError:
            continue
        if not rel:
            continue
        cand = f"{rel}/" if folder else rel
        res = spec.check_file(cand)
        if res.include is not None:
            verdict = bool(res.include)
    return verdict


def _reference_is_ignored(index: GitignoreIndex, target: Path, is_dir: bool) -> bool:
    """Reference Path.relative_to implementation used for verdict equivalence checks."""
    import os.path

    absolute = target if target.is_absolute() else (index.repo_root / target)
    try:
        relative = Path(os.path.normpath(absolute)).relative_to(index.repo_root)
    except ValueError:
        return False
    if not relative.parts:
        return False

    scope: list[tuple[Any, Path]] = []
    for ignore_path in (
        index.repo_root / ".git" / "info" / "exclude",
        index.repo_root / ".gitignore",
    ):
        spec = index._cached_spec(ignore_path)
        if spec is not None:
            scope.append((spec, index.repo_root))

    current = index.repo_root
    for part in relative.parts[:-1]:
        current = current / part
        if _ref_verdict(scope, current, True) is True:
            return True
        nested = index._cached_spec(current / ".gitignore")
        if nested is not None:
            scope.append((nested, current))
    return _ref_verdict(scope, index.repo_root / relative, is_dir) is True


def test_is_ignored_makes_zero_path_relative_to_calls_and_matches_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    paths = _build_nested_tree(repo, branches=50, depth=10)
    index = GitignoreIndex(repo_root=repo)

    expected = [(p, is_dir, _reference_is_ignored(index, p, is_dir)) for p, is_dir in paths]

    orig_relative_to = Path.relative_to
    calls = 0

    def tracked_relative_to(self: Path, other: Any, /, *args: Any, **kwargs: Any) -> Path:
        nonlocal calls
        calls += 1
        return orig_relative_to(self, other, *args, **kwargs)

    monkeypatch.setattr(Path, "relative_to", tracked_relative_to)

    actual = [(p, is_dir, index.is_ignored(p, is_dir=is_dir)) for p, is_dir in paths]

    assert calls == 0
    assert actual == expected
