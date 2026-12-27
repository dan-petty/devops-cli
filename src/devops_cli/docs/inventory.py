"""Classify the Markdown files of the documentation inventory (#1103, #3204).

`CONST_DOCS_INVENTORY` lists the globs of every class but the hand-written one. A Markdown file
that no listed class matches is hand-written, so a new page needs no entry. The RAG index labels each
section on its own: `section_class` also knows the decisions of an archived OpenSpec change (#9698).
"""

from __future__ import annotations

import glob
import re
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_DOCS_CLASS_DECISION,
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_INVENTORY,
)
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import list_repo_files

# The documents of an archived OpenSpec change that hold its decisions, and the level-2 headings of
# the sections with the decisions, in lowercase.
_DECISION_DOCUMENT: Final = re.compile(r"openspec/changes/archive/[^/]+/(?:design|proposal)\.md")
_DECISION_HEADINGS: Final = frozenset({"decisions", "rejected alternatives"})
# The version of the rule of `section_class`, which the next ingest pass compares with the one that
# the store records. Raise it with each change of the rule, so that pass labels the points of the
# files that did not change (`devops_cli.ai.rag.labels`).
SECTION_CLASS_VERSION: Final = 1


@lru_cache(maxsize=32)
def _compiled_class_pattern(globs: tuple[str, ...]) -> re.Pattern[str]:
    """Compile the globs of one inventory class into a single anchored regular expression."""
    if not globs:
        return re.compile(r"(?!)")
    branches = [
        f"(?:{glob.translate(pattern, recursive=True, include_hidden=True)})" for pattern in globs
    ]
    return re.compile("|".join(branches))


def reset_inventory_pattern_cache() -> None:
    """Clear the compiled inventory pattern cache between tests (#1310)."""
    _compiled_class_pattern.cache_clear()


def explicit_classes(path: str) -> list[str]:
    """The classes of the inventory whose globs match a repository path, in inventory order."""
    return [
        name
        for name, globs in CONST_DOCS_INVENTORY.items()
        if _compiled_class_pattern(tuple(globs)).match(path) is not None
    ]


def document_class(path: str) -> str:
    """The class of a Markdown file: the first class that lists it, else hand-written."""
    return next(iter(explicit_classes(path)), CONST_DOCS_CLASS_HAND_WRITTEN)


def decision_section(path: str, section_path: Sequence[str]) -> list[str]:
    """The headings of a section from its `Decisions` or `Rejected alternatives` heading down, when
    `path` is the design or the proposal of an archived OpenSpec change; empty for each other section.

    `section_path` is the title of the document and then the level-2 heading, or starts with the
    level-2 heading when the document has no title. So the first two names decide.
    """
    if _DECISION_DOCUMENT.fullmatch(path):
        for position, heading in enumerate(section_path[:2]):
            if heading.casefold() in _DECISION_HEADINGS:
                return list(section_path[position:])
    return []


def section_class(path: str, section_path: Sequence[str]) -> str:
    """The class of one section of a Markdown file in the RAG index: `decision`, or the class of the
    file."""
    if decision_section(path, section_path):
        return CONST_DOCS_CLASS_DECISION
    return document_class(path)


def documents_of_class(root: Path, name: str) -> list[Path]:
    """The Markdown files under a root that belong to a class, sorted."""
    if name == CONST_DOCS_CLASS_HAND_WRITTEN:
        return hand_written_documents(root)
    return sorted(
        {path for glob_pattern in CONST_DOCS_INVENTORY[name] for path in root.glob(glob_pattern)}
    )


def hand_written_documents(root: Path) -> list[Path]:
    """The Markdown files of a repository that no other class lists, sorted by path."""
    patterns = tuple(
        _compiled_class_pattern(tuple(globs)) for globs in CONST_DOCS_INVENTORY.values()
    )
    root_prefix = f"{root.as_posix().rstrip('/')}/"
    matched: list[Path] = []
    for path in list_repo_files(root):
        if path.suffix != ".md":
            continue
        path_posix = path.as_posix()
        rel = (
            path_posix.removeprefix(root_prefix)
            if path_posix.startswith(root_prefix)
            else path.relative_to(root).as_posix()
        )
        if not any(pattern.match(rel) is not None for pattern in patterns):
            matched.append(path)
    return sorted(matched)


def generated_attribute_problems(root: Path) -> list[str]:
    """Check that `.gitattributes` and `git check-attr` mark generated docs and leave other
    tracked Markdown files `unspecified` (#4888)."""
    problems: list[str] = []
    attr_file = root / ".gitattributes"
    attrs_by_pattern: dict[str, set[str]] = {}
    if attr_file.is_file():
        for raw_line in attr_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            attrs_by_pattern.setdefault(parts[0], set()).update(parts[1:])

    generated_globs = CONST_DOCS_INVENTORY[CONST_DOCS_CLASS_GENERATED]
    for glob_pattern in generated_globs:
        if "linguist-generated=true" not in attrs_by_pattern.get(glob_pattern, ()):
            problems.append(
                f"Missing 'linguist-generated=true' attribute line in .gitattributes for '{glob_pattern}'."
            )

    ls_proc = run_subprocess(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.md"],
        check=True,
        capture_output=True,
        text=True,
    )
    tracked_md = sorted(path for path in ls_proc.stdout.split("\0") if path)
    if not tracked_md:
        return problems

    attr_proc = run_subprocess(
        ["git", "-C", str(root), "check-attr", "-z", "--stdin", "linguist-generated"],
        input="".join(f"{path}\0" for path in tracked_md),
        check=True,
        capture_output=True,
        text=True,
    )
    generated_pattern = _compiled_class_pattern(tuple(generated_globs))
    words = attr_proc.stdout.split("\0")
    for path, _, value in zip(words[0::3], words[1::3], words[2::3], strict=False):
        if path == "CHANGELOG.md":
            # CHANGELOG.md is tool-owned by release-please and intentionally marked generated.
            continue
        expected = "true" if generated_pattern.match(path) is not None else "unspecified"
        if value != expected:
            problems.append(
                f"Expected '{path}' to report 'linguist-generated={expected}', got '{value}'."
            )
    return problems
