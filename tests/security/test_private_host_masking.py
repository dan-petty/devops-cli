"""`mask_private_hosts` hides private host names and addresses, and nothing else (#3032)."""

from __future__ import annotations

import pytest

from devops_cli.security.sanitizer import mask_private_hosts


def test_a_host_name_an_address_and_localhost_are_masked() -> None:
    text = "curl https://db.corp.internal/x 127.0.0.1 and localhost done"
    assert mask_private_hosts(text) == (
        "curl https://<masked-host>/x <masked-host> and <masked-host> done"
    )


def test_a_private_address_built_at_run_time_is_masked() -> None:
    address = ".".join(("10", "1", "2", "3"))
    assert mask_private_hosts(f"to {address}") == "to <masked-host>"


def test_a_public_host_and_a_code_name_are_left_alone() -> None:
    text = "example.com 198.51.100.7 config.local_value"
    assert mask_private_hosts(text) == text


@pytest.mark.parametrize("before", ["-", "--", ".", "_", "é", "a.b-"])
def test_a_host_name_after_a_character_of_a_name_is_masked(before: str) -> None:
    """The mask starts at the first character of the word, so no part of the name stays."""
    masked = mask_private_hosts(f"to {before}db.example.internal, done")

    assert masked in {"to <masked-host>, done", "to é<masked-host>, done"}


@pytest.mark.parametrize("text", ["from ..local import x", "...internal", "ls -.local/bin"])
def test_a_text_that_names_no_host_stays(text: str) -> None:
    """Only dots and hyphens stand before the last part, as in a relative import."""
    assert mask_private_hosts(text) == text


@pytest.mark.parametrize("part", ["a.", "a-", "00-", "_", ".", "-."])
def test_a_long_word_is_read_one_time(part: str) -> None:
    """A word of 400 KB with no private host stays as it is. The test reads no clock: an expression
    that starts again at each part of the word needs more than an hour, and the test then ends at
    the limit of pytest-timeout."""
    word = part * (400_000 // len(part))

    assert mask_private_hosts(word) == word
