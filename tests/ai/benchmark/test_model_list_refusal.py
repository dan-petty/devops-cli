"""Tests that `--models` refuses an entry that can leak a URL password (#12161)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.benchmark.labels import model_label
from devops_cli.ai.benchmark.model_spec import parse_model_list

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake

_SCHEME = "https://"
_HOST = "example.com"
_PORT = 11434
# Unique text per test, so that an assertion on it proves that the message holds no entry text.
_WORD = "SYNTHETIC12161WORD"


def _http_url(userinfo: str = "", path: str = "") -> str:
    """An HTTP URL from parts, so that no source line holds a full URL with a password."""
    authority = f"{userinfo}@{_HOST}:{_PORT}" if userinfo else f"{_HOST}:{_PORT}"
    return f"{_SCHEME}{authority}{path}"


def _refused_message(value: str) -> str:
    """The message of the ValueError that `parse_model_list` raises for `value`."""
    with pytest.raises(ValueError, match="--models entry") as exc_info:
        parse_model_list(value)
    return str(exc_info.value)


def _refused_default_message(value: str) -> str:
    """The message of the ValueError that `parse_model_list` raises for a default model."""
    with pytest.raises(ValueError, match=r"ai\.model") as exc_info:
        parse_model_list(None, value)
    return str(exc_info.value)


def test_a_model_endpoint_with_no_scheme_is_refused() -> None:
    """An entry whose endpoint has a host and a port but no scheme is refused."""
    message = _refused_message(f"m1, m2@{_WORD}.example.com:{_PORT}")
    assert ("entry 2" in message, _WORD in message) == (True, False)


def test_a_model_endpoint_with_an_ftp_scheme_is_refused() -> None:
    """An entry whose endpoint is not an HTTP or HTTPS URL is refused."""
    message = _refused_message(f"m@ftp://{_WORD}.example.com:2121")
    assert ("entry 1" in message, _WORD in message) == (True, False)


def test_a_model_endpoint_with_no_host_is_refused() -> None:
    """An entry whose endpoint has a scheme and a user part but no host is refused."""
    message = _refused_message(f"m@{_SCHEME}bob:{_WORD}@")
    assert ("entry 1" in message, _WORD in message) == (True, False)


def test_a_model_endpoint_with_a_query_is_refused() -> None:
    """An entry whose endpoint holds a query string is refused."""
    message = _refused_message(f"m@{_http_url(path=f'?q={_WORD}')}")
    assert ("entry 1" in message, _WORD in message, "query" in message) == (True, False, True)


def test_a_model_endpoint_with_a_fragment_is_refused() -> None:
    """An entry whose endpoint holds a fragment is refused."""
    message = _refused_message(f"m@{_http_url(path=f'/p#{_WORD}')}")
    assert ("entry 1" in message, _WORD in message, "fragment" in message) == (True, False, True)


def test_a_model_entry_that_is_a_plain_url_is_refused() -> None:
    """An entry that is a URL with no `model@` prefix is refused and names no user name."""
    message = _refused_message(_http_url(userinfo=f"bob:{_WORD}"))
    assert ("entry 1" in message, "bob" in message, _WORD in message) == (True, False, False)


def test_a_model_endpoint_whose_password_holds_commas_is_refused() -> None:
    """A comma inside a URL password makes extra entries, and the refusal names no entry text."""
    value = f"m1, m@{_http_url(userinfo='bob:AAA,BBB')},{_WORD}@{_HOST}:1"
    message = _refused_message(value)
    assert ("entry 2" in message, "m1" in message, _HOST in message, "bob" in message) == (
        True,
        False,
        False,
        False,
    )


def test_a_model_endpoint_password_with_digits_only_before_a_comma_refuses_only_the_last_part() -> (
    None
):
    """The first part of a comma-split password is a valid URL, so only the last entry is refused."""
    first = f"m@{_http_url(userinfo='bob:123')}"
    value = f"m1, {first},{_WORD}@{_HOST}:{_PORT}"
    message = _refused_message(value)
    assert (
        parse_model_list(first),
        "entry 3" in message,
        _WORD in message,
        _HOST in message,
    ) == ([first], True, False, False)


@pytest.mark.parametrize("special", ["\uff1a", "\uff0f", "\uff1f", "\uff03", "\uff20", "\u2100"])
def test_a_model_endpoint_password_with_a_delimiter_lookalike_leaks_nothing(special: str) -> None:
    """A delimiter lookalike in a URL password is accepted or refused with no password text."""
    password = f"S3{special}CRET"
    entry = f"m@{_http_url(userinfo=f'bob:{password}')}"
    try:
        result = parse_model_list(entry)
    except ValueError as exc:
        message = str(exc)
        assert (password in message, "bob" in message, _HOST in message) == (False, False, False)
    else:
        assert (result, model_label(entry)) == ([entry], f"m@{_HOST}:{_PORT}")


def test_plain_model_names_are_accepted_in_their_order() -> None:
    """`parse_model_list` keeps plain model names in the order of the list."""
    assert parse_model_list("m1, m2, m3") == ["m1", "m2", "m3"]


def test_a_model_entry_with_an_http_endpoint_is_accepted() -> None:
    """`parse_model_list` accepts `model@http://host:port` and labels it by host and port."""
    entry = f"m@{_http_url()}"
    assert (parse_model_list(entry), model_label(entry)) == ([entry], f"m@{_HOST}:{_PORT}")


def test_a_model_endpoint_password_with_an_encoded_comma_is_accepted() -> None:
    """A `%2C` in the userinfo password keeps the entry and its label (*not* a leaked password)."""
    entry = f"m@{_http_url(userinfo='bob:S3%2CR')}"
    assert (parse_model_list(entry), model_label(entry)) == ([entry], f"m@{_HOST}:{_PORT}")


def test_a_model_name_that_ends_in_at_is_accepted() -> None:
    """A model name with no endpoint text keeps its name only."""
    assert (parse_model_list("m@"), model_label("m@")) == (["m@"], "m")


def test_a_default_model_that_holds_a_url_scheme_is_refused() -> None:
    """A default model that is a URL with userinfo is refused and names no part of its value."""
    message = _refused_default_message(_http_url(userinfo=f"bob:{_WORD}"))
    assert ("ai.model" in message, "bob" in message, _WORD in message, _HOST in message) == (
        True,
        False,
        False,
        False,
    )


def test_a_default_model_endpoint_with_no_scheme_is_refused() -> None:
    """A default model whose endpoint has no scheme is refused and names no part of its value."""
    message = _refused_default_message(f"m@{_WORD}.example.com:{_PORT}")
    assert ("ai.model" in message, _WORD in message, _HOST in message) == (True, False, False)


def test_a_default_model_endpoint_with_a_query_is_refused() -> None:
    """A default model whose endpoint holds a query is refused and names no part of its value."""
    message = _refused_default_message(f"m@{_http_url(path=f'?q={_WORD}')}")
    assert ("ai.model" in message, _WORD in message, "query" in message) == (True, False, True)


def test_a_plain_tagged_default_model_is_accepted() -> None:
    """A default model that is a plain name with a tag is returned as a one-entry list."""
    assert parse_model_list(None, "qwen3:8b") == ["qwen3:8b"]


@pytest.mark.parametrize("models", [" ", ","])
def test_a_blank_model_list_checks_the_default_model(models: str) -> None:
    """A blank `--models` value still refuses an unsafe default model."""
    value = _http_url(userinfo=f"bob:{_WORD}")
    with pytest.raises(ValueError, match=r"ai\.model") as exc_info:
        parse_model_list(models, value)
    message = str(exc_info.value)
    assert ("ai.model" in message, "bob" in message, _WORD in message) == (True, False, False)


def test_a_model_endpoint_with_an_at_sign_after_its_authority_is_refused() -> None:
    """An at-sign in the text after the authority is refused for both input paths."""
    entry = f"m@{_http_url(path=f'/x@{_WORD}')}"
    entry_message = _refused_message(entry)
    default_message = _refused_default_message(entry)
    assert (
        "entry 1" in entry_message,
        "ai.model" in default_message,
        _WORD in entry_message + default_message,
        _HOST in entry_message + default_message,
    ) == (True, True, False, False)


def test_the_benchmark_command_refuses_an_unsafe_default_model_before_a_request(
    cli: Any, config: Callable[..., Any], web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """An unsafe default model stops the command with exit code 1 and sends no request."""
    config(ai={"provider": "openai", "model": _http_url(userinfo=f"bob:{_WORD}")})
    with caplog.at_level("DEBUG"):
        result = cli("ai", "benchmark", "--type", "chat", "--tasks", "ci-concurrency-triage")

    assert (
        result.exit_code,
        "ai.model" in result.output,
        web.sent,
        _WORD in result.output + caplog.text,
        "bob" in result.output + caplog.text,
    ) == (1, True, [], False, False)


def test_the_benchmark_command_refuses_a_model_entry_before_a_request(
    cli: Any, web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """One refused model entry stops the command with exit code 1 and sends no request."""
    models = f"m1@, m2@{_WORD}.example.com:{_PORT}"
    with caplog.at_level("DEBUG"):
        result = cli("ai", "benchmark", "--models", models)

    assert (
        result.exit_code,
        "models" in result.output,
        "entry 2" in result.output,
        web.sent,
        _WORD in result.output + caplog.text,
    ) == (1, True, True, [], False)


def test_the_benchmark_command_refuses_a_blank_model_list_with_an_unsafe_default(
    cli: Any, config: Callable[..., Any], web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A blank `--models` value with an unsafe `ai.model` exits 1 and sends no request."""
    config(ai={"provider": "openai", "model": _http_url(userinfo=f"bob:{_WORD}")})
    with caplog.at_level("DEBUG"):
        result = cli(
            "ai", "benchmark", "--models", " ", "--type", "chat", "--tasks", "ci-concurrency-triage"
        )

    assert (
        result.exit_code,
        "ai.model" in result.output,
        web.sent,
        _WORD in result.output + caplog.text,
        "bob" in result.output + caplog.text,
    ) == (1, True, [], False, False)


def test_one_url_helper_checks_a_model_endpoint_and_a_server_url(
    monkeypatch: pytest.MonkeyPatch, cli: Any
) -> None:
    """`--servers` and `--models` call the same URL helper, once for each URL."""
    from devops_cli.http import urls

    calls: list[str] = []
    real = urls.validate_http_url

    def counting(value: str) -> str | None:
        calls.append(value)
        return real(value)

    monkeypatch.setattr(urls, "validate_http_url", counting)
    server = _http_url()
    assert parse_model_list(f"m@{server}") == [f"m@{server}"]
    cli("ai", "benchmark", "--servers", server, "--models", "m", "--dry-run")

    assert calls == [server, server]
