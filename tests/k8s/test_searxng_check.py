"""What a reply of the SearXNG service must hold for `devops k8s searxng-check` to pass it (#3929).

The pinned image answers `GET /search?format=json` with a JSON object of seven keys (`answers`,
`corrections`, `infoboxes`, `query`, `results`, `suggestions` and `unresponsive_engines`). The
format `json` must be in `search.formats`, or the service answers HTTP 403 (`searx/webapp.py`).
Nine scraping and keyed engines must stay off. `reply_problems` returns one text for each point
that fails, and an empty list is a pass.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from devops_cli.k8s.searxng_check import judge_search, reply_problems, search_specs

_KEYS = (
    "answers",
    "corrections",
    "infoboxes",
    "query",
    "results",
    "suggestions",
    "unresponsive_engines",
)
_HIT = {"url": "https://example.com/a", "title": "A", "content": "B", "engine": "duckduckgo"}


def _reply(**changes: Any) -> dict[str, Any]:
    reply: dict[str, Any] = {
        "query": "test",
        "results": [_HIT],
        "answers": [],
        "corrections": [],
        "infoboxes": [],
        "suggestions": [],
        "unresponsive_engines": [],
    }
    reply.update(changes)
    return reply


def _body(reply: object) -> bytes:
    return json.dumps(reply).encode()


def test_a_full_reply_with_a_hit_has_no_problem() -> None:
    assert reply_problems(200, _body(_reply())) == []


@pytest.mark.parametrize("key", _KEYS)
def test_a_reply_without_a_key_has_one_problem_that_names_the_key(key: str) -> None:
    reply = _reply()
    del reply[key]

    problems = reply_problems(200, _body(reply))

    assert [key in problem for problem in problems] == [True]


def test_unresponsive_engines_that_is_a_string_is_a_problem_that_names_it() -> None:
    problems = reply_problems(200, _body(_reply(unresponsive_engines="duckduckgo: timeout")))

    assert [("unresponsive_engines" in problem) for problem in problems] == [True]


def test_http_403_is_a_problem_that_names_the_search_formats_setting() -> None:
    problems = reply_problems(403, b"<html>Forbidden</html>")

    assert [("search.formats" in problem) for problem in problems] == [True]


@pytest.mark.parametrize("status", [400, 500, 502])
def test_another_status_is_a_problem_that_names_the_status(status: int) -> None:
    problems = reply_problems(status, _body(_reply()))

    assert [str(status) in problem for problem in problems] == [True]


@pytest.mark.parametrize("body", [b"not json", b"[]", b'"text"', b""])
def test_a_body_that_is_no_json_object_is_one_problem(body: bytes) -> None:
    assert len(reply_problems(200, body)) == 1


def test_a_reply_without_a_hit_is_a_problem_unless_the_caller_expects_none() -> None:
    body = _body(_reply(results=[]))

    assert (
        [("hit" in problem) for problem in reply_problems(200, body)],
        reply_problems(200, body, expect_hits=False),
    ) == ([True], [])


@pytest.mark.parametrize(
    "engine",
    [
        "google",
        "bing",
        "brave",
        "brave.news",
        "braveapi",
        "mojeek",
        "qwant",
        "stackoverflow",
        "askubuntu",
        "superuser",
    ],
)
def test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine(engine: str) -> None:
    body = _body(_reply(results=[_HIT, {**_HIT, "engine": engine}]))

    problems = reply_problems(200, body)

    assert [engine in problem for problem in problems] == [True]


@pytest.mark.parametrize("engine", ["bing", "stackoverflow"])
def test_an_engine_that_stays_off_and_is_listed_as_unresponsive_is_a_problem(engine: str) -> None:
    body = _body(_reply(unresponsive_engines=[[engine, "CAPTCHA"], ["duckduckgo", "timeout"]]))

    problems = reply_problems(200, body)

    assert [(engine in problem) for problem in problems] == [True]


def test_a_kept_engine_that_is_unresponsive_is_no_problem() -> None:
    body = _body(_reply(unresponsive_engines=[["yahoo", "timeout"]]))

    assert reply_problems(200, body) == []


def test_an_engine_that_the_caller_names_is_a_problem_in_the_hits() -> None:
    body = _body(_reply(results=[{**_HIT, "engine": "pypi"}]))

    assert (
        reply_problems(200, body),
        [("pypi" in problem) for problem in reply_problems(200, body, also_off=("pypi",))],
    ) == ([], [True])


_ARTICLE = {**_HIT, "url": "https://en.wikipedia.org/wiki/Python", "engine": "wikipedia"}
_NO_WEB_HIT = (
    "the reply holds no hit of a web engine, only articles of wikipedia or wikidata: "
    "the settings keep no general web engine that the pod loads and that answers"
)


@pytest.mark.parametrize("engine", ["wikipedia", "wikidata"])
def test_a_reply_whose_hits_are_all_articles_needs_a_web_engine_hit(engine: str) -> None:
    # On 2026-12-13 the live pod loaded no general web engine (startpage was inactive), and the
    # query `python` still got one hit: the article of `wikipedia` (dan-petty/homelab#1414).
    body = _body(_reply(results=[{**_ARTICLE, "engine": engine}]))

    assert (reply_problems(200, body, need_web_hit=True), reply_problems(200, body)) == (
        [_NO_WEB_HIT],
        [],
    )


def test_a_reply_with_a_hit_of_a_web_engine_and_an_article_passes_the_web_rule() -> None:
    body = _body(_reply(results=[_ARTICLE, _HIT]))

    assert reply_problems(200, body, need_web_hit=True) == []


@pytest.mark.parametrize(
    "hit",
    [{"url": "https://example.com/a"}, {**_HIT, "engine": None}, "https://example.com/a"],
)
def test_a_hit_with_no_engine_name_is_no_web_hit(hit: object) -> None:
    body = _body(_reply(results=[hit]))

    assert reply_problems(200, body, need_web_hit=True) == [_NO_WEB_HIT]


def test_a_reply_with_no_hit_that_needs_none_has_no_web_problem() -> None:
    body = _body(_reply(results=[]))

    assert reply_problems(200, body, expect_hits=False, need_web_hit=True) == []


def test_the_general_row_fails_on_an_article_alone_and_the_it_row_does_not() -> None:
    specs = {spec.name: spec for spec in search_specs()}
    body = _body(_reply(results=[_ARTICLE]))

    assert (
        judge_search(specs["json-general"], 200, body).problems,
        judge_search(specs["json-it"], 200, body).problems,
    ) == ((_NO_WEB_HIT,), ())
