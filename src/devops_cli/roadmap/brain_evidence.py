"""The files that an entry of the project brain names, as data for the daily review (#11742).

The review asks a model if a claim of the store is still true at the head commit. The model gets no
tool, because the step holds the key of the GitHub App (ADR 0061). This module reads the files with
the App and gives their text to the request.

**Which files.** An entry names a file with a `path:` link, with an address of its own repository on
GitHub, or with a path in its text. The tree of the head commit decides what a name means, so an
absolute path, a path with `..` and a path of another repository name nothing. The end of a path
names a file too when only one file of the tree has it. Only a regular file gives text. A link can
point to a place outside the repository, so it gives none.

**Which text.** A file above the limit gives the parts that have the words of the entry. The gate of
the store reads each part before a call (SECURITY.md rule 13). A part with a secret, an email
address, a private name or a mark of an injection stays out, and the request says that it does not
hold the whole file. With no private rule file the gate finds no private name, so then no case of
this module gets a call.

**A path that is missing.** The request names a path as missing only when nothing in the whole tree
has its last name. A file or a folder with that name can be the same one at another place, so such a
path is unknown, and so is a name in a form that this module does not know. The request holds no
word about an unknown name. A missing path can also be an example, so it decides nothing alone.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import zip_longest
from typing import Any, Final
from urllib.parse import unquote, urlsplit

from devops_cli.ai.lexical import bm25_scores
from devops_cli.config.constants import (
    CONST_ROADMAP_BRAIN_REVIEW_CASE_BYTES,
    CONST_ROADMAP_BRAIN_REVIEW_FILE_BYTES,
    CONST_ROADMAP_BRAIN_REVIEW_FILES,
    CONST_ROADMAP_BRAIN_REVIEW_PART_LINES,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import token_repository_scope
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.github.client import GitHubClient
from devops_cli.github.repo_ref import repo_ref_or_none
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.brain_gate import gate_text, load_private_rules
from devops_cli.roadmap.brain_store import OWNER_SCOPE, known_scopes, texts_of
from devops_cli.roadmap.stores.listing_shared import repository_visibility
from devops_cli.roadmap.stores.visibility import Visibility

logger = logging.getLogger("devops_cli.roadmap.brain")

_FILE_MODES: Final = frozenset({"100644", "100755"})
_FOLDER_MODE: Final[str] = "040000"
_URL_RE: Final = re.compile(r"https?://[^\s<>\"'`)\]]+")
# The marks of a sentence or of Markdown that can follow an address in a text.
_MARKS: Final[str] = ".,;:!?*_"
_TOKEN_RE: Final = re.compile(r"[\w.@+/~-]+")
# The characters around a word that is the whole name of a file.
_BEFORE_A_NAME: Final = frozenset("`\"'(")
_AFTER_A_NAME: Final = frozenset("`\"'),;:!?#")
# A path that can be missing. In another form, such as `a%20b.md`, the same file can be there.
_PLAIN_RE: Final = re.compile(r"(?:[\w.@+-]+/)*[\w.@+-]*\w", re.ASCII)
# A link gives the path, and after it a line or a heading, such as `#L12` or `:12-20`. With another
# text after the path, such as in `path:docs/c#/x.md`, the path is not known.
_PATH_LINK_RE: Final = re.compile(r"path:([^#:]*)(.*)", re.DOTALL)
_LINE_RE: Final = re.compile(r"(?:[#:][\w:-]*)?")
_EXTENSION_RE: Final = re.compile(r"[^/]\.[A-Za-z][A-Za-z0-9]{0,9}$")
# The label of a text about a vulnerability. It says nothing about a private name.
_SECURITY_RULE: Final[str] = "security"
# A shorter quote of a file, such as a bracket, is in each file and proves nothing.
_SHORTEST_QUOTE: Final[int] = 8
# The requests that a repository fails to answer in a row before the run asks it no more.
_FAILURES: Final[int] = 3


class LeftOut(StrEnum):
    """Why a case gets no call: no file of the repository is named, a named file has no part that
    has a word of the entry and fits into the request, no part passes the gate, no private rule
    file is there, the entry has no repository, the files of a private repository stay out of a
    case with a public entry, GitHub does not answer, or the run spent its requests to GitHub."""

    NO_FILE = "no_file"
    NO_PART = "no_part"
    GATE = "gate"
    NO_RULES = "no_rules"
    NO_REPOSITORY = "no_repository"
    PRIVATE = "private"
    GITHUB = "github"
    READS = "reads"


@dataclass(frozen=True)
class FilePart:
    """Some lines of a file, with the number of the first and of the last one."""

    lines: str
    text: str


@dataclass(frozen=True)
class ShownFile:
    """The parts of a file that the model reads, and whether they are the whole file."""

    path: str
    whole: bool
    parts: tuple[FilePart, ...]


@dataclass(frozen=True)
class Evidence:
    """What the repository holds of the files that the entries of a case name, at one commit, and
    the `missing` paths that they name."""

    commit: str
    files: tuple[ShownFile, ...]
    missing: tuple[str, ...]

    def quotes(self, quote: str) -> bool:
        """Whether a file, as the model read it, holds `quote`."""
        wanted = folded(quote)
        return len(wanted) >= _SHORTEST_QUOTE and any(
            wanted in folded("\n".join(part.text for part in file.parts)) for file in self.files
        )


def folded(text: str) -> str:
    """`text` in one case, with each run of white space as one space."""
    return " ".join(text.split()).casefold()


# ── the names ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Name:
    """A path as an entry gives it. A link always means a file, and a word of the text can mean
    something else. `is_exact` says that the path is the whole name, from the root of the
    repository, so a tree can show that nothing is there."""

    path: str
    is_linked: bool = False
    is_exact: bool = False

    @property
    def is_path(self) -> bool:
        """Whether the word has the form of a path."""
        return self.is_linked or "/" in self.path or bool(_EXTENSION_RE.search(self.path))

    @property
    def last(self) -> str:
        """The last part of the path."""
        return self.path.rsplit("/", 1)[-1]


def _named(entry: Mapping[str, Any], repo: str) -> Iterator[_Name]:
    """The paths that `entry` names, the links first. A path with a control character, and one that
    starts with `:`, which has a meaning of its own for git, name nothing."""
    links = [
        str(link.get("ref", "")) for link in entry.get("links") or () if isinstance(link, Mapping)
    ]
    text = _words(entry)
    addresses = [link[4:] for link in links if link.startswith("url:")]
    addresses += [address.rstrip(_MARKS) for address in _URL_RE.findall(text)]
    found = [
        _Name(path[1].rstrip("/"), is_linked=True, is_exact=bool(_LINE_RE.fullmatch(path[2])))
        for path in map(_PATH_LINK_RE.fullmatch, links)
        if path
    ]
    found += [
        _Name(path, is_linked=True)
        for address in addresses
        for path in _path_of_address(address, repo)
    ]
    for name in [*found, *_in_text(_URL_RE.sub(" ", text))]:
        path = name.path.removeprefix("./")
        if path and path[0] != ":" and path.isprintable() and ".." not in path.split("/"):
            yield replace(name, path=path)


def _in_text(text: str) -> Iterator[_Name]:
    """The words of a text that can be a path. One is exact when it is a path to a file, whose first
    folder is no host name, and when no other character of a name or of a pattern touches it."""
    for word in _TOKEN_RE.finditer(text):
        path = word[0].rstrip(".@+/~-")
        start, end = word.span()
        before, after = text[start - 1 : start], text[end : end + 1]
        is_whole = (
            path == word[0].rstrip("./")
            and (not before.strip() or before in _BEFORE_A_NAME)
            and (not after.strip() or after in _AFTER_A_NAME)
        )
        first, *rest = path.split("/")
        is_file = bool(rest) and "." not in first[1:] and bool(_EXTENSION_RE.search(path))
        yield _Name(path, is_exact=is_whole and is_file)


def _words(entry: Mapping[str, Any]) -> str:
    """The text of `entry` that a person or a program wrote."""
    return "\n".join(
        text
        for key in ("title", "body", "topic", "variants")
        for text in texts_of(entry.get(key, ""))
    )


def _path_of_address(address: str, repo: str) -> list[str]:
    """The path that an address of a file of `repo` on GitHub holds, or none."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return []
    # /<owner>/<name>/blob/<ref>/<path>
    steps = unquote(parts.path).strip("/").split("/")
    in_repo = parts.hostname == "github.com" and "/".join(steps[:2]).casefold() == repo
    return ["/".join(steps[4:])] if in_repo and steps[2:3] == ["blob"] else []


# ── the repository ────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Found:
    """What a tree holds of the names of one entry: the files that give text, the paths that are
    missing, and whether one of the names is there in any form but a folder."""

    files: tuple[str, ...]
    missing: tuple[str, ...]
    is_present: bool


@dataclass(frozen=True)
class _Tree:
    """The files of the head commit of a repository. A tree that GitHub cut is not complete, so it
    does not say which path is absent or has a name of its own."""

    commit: str
    modes: Mapping[str, str]
    by_name: Mapping[str, Sequence[str]]
    complete: bool

    def find(self, name: _Name) -> tuple[str, ...]:
        """The files that `name` can mean: the path itself, else each path that ends with it."""
        if name.path in self.modes:
            return (name.path,)
        if not self.complete or not name.is_path:
            return ()
        same = self.by_name.get(name.last, ())
        return tuple(path for path in same if path.endswith(f"/{name.path}"))

    def lacks(self, name: _Name) -> bool:
        """Whether `name` is missing: the whole tree has no path with its last name."""
        is_known = self.complete and name.is_exact and bool(_PLAIN_RE.fullmatch(name.path))
        return is_known and name.last not in self.by_name

    def resolve(self, names: Iterable[_Name]) -> _Found:
        """What the tree holds of `names`, in their order."""
        files: dict[str, None] = {}
        missing: dict[str, None] = {}
        is_present = False
        for name in names:
            found = [path for path in self.find(name) if self.modes[path] != _FOLDER_MODE]
            is_present = is_present or bool(found)
            if len(found) == 1 and self.modes[found[0]] in _FILE_MODES:
                files[found[0]] = None
            elif self.lacks(name):
                missing[name.path] = None
        return _Found(tuple(files), tuple(missing), is_present)


def _in_turns(paths: Sequence[Sequence[str]]) -> list[str]:
    """The paths of all entries, one of each entry in turns, so each entry of a conflict gets its
    files."""
    return list(dict.fromkeys(path for turn in zip_longest(*paths) for path in turn if path))


class _ReadsSpent(Exception):
    """The run made all its requests to GitHub."""


class _NoAnswer(Exception):
    """GitHub did not answer a request, or refused it."""


@dataclass
class EvidenceReader:
    """Reads the files for the cases of one run, while the `left` requests to GitHub last. The tree
    of a repository says which names are there, so an entry costs no request but for its files. The
    reader asks for each thing one time. A file that GitHub refuses leaves out the entries that name
    it. After `_FAILURES` failures in a row the reader asks nothing more of the repository."""

    left: int = 0
    _trees: dict[str, _Tree] = field(default_factory=dict)
    _texts: dict[tuple[str, str], str | _NoAnswer | None] = field(default_factory=dict)
    _failures: Counter[str] = field(default_factory=Counter)

    def of(self, entries: Sequence[Mapping[str, Any]]) -> Evidence | LeftOut:
        """The evidence for the case with `entries`, or why the case gets no call. A wait for GitHub
        that the run has no time for raises `GitHubRateLimitError`."""
        if not load_private_rules(load_settings().roadmap.brain.private_rules_path)[1]:
            return LeftOut.NO_RULES
        repo = _repository(entries)
        if repo is None:
            return LeftOut.NO_REPOSITORY
        try:
            with token_repository_scope(repo):
                if any(entry.get("visibility") == "public" for entry in entries):
                    visibility = repository_visibility(repo)
                    if visibility is not Visibility.PUBLIC:
                        unknown = visibility is Visibility.UNKNOWN
                        return LeftOut.GITHUB if unknown else LeftOut.PRIVATE
                return self._read(repo, entries)
        except _ReadsSpent:
            return LeftOut.READS
        except _NoAnswer:
            return LeftOut.GITHUB

    def _read(self, repo: str, entries: Sequence[Mapping[str, Any]]) -> Evidence | LeftOut:
        tree = self._tree(repo)
        named = [tree.resolve(_named(entry, repo)) for entry in entries]
        words = "\n".join(map(_words, entries))
        most = CONST_ROADMAP_BRAIN_REVIEW_FILES
        missing = tuple(_in_turns([found.missing for found in named])[:most])
        files = _in_turns([found.files for found in named])[:most]
        shown, refused = self._shown(repo, tree, files, words)
        # The model would not know that a named file is there, so a missing one alone decides
        # nothing beside it.
        if shown or (missing and not any(found.is_present for found in named)):
            return Evidence(tree.commit, tuple(shown), missing)
        if refused:
            return LeftOut.GATE
        return LeftOut.NO_PART if files else LeftOut.NO_FILE

    def _shown(
        self, repo: str, tree: _Tree, paths: Sequence[str], words: str
    ) -> tuple[list[ShownFile], bool]:
        """The parts of `paths` that go to the model, and whether the gate kept one out."""
        shown: list[ShownFile] = []
        left, refused = CONST_ROADMAP_BRAIN_REVIEW_CASE_BYTES, False
        for path in paths:
            text = self._text(repo, tree, path)
            if not text:
                continue
            most = min(left, CONST_ROADMAP_BRAIN_REVIEW_FILE_BYTES)
            file, kept_out = _cut(path, text, words, most)
            refused = refused or kept_out
            if file.parts:
                shown.append(file)
                left -= sum(len(part.text.encode()) for part in file.parts)
        return shown, refused

    def _tree(self, repo: str) -> _Tree:
        if repo not in self._trees:
            commit = self._ask(repo, lambda github: github.head_commit(repo))
            answer = self._ask(repo, lambda github: github.tree_at(repo, commit))
            modes = {entry.path: entry.mode for entry in answer.tree}
            by_name: dict[str, list[str]] = {}
            for path in modes:
                by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)
            self._trees[repo] = _Tree(commit, modes, by_name, not answer.truncated)
        return self._trees[repo]

    def _text(self, repo: str, tree: _Tree, path: str) -> str | None:
        key = (repo, path)
        if key not in self._texts:
            try:
                self._texts[key] = self._ask(
                    repo, lambda github: github.get_file_at(repo, path, tree.commit)
                )
            except _NoAnswer as refused:
                self._texts[key] = refused
        held = self._texts[key]
        if isinstance(held, _NoAnswer):
            raise held
        return held

    def _ask[T](self, repo: str, request: Callable[[GitHubClient], T]) -> T:
        """The answer of GitHub to one request."""
        if self._failures[repo] >= _FAILURES:
            raise _NoAnswer
        if not self.left:
            raise _ReadsSpent
        self.left -= 1
        try:
            answer = request(get_github_session().client)
        except GitHubRateLimitError:
            raise
        except DevOpsCLIError as exc:
            self._failures[repo] += 1
            logger.warning("brain review: GitHub does not answer: %s", type(exc).__name__)
            raise _NoAnswer from exc
        self._failures[repo] = 0
        return answer


def _repository(entries: Sequence[Mapping[str, Any]]) -> str | None:
    """The one repository of `entries`: their scope, or for the owner scope the repository of their
    note. None when an entry has none, when the entries differ, and for a repository that the
    Service does not serve, because the App can have no access to it."""
    found = {
        str((entry.get("provenance") or {}).get("repository") or "")
        if entry.get("scope") == OWNER_SCOPE
        else str(entry.get("scope", ""))
        for entry in entries
    }
    ref = repo_ref_or_none(found.pop()) if len(found) == 1 else None
    return ref.key if ref and ref.key in known_scopes() else None


# ── the text ──────────────────────────────────────────────────────────────────────────────


def _cut(path: str, text: str, words: str, most: int) -> tuple[ShownFile, bool]:
    """The parts of a file that go to the model, within `most` bytes, and whether the gate kept one
    out. A file above the limit gives the parts with the `words` of the entry first."""
    size = CONST_ROADMAP_BRAIN_REVIEW_PART_LINES
    rows = text.splitlines()
    starts = range(0, len(rows), size)
    parts = ["\n".join(rows[start : start + size]) for start in starts]
    order: Sequence[int] = range(len(parts))
    if len(text.encode()) > most:
        order = [match.index for match in bm25_scores(words, parts)]
    kept: list[int] = []
    refused = False
    for index in order:
        cost = len(parts[index].encode())
        if cost > most:
            continue
        if _is_clean(f"{path}\n{parts[index]}"):
            kept.append(index)
            most -= cost
        else:
            refused = True
    shown = tuple(
        FilePart(f"{starts[i] + 1}-{min(starts[i] + size, len(rows))}", parts[i])
        for i in sorted(kept)
    )
    return ShownFile(path, len(shown) == len(parts), shown), refused


def _is_clean(text: str) -> bool:
    """Whether a text of a file can go to a model, which can be a hosted one."""
    result = gate_text(text)
    private = set(result.private_rules) - {_SECURITY_RULE}
    return not (result.refused or private or result.injection)


__all__ = ["Evidence", "EvidenceReader", "FilePart", "LeftOut", "ShownFile", "folded"]
