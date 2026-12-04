"""The files of the staged commit that the stage job reads (#3010).

`StagedTree` reads the paths of the commit and the text of a file through git, and gives the files
under `src/` that call a function (#3307). `calling_files` reads the calls with `ast`, and a name
that no module defines with `def`, as a class or an enum, has no caller.
"""

from __future__ import annotations

import ast
import posixpath
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from fnmatch import fnmatchcase
from functools import partial
from glob import has_magic
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, Self

from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.step_files import code_spans

if TYPE_CHECKING:
    pass

# The most files with the same name that a problem lists.
SAME_NAME_MAX: Final[int] = 5
# A location after a path: `::test_name` of a test, or `:12` and `:12-20` of a line.
_LOCATION: Final[re.Pattern[str]] = re.compile(r"(?:::.*|:\d+(?:-\d+)?)$")
# The characters of a path word. A quote, a `$`, a `<`, a `*` or a `:` makes a word no path.
_WORD: Final[re.Pattern[str]] = re.compile(r"[\w.@+-]+(?:/[\w.@+-]+)*/?")
_PARENT_DIRECTORY: Final[str] = ".."


def _folders_of(path: str) -> set[str]:
    """The folders above `path`, without the root."""
    return {str(parent) for parent in PurePosixPath(path).parents} - {"."}


class StagedTree:
    """The tracked files of a checkout, with what the check needs to know about them: the folders
    above them, their suffixes, their top-level names and the files of each name."""

    def __init__(
        self,
        files: Iterable[str],
        *,
        source: Path | None = None,
        reader: Callable[[str], str] | None = None,
    ) -> None:
        self._source = source
        self._reader = reader or (None if source is None else partial(_checkout_text, source))
        self._files = frozenset(files)
        self._folders = frozenset(folder for path in self._files for folder in _folders_of(path))
        self._suffixes = frozenset(PurePosixPath(path).suffix for path in self._files) - {""}
        self._tops = frozenset(path.partition("/")[0] for path in self._files)
        by_name: defaultdict[str, list[str]] = defaultdict(list)
        for path in sorted(self._files):
            by_name[PurePosixPath(path).name].append(path)
        self._by_name = dict(by_name)

    @classmethod
    def read(cls, source: Path, *, operation: str) -> Self:
        """The tracked files of the checkout at `source`: one `git ls-files`. A failed command
        raises `GitOperationError`, so the job never judges a plan on a tree it could not read."""
        listing = git(source, "ls-files", "-z", operation=operation)
        return cls((path for path in listing.split("\0") if path), source=source)

    @property
    def source(self) -> Path | None:
        """The source directory of the checkout, or None."""
        return self._source

    @property
    def files(self) -> frozenset[str]:
        """The files of the tree."""
        return self._files

    def with_files(self, paths: Iterable[str]) -> StagedTree:
        """A tree that also holds `paths`: the files that the job itself writes."""
        return StagedTree([*self._files, *paths], source=self._source, reader=self._reader)

    @property
    def reader(self) -> Callable[[str], str] | None:
        """The text of a tracked file: from the reader that the tree got, else from the checkout.
        None for a tree with neither, as the tree of a replay case."""
        return self._reader

    def callers(self, name: str) -> list[str]:
        """The files under `src/` that call the function `name`, as `name(...)` or
        `value.name(...)`, read with `ast`. `git grep -F -w` finds the files that hold the name as
        a word, so `scan_fix(` is no call of `_fix`. A name that no file under `src/` defines with
        `def` is no function, as a class or an enum is not, so it has no caller (#4467)."""
        if self._source is None or self._reader is None:
            return []
        proc = run_subprocess(
            [
                CONST_GIT_CLI,
                "-C",
                str(self._source),
                "grep",
                "-l",
                "-F",
                "-w",
                "-e",
                name,
                "--",
                "src",
            ],
            check=False,
            quiet=True,
        )
        if proc.returncode != 0:
            return []
        return calling_files({path: self._reader(path) for path in proc.stdout.splitlines()}, name)

    def has(self, path: str) -> bool:
        """Whether the tree holds the file or the folder `path`, or a file that a glob matches."""
        path = path.rstrip("/")
        if path in self._files or path in self._folders:
            return True
        return has_magic(path) and any(fnmatchcase(file, path) for file in self._files)

    def has_folder(self, path: str) -> bool:
        """Whether the tree holds the folder `path`."""
        return path.rstrip("/") in self._folders

    def same_name(self, path: str) -> list[str]:
        """The files of the tree with the file name of `path`, sorted, at most `SAME_NAME_MAX`."""
        return self._by_name.get(PurePosixPath(path).name, [])[:SAME_NAME_MAX]

    def as_path(self, word: str) -> str | None:
        """The path that `word` names, or None when the word is no path."""
        word = _LOCATION.sub("", word)
        if word.startswith("-") or not _WORD.fullmatch(word):
            return None
        path = posixpath.normpath(word)
        if "/" not in path or path.startswith(f"{_PARENT_DIRECTORY}/"):
            return None
        known = PurePosixPath(path).suffix in self._suffixes or path.partition("/")[0] in self._tops
        return path if known else None

    def paths_in(self, text: str) -> list[str]:
        """The paths among the words of `text`."""
        return [path for word in text.split() if (path := self.as_path(word)) is not None]

    def code_span_paths(self, text: str) -> list[str]:
        """The paths among the code spans of `text`, in order. Only a code span names a path: the
        other words of a text are prose that a check leaves alone."""
        return [path for span in code_spans(text) for path in self.paths_in(span)]


def _checkout_text(source: Path, path: str) -> str:
    """The text of the file `path` of the checkout at `source`."""
    return (source / path).read_text(encoding="utf-8")


def _parse(text: str) -> ast.Module:
    """The module of `text`; a file that `ast` cannot parse is an empty module, which defines,
    calls and imports nothing."""
    try:
        return ast.parse(text)
    except SyntaxError, ValueError:
        return ast.Module(body=[], type_ignores=[])


def _defines_function(node: ast.AST, name: str) -> bool:
    """Whether `node` defines the function or the method `name`."""
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name


def _calls(node: ast.AST, name: str) -> bool:
    """Whether `node` calls `name`, as `name(...)` or `value.name(...)`."""
    if not isinstance(node, ast.Call):
        return False
    match node.func:
        case ast.Name(id=called) | ast.Attribute(attr=called):
            return called == name
    return False


def calling_files(modules: Mapping[str, str], name: str) -> list[str]:
    """The paths of `modules`, a map of path to text, that call the function `name`, sorted. A
    call is `name(...)` or `value.name(...)`; a definition, a string and a longer name are none.
    When no module defines a function or a method `name`, the name is no function, as a class or an
    enum is not, and no path calls it."""
    nodes = {path: list(ast.walk(_parse(text))) for path, text in modules.items()}
    if not any(_defines_function(node, name) for found in nodes.values() for node in found):
        return []
    return sorted(path for path, found in nodes.items() if any(_calls(n, name) for n in found))
