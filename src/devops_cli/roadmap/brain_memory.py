"""The memory notes of the agent harnesses, read as brain proposals (#9696, decisions 2 and 7 of
#9643).

`read_notes` reads the notes of one checkout and writes nothing. A worktree has no notes of its own,
so the caller gives the main checkout.

| Harness | Where | One note is |
| :--- | :--- | :--- |
| Claude Code | `~/.claude/projects/<checkout>/memory/*.md` | a file with YAML front matter |
| Kilo | `<data folder>/kilo/memory/<slug>/`, whose `manifest.json` names the checkout | one line `- key :: value` of `project.md`, `environment.md` or `corrections.md` |

**The identifier** is the hash of the client, the harness, the repository and the name of the note:
the file name with no suffix, or `<file>:<key>` for Kilo. The server makes the same one.

**A note that stays here.** `MEMORY.md` and `hub-*.md` are lists of notes. A note that cites
`entry:<id>` comes from the brain. A note with one of `KEPT_RULES` is held back with that rule, and
so is a note for the user. The endpoint takes a note as the arguments of a command, so a note that
cannot be one (`_is_text`) is `unparseable` here, and it stops no other note.

**The sources** are the typed links, the web addresses, and the short forms of an item or an ADR that
name one place (`note_sources`). A plain `#12` counts only in a note that names no other repository,
because it could be an item of that one.

No text of a note goes into a log line or an error.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import cached_property
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

import yaml
from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin
from platformdirs import user_data_path

from devops_cli.ai.agent_audit.sources import _CLAUDE_PROJECTS, _project_dir_name
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.brain_store import (
    _MAX_SOURCE,
    _MAX_TITLE,
    MAX_LINKS,
    OWNER_SCOPE,
    REVIEW_DAYS,
    WORKSTATION_CLIENT,
    Adapter,
    Harness,
    Note,
    ProposalRequest,
    note_identifier,
    request_rev,
)

logger = logging.getLogger(__name__)

UNPARSEABLE: Final = "unparseable"
NO_SOURCE: Final = "no_source"
TOO_LARGE: Final = "too_large"
DUPLICATE_KEY: Final = "duplicate_key"
TYPE_USER: Final = "type_user"
# The rules of a note whose older text can stay in the brain. Each other rule ends that text too.
KEPT_RULES: Final = frozenset({UNPARSEABLE, NO_SOURCE, TOO_LARGE, DUPLICATE_KEY})

_FRONT_MATTER: Final = MarkdownIt("zero").use(front_matter_plugin)
_SECURITY_HUB: Final = "hub-security.md"
_KINDS: Final = {"feedback": "lesson", "project": "insight", "reference": "reference"}
_KILO_KINDS: Final = {"project": "insight", "environment": "environment", "corrections": "lesson"}
_KILO_LINE: Final = re.compile(r"- (?P<key>\S.*?) :: (?P<value>.*\S)")
_STATE_DAYS: Final = 30
# Each expression reads a long word one time only. A repeat that can start in the middle of a word
# has a left bound or a limit, or its time grows with the square of the word.
_HUB_LINK: Final = re.compile(r"\[\[([^\[\]|#\n]+)|\]\((?:\./)?([^)\s#]{1,255})\.md[)#]")
_CITES_ENTRY: Final = re.compile(r"\bentry:[0-9a-f]{6,16}\b")
_OWNER_DECISION: Final = re.compile(r"\bowner \d{4}-\d{2}-\d{2}\b", re.IGNORECASE)
_EACH_REPOSITORY: Final = re.compile(
    r"\b(?:all|each|every)(?: of)?(?: the| our)? repo(?:s|sitory|sitories)?\b", re.IGNORECASE
)
_DATED_STATE: Final = re.compile(
    r"\b(?:measured|rate-limited|as of)\b[^\n.]{0,40}\d{4}-\d{2}-\d{2}", re.IGNORECASE
)
_LINK: Final = re.compile(r"(?:(?<![\w:/-])(?:gh|adr|path|url):|\bhttps?://)[^\s<>\"'`)\]]+")
_AFTER_LINK: Final = ".,;:!?*_"
# An item with the name before it: `owner/name#12`, `homelab#12`, `homelab PR #12` and `#12`.
_ITEM: Final = re.compile(
    r"(?<![\w./&-])(?:(?P<name>[\w.-]+(?:/[\w.-]+)?)"
    r"(?P<gap>(?:'s)? (?:(?:PR|issue|item|pull request)s? )?)?)?#(?P<number>[1-9]\d{0,5})(?![\w-])"
)
_ADR: Final = re.compile(
    r"(?:(?<![\w./-])(?P<name>[\w./-]+)(?:'s)? )?\bADR[- ]?(?P<number>\d{4})\b"
)


@dataclass(frozen=True)
class MemoryNote:
    """One note that can go to the brain, as the proposal that sends it."""

    name: str
    harness: Harness
    identifier: str
    request: ProposalRequest

    @cached_property
    def rev(self) -> str:
        """The rev that the server gives the text of the note."""
        return request_rev(self.request)

    @property
    def scope(self) -> str:
        """The scope of the entry, as a row of the server names it."""
        return self.request.scope.casefold()


@dataclass(frozen=True)
class HeldNote:
    """One note that stays on the workstation, and the rule that holds it."""

    name: str
    harness: Harness
    identifier: str
    rule: str


@dataclass
class MemoryNotes:
    """The notes of one checkout. `kept` holds the identifiers whose entry stays with no word about
    the note: it comes from the brain, or its file is now a link, which the reader does not follow.
    `whole` names each harness whose folder holds a note and was read to its end, so a note that is
    not here was deleted."""

    repo: str
    notes: list[MemoryNote] = field(default_factory=list)
    held: list[HeldNote] = field(default_factory=list)
    kept: set[str] = field(default_factory=set)
    whole: set[Harness] = field(default_factory=set)

    def names(self) -> dict[str, str]:
        """The name of each note by its identifier."""
        every: list[MemoryNote | HeldNote] = [*self.notes, *self.held]
        return {note.identifier: note.name for note in every}


@dataclass(frozen=True)
class _Text:
    """One note as its harness holds it. `kind` is None for a note that its writer keeps for the
    user, and `security` is the class that a list of notes gives."""

    harness: Harness
    name: str
    title: str
    body: str
    kind: str | None
    modified: datetime
    security: bool = False


def _identifier(harness: Harness, repo: str, name: str) -> str:
    return note_identifier(WORKSTATION_CLIENT, harness, repo, name)


# ── the rules of a note ───────────────────────────────────────────────────────────────────


def _named_repositories(text: str, repos: Sequence[str]) -> frozenset[str]:
    """The repositories of `repos` that `text` names, as `owner/name` or as the name alone."""
    found = set()
    for repo in repos:
        name = re.escape(repo.rpartition("/")[2])
        owner = re.escape(repo.rpartition("/")[0])
        if re.search(rf"(?<![\w./-])(?:{owner}/)?{name}(?![\w/-])", text, re.IGNORECASE):
            found.add(repo.casefold())
    return frozenset(found)


def _is_address(link: str) -> bool:
    """Whether a web address can be read. The placeholders `https://[your-host]:80` and
    `http://localhost:PORT` cannot. The endpoint refuses a record with such a source (#11851)."""
    try:
        _ = urlsplit(link).port  # a port that is no number raises here
    except ValueError:
        return False
    return True


def note_sources(text: str, repo: str, repos: Sequence[str]) -> tuple[str, ...]:
    """The typed links of `text`, each once, in the order of the text.

    A typed link (`gh:`, `adr:`, `path:`, `url:`) stays, and a web address becomes a `url:` link.
    `owner/name#12` is an item of that repository, and so is `name #12` for a name of `repos`. A
    plain `#12` is an item of `repo` and `ADR 0044` is one of its records, but not when `text` names
    another repository of `repos`: the number could be one of that repository. A link that is too
    long for the endpoint is left out."""
    own, others = repo.casefold(), _named_repositories(text, repos) - {repo.casefold()}
    known = {name: held for held in repos for name in (held, held.rpartition("/")[2])}
    known = {name.casefold(): held.casefold() for name, held in known.items()}
    found: list[tuple[int, str]] = []
    for match in _LINK.finditer(text):
        link = match[0].rstrip(_AFTER_LINK)
        address = link.removeprefix("url:")
        if address.startswith("http"):
            link = f"url:{address}"
        if not link.startswith("url:") or _is_address(address):
            found.append((match.start(), link))
    rest = _LINK.sub(lambda link: " " * len(link[0]), text)
    for match in _ITEM.finditer(rest):
        name, is_joined = match["name"] or "", bool(match["name"]) and match["gap"] is None
        place = known.get(name.casefold())
        if place is None and is_joined:
            place = name if "/" in name and not name.endswith(".md") else None
        elif place is None and not others:
            place = own
        if place is not None:
            found.append((match.start(), f"gh:{place}#{match['number']}"))
    for match in _ADR.finditer(rest):
        if not others or known.get((match["name"] or "").casefold()) == own:
            found.append((match.start(), f"adr:{match['number']}"))
    refs = dict.fromkeys(ref for _, ref in sorted(found) if len(ref) <= _MAX_SOURCE)
    return tuple(refs)[:MAX_LINKS]


def _review_by(kind: str, text: str, modified: datetime) -> datetime | None:
    """The time of the next review. A decision has none, and a text that tells the state of a date
    is due first."""
    days = REVIEW_DAYS.get(kind)
    if days is None:
        return None
    return modified + timedelta(days=_STATE_DAYS if _DATED_STATE.search(text) else days)


def _title_and_body(text: _Text) -> tuple[str, str]:
    """The title on one line and the body. A title that is too long is cut, and the body then starts
    with the whole one. The endpoint takes no argument that starts with a hyphen, so such a body
    starts with a line break."""
    title, body = " ".join(text.title.split()).lstrip("- ") or text.name, text.body.strip()
    if len(title) > _MAX_TITLE:
        title, body = f"{title[: _MAX_TITLE - 1].rstrip()}…", f"{title}\n\n{body}"
    return title, f"\n{body}" if body.startswith("-") else body


def _is_text(words: str) -> bool:
    """Whether an argument of a command can hold `words`: no NUL byte, and no half of a character."""
    try:
        return b"\0" not in words.encode("utf-8")
    except UnicodeEncodeError:
        return False


def _add(found: MemoryNotes, text: _Text, repos: Sequence[str], max_bytes: int) -> None:
    """Put `text` in the notes that can go to the brain, or in those that stay. The size comes before
    the search for the sources, so that a large note takes no long time."""
    words = f"{text.title}\n{text.body}"
    identifier = _identifier(text.harness, found.repo, text.name)

    def hold(rule: str) -> None:
        found.held.append(HeldNote(text.name, text.harness, identifier, rule))

    if text.kind is None:
        return hold(TYPE_USER)
    if _CITES_ENTRY.search(words):
        found.kept.add(identifier)
        return None
    if not _is_text(f"{text.name}\n{words}") or text.name.startswith("-"):
        return hold(UNPARSEABLE)
    title, body = _title_and_body(text)
    if not body.strip():
        return hold(UNPARSEABLE)
    if len(body.encode("utf-8")) > max_bytes:
        return hold(TOO_LARGE)
    sources = note_sources(words, found.repo, repos)
    if not sources:
        return hold(NO_SOURCE)
    kind = "decision" if _OWNER_DECISION.search(words) else text.kind
    is_shared = (
        kind == "decision"
        or len(_named_repositories(words, repos)) > 1
        or _EACH_REPOSITORY.search(words) is not None
    )
    try:
        valid_from = text.modified.astimezone(UTC)
        review_by = _review_by(kind, words, valid_from)
    except OverflowError:
        return hold(UNPARSEABLE)
    note = Note(
        repository=found.repo,
        harness=text.harness,
        adapter=Adapter.MEMORY,
        valid_from=valid_from,
        review_by=review_by,
        security=text.security,
    )
    request = ProposalRequest(
        op="add",
        kind=kind,
        scope=OWNER_SCOPE if is_shared else found.repo,
        title=title,
        body=body,
        origin_key=text.name,
        sources=sources,
        note=note,
    )
    found.notes.append(MemoryNote(text.name, text.harness, identifier, request))
    return None


# ── Claude Code ───────────────────────────────────────────────────────────────────────────


def _moment(value: object, path: Path) -> datetime:
    """The time that the front matter gives, or the time of the file."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            value = None
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    if not isinstance(value, datetime):
        return datetime.fromtimestamp(path.stat().st_mtime, UTC)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _name(path: Path) -> str:
    """The file name with no suffix, as text: a byte that is no UTF-8 is a question mark."""
    return path.stem.encode("utf-8", "replace").decode("utf-8")


def _by_key(value: object) -> dict[str, Any] | None:
    """The mapping `value` with its keys in small letters; None for any other value."""
    if not isinstance(value, dict):
        return None
    return {str(key).strip().casefold(): held for key, held in value.items()}


def _type(places: Sequence[dict[str, Any]]) -> str | None:
    """The type of a note, in small letters: `user` when one of the places says so, else the first one
    that is given. None stands for a type that is no text: nobody can tell if it is `user`."""
    given = [place["type"] for place in places if place.get("type") is not None]
    types = [held.strip().casefold() for held in given if isinstance(held, str)]
    if "user" in types:
        return "user"
    if len(types) < len(given):
        return None
    return next(filter(None, types), "")


def _claude_text(path: Path, linked: frozenset[str]) -> _Text | None:
    """The note of `path`; None for a file that has no readable name or front matter."""
    try:
        text = path.read_text(encoding="utf-8")
        tokens = _FRONT_MATTER.parse(text)
        if not tokens or tokens[0].type != "front_matter" or tokens[0].map is None:
            return None
        data = _by_key(yaml.safe_load(tokens[0].content))
        metadata = None if data is None else _by_key(data.get("metadata") or {})
        if data is None or metadata is None or (kind := _type((metadata, data))) is None:
            return None
        names = {path.stem.casefold(), str(data.get("name") or "").casefold()}
        return _Text(
            harness=Harness.CLAUDE_CODE,
            name=path.stem,
            title=str(data.get("description") or ""),
            body="\n".join(text.splitlines()[tokens[0].map[1] :]),
            kind=None if kind == "user" else _KINDS.get(kind, "insight"),
            modified=_moment((data | metadata).get("modified"), path),
            security=not names.isdisjoint(linked),
        )
    except OSError, ValueError, OverflowError, RecursionError, yaml.YAMLError:
        return None


def _hub_links(folder: Path) -> frozenset[str]:
    """The names of the notes that the list of the security notes links. A list that cannot be read
    raises `OSError` or `ValueError`: with no class, its notes could leave the workstation."""
    path = folder / _SECURITY_HUB
    if not path.is_file():
        return frozenset()
    links = _HUB_LINK.findall(path.read_text(encoding="utf-8"))
    return frozenset((wiki or file).strip().casefold() for wiki, file in links)


def _read_claude(found: MemoryNotes, root: Path) -> Iterator[_Text]:
    folder = Path.home() / _CLAUDE_PROJECTS / _project_dir_name(root) / "memory"
    if not folder.is_dir():
        return
    linked = _hub_links(folder)
    for path in sorted(folder.glob("*.md")):
        if path.name == "MEMORY.md" or path.name.startswith("hub-"):
            continue
        name = _name(path)
        identifier = _identifier(Harness.CLAUDE_CODE, found.repo, name)
        if path.is_symlink() or not path.is_file():
            found.kept.add(identifier)
            continue
        found.whole.add(Harness.CLAUDE_CODE)
        text = _claude_text(path, linked) if name == path.stem else None
        if text is None:
            found.held.append(HeldNote(name, Harness.CLAUDE_CODE, identifier, UNPARSEABLE))
            continue
        yield text


# ── Kilo ──────────────────────────────────────────────────────────────────────────────────


def _kilo_folder(root: Path) -> Path | None:
    """The memory folder whose manifest names `root`."""
    for manifest in sorted((user_data_path("kilo") / "memory").glob("*/manifest.json")):
        try:
            canonical = json.loads(manifest.read_text(encoding="utf-8")).get("canonical")
        except OSError, ValueError, AttributeError, RecursionError:
            logger.debug("A manifest of the Kilo memory cannot be read.")
            continue
        if isinstance(canonical, str) and Path(canonical) == root:
            return manifest.parent
    return None


def _read_kilo(found: MemoryNotes, root: Path) -> Iterator[_Text]:
    """The notes of the three files. A line that is no note has no key, so nobody can tell which
    note it was: no note of Kilo then counts as deleted. The same is true for a file that is now a
    link. The first line of a key is the note, and each later one with that key stays here."""
    folder, texts, is_whole = _kilo_folder(root), {}, True
    if folder is None:
        return
    for stem, kind in _KILO_KINDS.items():
        path = folder / f"{stem}.md"
        if path.is_symlink() or not path.is_file():
            is_whole = is_whole and not path.is_symlink() and not path.exists()
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        except OSError, ValueError, OverflowError:
            lines, modified, is_whole = [], datetime.now(UTC), False
        for number, line in enumerate(lines, start=1):
            if not line.startswith("- "):
                continue
            match = _KILO_LINE.fullmatch(line.rstrip())
            name = f"{stem}:{match['key'] if match else number}"
            if match is None or name in texts:
                is_whole = is_whole and match is not None
                rule, name = DUPLICATE_KEY if match else UNPARSEABLE, f"{stem}:{number}"
                identifier = _identifier(Harness.KILO, found.repo, name)
                found.held.append(HeldNote(name, Harness.KILO, identifier, rule))
                continue
            texts[name] = _Text(Harness.KILO, name, match["key"], match["value"], kind, modified)
    if texts and is_whole:
        found.whole.add(Harness.KILO)
    yield from texts.values()


def read_notes(root: Path, repo: str) -> MemoryNotes:
    """The notes of the main checkout `root` of `repo`."""
    settings, found = load_settings(), MemoryNotes(repo)
    for read in (_read_claude, _read_kilo):
        for text in read(found, root):
            _add(found, text, settings.service.repos, settings.roadmap.brain.entry_max_bytes)
    return found


__all__ = ["KEPT_RULES", "HeldNote", "MemoryNote", "MemoryNotes", "note_sources", "read_notes"]
