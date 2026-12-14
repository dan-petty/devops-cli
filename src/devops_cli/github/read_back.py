"""The read-back of a safe write and its verdict (#9355).

GitHub sometimes ends its reply to a write before the JSON body is complete, and `gh` then writes
`unexpected end of JSON input` to stderr. Such a reply gives no HTTP status, so a caller cannot
know whether GitHub applied the write. A safe write is sent again only when a read-back proves
that GitHub did not apply it.

A safe write is a `gh api` REST PATCH, PUT or DELETE. The read-back is one GET of the object that
the write changes: the same endpoint for a PATCH or a PUT, and the GET path of the same object for
a DELETE. `verdict` compares the fields that the write sent with the answer: `APPLIED` when every
comparable field equals, `NOT_APPLIED` when one differs, and `UNPROVEN` when the read-back fails
or holds no comparable field. A REST POST and a GraphQL mutation have no read-back, because a
second send applies a change twice.

Many DELETE paths have no GET route of the same object: the removal of a label answers HTTP 404
while the issue carries the label. A read-back of such a path would report a removal that never
happened, so `_DELETE_READ_PATHS` holds only the paths whose GET route is proved, and a DELETE
that matches none of them has no read-back.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_GH_API_FIELD_SEPARATOR,
    CONST_GH_API_FILE_VALUE_PREFIX,
    CONST_GH_API_GRAPHQL_ENDPOINT,
    CONST_GH_API_STDIN_PATH,
    CONST_GH_API_SUBCOMMAND,
)
from devops_cli.github.error_classifier import gh_http_status
from devops_cli.github.request_classifier import GhApiArgs, parse_gh_api_args

# The methods whose second send sets or removes the same state, so a read-back can prove that
# GitHub did not apply the first one.
_SAFE_WRITE_METHODS: Final[frozenset[str]] = frozenset({"PATCH", "PUT", "DELETE"})
_DELETE_METHOD: Final[str] = "DELETE"
# The suffix of a field that sends one value of a list, as `gh api -f labels[]=bug` does.
_LIST_FIELD_SUFFIX: Final[str] = "[]"
# The key that an object of a list carries as its name, such as the `labels` of an issue.
_NAME_KEY: Final[str] = "name"
_HOSTNAME_FLAG: Final[str] = "--hostname"
# The answer of the read-back for a field name that it does not hold.
_MISSING: Final = object()

FieldValue = str | tuple[str, ...]
"""What a write sent under one field name: its text, or the values of its list."""


class ReadBackVerdict(StrEnum):
    """What a read-back proves about the write that it reads."""

    APPLIED = "applied"
    NOT_APPLIED = "not_applied"
    UNPROVEN = "unproven"


@dataclass(frozen=True, slots=True)
class ReadBack:
    """The GET that reads a safe write back, and the fields that the write sent.

    `argv` is the `gh api` arguments of the read-back, with no leading `gh`. `fields` holds each
    field name that the write sent with the value that it sent, and leaves out a field whose value
    the read-back cannot compare.
    """

    method: str
    endpoint: str
    fields: tuple[tuple[str, FieldValue], ...]
    argv: tuple[str, ...]

    @property
    def removes(self) -> bool:
        """Whether the write removes its object, whose read-back proves the removal by a 404, so
        the success of such a write carries no body."""
        return self.method == _DELETE_METHOD


# The DELETE paths whose GET route answers the same object, and the GET path of each. A path
# matches only when the object it names exists while the object does, so a 404 proves a removal.
_DELETE_READ_PATHS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    # The plural path answers a list of prefix matches, and 200 for a removed ref when another ref
    # starts with its name; the singular path answers one exact ref or 404.
    (
        re.compile(r"repos/(?P<owner>[^/]+)/(?P<repo>[^/]+)/git/refs/(?P<ref>.+)"),
        "repos/{owner}/{repo}/git/ref/{ref}",
    ),
    (
        re.compile(r"repos/(?P<owner>[^/]+)/(?P<repo>[^/]+)/issues/comments/(?P<id>[^/]+)"),
        "repos/{owner}/{repo}/issues/comments/{id}",
    ),
    (
        re.compile(r"repos/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pulls/comments/(?P<id>[^/]+)"),
        "repos/{owner}/{repo}/pulls/comments/{id}",
    ),
)


def read_back(
    api_args: Sequence[str], *, input: str | None = None, cwd: Path | None = None
) -> ReadBack | None:
    """The read-back of the safe write that `api_args`, the arguments after `gh api`, sends, or
    None when the write is no REST PATCH, PUT or DELETE, or its DELETE path has no GET route."""
    args = parse_gh_api_args(api_args)
    if args is None or args.endpoint is None or args.method not in _SAFE_WRITE_METHODS:
        return None
    if args.endpoint == CONST_GH_API_GRAPHQL_ENDPOINT:
        return None
    read_path = _read_path(args.method, args.endpoint)
    if read_path is None:
        return None
    return ReadBack(
        method=args.method,
        endpoint=args.endpoint,
        fields=_sent_fields(args, input=input, cwd=cwd),
        argv=_read_argv(read_path, hostname=args.hostname),
    )


def verdict(write: ReadBack, answer: subprocess.CompletedProcess[str]) -> ReadBackVerdict:
    """What the read-back `answer` proves about `write`: that GitHub applied it, that it did not,
    or nothing."""
    if write.removes:
        return _delete_verdict(answer)
    return _write_verdict(write, answer)


def _read_path(method: str, endpoint: str) -> str | None:
    """The GET path of the object that a write to `endpoint` changes: the same path for a PATCH or
    a PUT, and the proved GET path of a DELETE, or None when it has none."""
    if method != _DELETE_METHOD:
        return endpoint
    for shape, read_path in _DELETE_READ_PATHS:
        found = shape.fullmatch(endpoint)
        if found is not None:
            return read_path.format(**found.groupdict())
    return None


def _read_argv(read_path: str, *, hostname: str | None) -> tuple[str, ...]:
    """The `gh api` arguments of one GET of `read_path`, on the host that the write named.

    No flag of the write is copied: a `--jq` or an `--include` of the write would hide the body,
    and a header of the write is no part of the read."""
    argv = [CONST_GH_API_SUBCOMMAND, read_path]
    if hostname is not None:
        argv += [_HOSTNAME_FLAG, hostname]
    return tuple(argv)


def _sent_fields(
    args: GhApiArgs, *, input: str | None, cwd: Path | None
) -> tuple[tuple[str, FieldValue], ...]:
    """The fields that the write sends, with the value of each: its `-f` and `-F` fields, then the
    top-level keys of its JSON object body."""
    sent: dict[str, str | list[str]] = {}
    for field in args.raw_fields:
        _add_field(sent, field, reads_a_file=False)
    for field in args.typed_fields:
        _add_field(sent, field, reads_a_file=True)
    if args.input_path is not None:
        sent.update(_body_fields(_read_body(args.input_path, input=input, cwd=cwd)))
    return tuple(
        (name, tuple(value) if isinstance(value, list) else value) for name, value in sent.items()
    )


def _add_field(sent: dict[str, str | list[str]], field: str, *, reads_a_file: bool) -> None:
    """Add the field `name=value` to `sent`, where a name that ends in `[]` adds one value of its
    list. A typed field whose value starts with `@` reads a file, so it adds nothing."""
    name, _, value = field.partition(CONST_GH_API_FIELD_SEPARATOR)
    if reads_a_file and value.startswith(CONST_GH_API_FILE_VALUE_PREFIX):
        return
    if not name.endswith(_LIST_FIELD_SUFFIX):
        sent[name] = value
        return
    key = name.removesuffix(_LIST_FIELD_SUFFIX)
    current = sent.get(key)
    sent[key] = [*(current if isinstance(current, list) else ()), value]


def _read_body(path: str, *, input: str | None, cwd: Path | None) -> str | None:
    """The body that the write sends for `path`: stdin for `-`, else the file relative to `cwd`;
    None when it cannot be read."""
    if path == CONST_GH_API_STDIN_PATH:
        return input
    try:
        return ((cwd or Path()) / path).read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None


def _body_fields(body: str | None) -> dict[str, str | list[str]]:
    """Each top-level key of the JSON object `body` that the read-back can compare, with its
    value; no key when `body` is no JSON object."""
    try:
        data = json.loads(body) if body is not None else None
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        name: comparable
        for name, value in data.items()
        if (comparable := _comparable(value)) is not None
    }


def _comparable(value: object) -> str | list[str] | None:
    """The form that a body value compares in: a string as it is, a number, a boolean or null as
    its JSON text, and a list of strings or of named objects as its list. Any other shape, and a
    nested object, compares in no form."""
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, bool | int | float):
        return json.dumps(value)
    if isinstance(value, list):
        return _names(value)
    return None


def _names(values: list[object]) -> list[str] | None:
    """The values of a list of strings, or of objects that each hold a `name`, or None when the
    list holds anything else."""
    names: list[str] = []
    for value in values:
        if isinstance(value, str):
            names.append(value)
        elif isinstance(value, dict) and isinstance(value.get(_NAME_KEY), str):
            names.append(value[_NAME_KEY])
        else:
            return None
    return names


def _delete_verdict(answer: subprocess.CompletedProcess[str]) -> ReadBackVerdict:
    """A 200 proves that the object is there, and a 404 that it is gone. Any other answer, such as
    a 5xx or a rate limit, proves neither."""
    status = gh_http_status(answer.stderr or "")
    if answer.returncode == 0 or status == HTTPStatus.OK:
        return ReadBackVerdict.NOT_APPLIED
    if status == HTTPStatus.NOT_FOUND:
        return ReadBackVerdict.APPLIED
    return ReadBackVerdict.UNPROVEN


def _write_verdict(write: ReadBack, answer: subprocess.CompletedProcess[str]) -> ReadBackVerdict:
    """The verdict on a PATCH or a PUT: a failed read-back, and one that holds no comparable field,
    prove nothing."""
    if answer.returncode != 0:
        return ReadBackVerdict.UNPROVEN
    body = _json_object(answer.stdout)
    if body is None:
        return ReadBackVerdict.UNPROVEN
    compared = [
        equal
        for name, sent in write.fields
        if (equal := _equals(sent, body.get(name, _MISSING))) is not None
    ]
    if not compared:
        return ReadBackVerdict.UNPROVEN
    return ReadBackVerdict.APPLIED if all(compared) else ReadBackVerdict.NOT_APPLIED


def _json_object(text: str | None) -> dict[str, object] | None:
    """The JSON object that `text` holds, or None when it holds no JSON object."""
    try:
        data = json.loads(text) if text else None
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _equals(sent: FieldValue, answer: object) -> bool | None:
    """Whether the answer holds the value that the write sent, or None when the two cannot be
    compared."""
    if answer is _MISSING:
        return None
    if isinstance(answer, str):
        return sent == answer if isinstance(sent, str) else None
    if answer is None or isinstance(answer, bool | int | float):
        return json.dumps(answer) == sent if isinstance(sent, str) else None
    if isinstance(answer, list):
        names = _names(answer)
        return set(names) == set(sent) if names is not None and isinstance(sent, tuple) else None
    return None
