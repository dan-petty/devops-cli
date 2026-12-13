"""The read-back of a safe write, and what it proves (#9355).

A reply that ends early gives no HTTP status, so `run_gh` reads the object back before it sends a
safe write again. The read-back is one GET of the same object, and its verdict compares the fields
that the write sent with the answer. A read-back that fails, that answers 404 to a PATCH, or that
holds no comparable field proves nothing, and the write keeps its failure.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from devops_cli.github.read_back import ReadBack, ReadBackVerdict, read_back, verdict

_PATCH = ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "title=x"]
_COMMENT = "repos/octo/repo/issues/comments/5"
_NOT_FOUND = "gh: Not Found (HTTP 404)"
_SERVER_ERROR = "gh: Server Error (HTTP 502)"


def _answer(
    returncode: int = 0, *, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    """A finished read-back, as `run_gh` returns it."""
    return subprocess.CompletedProcess(["gh", "api"], returncode, stdout=stdout, stderr=stderr)


def _read(api_args: list[str], *, input: str | None = None, cwd: Path | None = None) -> ReadBack:
    """The read-back of a write that `read_back` reads, which a test asserts is there."""
    back = read_back(api_args, input=input, cwd=cwd)
    assert back is not None
    return back


@pytest.mark.parametrize(
    ("api_args", "argv"),
    [
        pytest.param(_PATCH, ["api", "repos/octo/repo/issues/7"], id="patch"),
        pytest.param(
            ["-X", "PUT", "repos/octo/repo/issues/7", "-f", "title=x"],
            ["api", "repos/octo/repo/issues/7"],
            id="put",
        ),
        pytest.param(
            ["-X", "DELETE", _COMMENT],
            ["api", _COMMENT],
            id="delete-issue-comment",
        ),
        pytest.param(
            ["-X", "DELETE", "repos/octo/repo/pulls/comments/5"],
            ["api", "repos/octo/repo/pulls/comments/5"],
            id="delete-review-comment",
        ),
        pytest.param(
            ["-X", "DELETE", "repos/octo/repo/git/refs/heads/topic"],
            ["api", "repos/octo/repo/git/ref/heads/topic"],
            id="delete-git-ref",
        ),
        pytest.param(
            [
                "-X",
                "PATCH",
                "repos/octo/repo/issues/7",
                "-f",
                "title=x",
                "--hostname",
                "example.com",
            ],
            ["api", "repos/octo/repo/issues/7", "--hostname", "example.com"],
            id="patch-another-host",
        ),
    ],
)
def test_read_back_gets_the_object_that_the_write_changes(
    api_args: list[str], argv: list[str]
) -> None:
    """A PATCH or a PUT reads its own endpoint, and a DELETE reads the GET path of the same
    object: the singular path of a git ref, so no other ref hides its removal."""
    assert list(_read(api_args).argv) == argv


@pytest.mark.parametrize(
    "api_args",
    [
        pytest.param(["-X", "POST", "repos/octo/repo/issues", "-f", "title=x"], id="post"),
        pytest.param(["repos/octo/repo/issues", "-f", "title=x"], id="post-by-fields"),
        pytest.param(["repos/octo/repo/issues/7"], id="read"),
        pytest.param(
            ["graphql", "-f", "query=mutation { addStar(input: {}) { clientMutationId } }"],
            id="graphql-mutation",
        ),
        pytest.param(
            [
                "-X",
                "PATCH",
                "graphql",
                "-f",
                "query=mutation { addStar(input: {}) { clientMutationId } }",
            ],
            id="graphql-mutation-by-a-safe-method",
        ),
        pytest.param(["-X", "DELETE", "repos/octo/repo/issues/7/labels/bug"], id="delete-a-label"),
        pytest.param(["-X", "DELETE", "repos/octo/repo/issues/7"], id="delete-an-issue"),
    ],
)
def test_read_back_reads_no_unsafe_write_and_no_delete_without_a_get_route(
    api_args: list[str],
) -> None:
    """A REST POST, a read and a GraphQL mutation have no read-back, because a second send applies
    a change twice. A GraphQL endpoint has none whatever method its flags name. A DELETE whose
    path has no GET route of the same object has none either: the label removal answers 404 while
    the issue carries the label."""
    assert read_back(api_args) is None


def test_read_back_reads_the_fields_that_the_write_sends() -> None:
    """A `-f` field gives its name and its text, a JSON object body gives each of its top-level
    keys, and a typed field that reads a file gives no comparable field."""
    body = json.dumps({"title": "x", "labels": ["bug"], "body": "why"})

    assert (
        dict(_read(_PATCH).fields),
        dict(_read(["-X", "PATCH", "repos/octo/repo/issues/7", "--input", "-"], input=body).fields),
        dict(_read(["-X", "PATCH", "repos/octo/repo/issues/7", "-F", "key=@file"]).fields),
    ) == (
        {"title": "x"},
        {"title": "x", "labels": ("bug",), "body": "why"},
        {},
    )


def test_read_back_reads_a_list_field_as_the_values_that_it_sends() -> None:
    """A field name that ends in `[]` sends one value of a list, and it compares with the answer as
    a set."""
    back = _read(["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "labels[]=bug"])

    assert dict(back.fields) == {"labels": ("bug",)}


def test_read_back_reads_the_fields_of_a_body_file(tmp_path: Path) -> None:
    """A `--input` file gives the top-level keys of its JSON object, read from `cwd`."""
    (tmp_path / "body.json").write_text(json.dumps({"title": "x"}), encoding="utf-8")

    back = _read(["-X", "PATCH", "repos/octo/repo/issues/7", "--input", "body.json"], cwd=tmp_path)

    assert dict(back.fields) == {"title": "x"}


def test_read_back_reads_no_field_from_a_body_file_that_it_cannot_read(tmp_path: Path) -> None:
    """A `--input` file that is not there gives no comparable field, and the write keeps its
    read-back."""
    back = _read(["-X", "PATCH", "repos/octo/repo/issues/7", "--input", "gone.json"], cwd=tmp_path)

    assert dict(back.fields) == {}


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("not json", id="not-json"),
        pytest.param('["bug"]', id="list"),
        pytest.param("null", id="null"),
    ],
)
def test_read_back_reads_no_field_from_a_body_that_is_no_json_object(body: str) -> None:
    """A body that does not parse, or that holds no JSON object, gives no comparable field."""
    back = _read(["-X", "PATCH", "repos/octo/repo/issues/7", "--input", "-"], input=body)

    assert dict(back.fields) == {}


def test_read_back_reads_only_the_body_values_that_it_can_compare() -> None:
    """A string keeps its text, and a number, a boolean or null keeps its JSON text. A list of
    strings or of named objects keeps its names, and a nested object or a list of other values
    gives no field."""
    body = json.dumps(
        {
            "title": "x",
            "number": 7,
            "draft": True,
            "closed_at": None,
            "labels": ["bug", {"name": "docs"}],
            "milestone": {"title": "v1"},
            "assignees": [7],
        }
    )

    back = _read(["-X", "PATCH", "repos/octo/repo/issues/7", "--input", "-"], input=body)

    assert dict(back.fields) == {
        "title": "x",
        "number": "7",
        "draft": "true",
        "closed_at": "null",
        "labels": ("bug", "docs"),
    }


@pytest.mark.parametrize(
    ("api_args", "answer", "expected"),
    [
        pytest.param(
            _PATCH, _answer(stdout='{"title": "x"}'), ReadBackVerdict.APPLIED, id="applied"
        ),
        pytest.param(
            _PATCH, _answer(stdout='{"title": "y"}'), ReadBackVerdict.NOT_APPLIED, id="differs"
        ),
        pytest.param(
            _PATCH, _answer(stdout='{"number": 7}'), ReadBackVerdict.UNPROVEN, id="no-field"
        ),
        pytest.param(
            _PATCH,
            _answer(1, stderr=_SERVER_ERROR),
            ReadBackVerdict.UNPROVEN,
            id="read-back-failed",
        ),
        pytest.param(
            _PATCH, _answer(1, stderr=_NOT_FOUND), ReadBackVerdict.UNPROVEN, id="patch-404"
        ),
        pytest.param(
            ["-X", "DELETE", _COMMENT],
            _answer(1, stderr=_NOT_FOUND),
            ReadBackVerdict.APPLIED,
            id="delete-gone",
        ),
        pytest.param(
            ["-X", "DELETE", _COMMENT],
            _answer(stdout='{"id": 5}'),
            ReadBackVerdict.NOT_APPLIED,
            id="delete-still-there",
        ),
        pytest.param(
            ["-X", "DELETE", _COMMENT],
            _answer(1, stderr=_SERVER_ERROR),
            ReadBackVerdict.UNPROVEN,
            id="delete-read-back-failed",
        ),
        pytest.param(
            _PATCH, _answer(stdout="not json"), ReadBackVerdict.UNPROVEN, id="answer-not-json"
        ),
        pytest.param(
            ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "number=7"],
            _answer(stdout='{"number": 7}'),
            ReadBackVerdict.APPLIED,
            id="number",
        ),
        pytest.param(
            ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "labels[]=bug"],
            _answer(stdout='{"labels": [{"name": "bug"}]}'),
            ReadBackVerdict.APPLIED,
            id="list-of-named-objects",
        ),
        pytest.param(
            ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "labels=bug"],
            _answer(stdout='{"labels": ["bug"]}'),
            ReadBackVerdict.UNPROVEN,
            id="list-answer-to-a-text-field",
        ),
        pytest.param(
            ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "labels[]=bug"],
            _answer(stdout='{"labels": [7]}'),
            ReadBackVerdict.UNPROVEN,
            id="list-of-other-values",
        ),
        pytest.param(
            ["-X", "PATCH", "repos/octo/repo/issues/7", "-f", "milestone=x"],
            _answer(stdout='{"milestone": {"title": "v1"}}'),
            ReadBackVerdict.UNPROVEN,
            id="nested-object",
        ),
    ],
)
def test_verdict_states_what_the_read_back_proves(
    api_args: list[str], answer: subprocess.CompletedProcess[str], expected: ReadBackVerdict
) -> None:
    """A comparable field that equals is `APPLIED` and one that differs is `NOT_APPLIED`. A failed
    read-back, a 404 answer to a PATCH and an answer with no comparable field are `UNPROVEN`. A
    DELETE is `APPLIED` on 404, because the same path answers 200 while the object is there. A
    field compares only with an answer of the same shape: a number as its JSON text, and a list
    as its names."""
    assert verdict(_read(api_args), answer) == expected
