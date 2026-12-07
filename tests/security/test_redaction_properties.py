"""Properties of secret redaction (`security/sanitizer.py`, #2545).

The line-by-line property of keyword masking stays in `tests/security/test_secret_redaction.py`,
beside the examples it generalizes.
"""

from __future__ import annotations

import json

from hypothesis import given
from hypothesis import strategies as st

from devops_cli.security.sanitizer import (
    find_secret,
    mask_secrets,
    mask_uri_credentials,
    redact_text,
)

_ALPHANUMERIC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

syntaxes = st.sampled_from(["data", "code"])
github_tokens = st.text(alphabet=_ALPHANUMERIC, min_size=36, max_size=36).map("ghp_{}".format)
prose = st.text(alphabet="abcdefghijklmnopqrstuvwxyz ,.:=/-_\n'\"", max_size=60)


@given(text=st.text(max_size=120), syntax=syntaxes)
def test_masking_masked_text_changes_nothing(text: str, syntax: str) -> None:
    """A second pass finds no secret in text that the first pass masked."""
    once = mask_secrets(text, syntax=syntax)

    assert mask_secrets(once, syntax=syntax) == once


@given(before=prose, token=github_tokens, after=prose, syntax=syntaxes)
def test_a_github_token_in_any_text_leaves_no_part_of_its_body(
    before: str, token: str, after: str, syntax: str
) -> None:
    """Neither the token nor its body without the prefix survives, whatever text surrounds it."""
    masked = mask_secrets(f"{before} {token} {after}", syntax=syntax)

    assert (token in masked, token.removeprefix("ghp_") in masked) == (False, False)


@given(
    scheme=st.sampled_from(["https", "http", "postgresql", "redis"]),
    user=st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=12),
    password=st.text(alphabet=_ALPHANUMERIC + "-._~", min_size=1, max_size=24),
    host=st.sampled_from(["example.com", "db.example.com:5432", "192.0.2.10"]),
    rest=st.sampled_from(["", "/", "/x", "/db?sslmode=require"]),
)
def test_a_uri_keeps_everything_but_its_password(
    scheme: str, user: str, password: str, host: str, rest: str
) -> None:
    """Only the password of the userinfo becomes `***`; the scheme, user, host and path stay."""
    assert mask_uri_credentials(f"{scheme}://{user}:{password}@{host}{rest}") == (
        f"{scheme}://{user}:***@{host}{rest}"
    )


@given(
    scheme=st.sampled_from(["https", "http", "postgresql", "redis", "ssh"]),
    user=st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=12),
    host=st.sampled_from(
        ["example.com", "db.example.com:5432", "192.0.2.10", "[2001:db8::1]:8080"]
    ),
    rest=st.sampled_from(["", "/", "/x", "/db?sslmode=require", "/x#top"]),
    syntax=syntaxes,
)
def test_a_url_user_with_no_password_is_masked_and_the_rest_stays(
    scheme: str, user: str, host: str, rest: str, syntax: str
) -> None:
    """The user name never survives, as it can be a token. The scheme, host, path, query and
    fragment stay."""
    url = f"{scheme}://{user}@{host}{rest}"

    masked_text = mask_secrets(f"see {url} now", syntax=syntax)

    assert masked_text == f"see {scheme}://<masked-user>@{host}{rest} now"
    assert mask_uri_credentials(url) == f"{scheme}://***@{host}{rest}"


@given(
    keyword=st.sampled_from(
        [
            "token",
            "auth_token",
            "password",
            "passwd",
            "pwd",
            "client_secret",
            "aws_secret_access_key",
            "api_key",
            "access_token",
        ]
    ),
    secret=st.text(alphabet=_ALPHANUMERIC, min_size=8, max_size=48),
    after=st.sampled_from(["", "&page=2", "#top", '"', "\\", '\\"']),
    syntax=syntaxes,
)
def test_masking_a_secret_in_a_json_string_keeps_the_text_valid_json(
    keyword: str, secret: str, after: str, syntax: str
) -> None:
    """The mask replaces the secret and never a quote of the JSON text around it (#2569)."""
    reply = json.dumps({"url": f"https://example.com/f?{keyword}={secret}{after}", "type": "file"})

    masked_reply = json.loads(mask_secrets(reply, syntax=syntax))

    assert masked_reply["type"] == "file"


@given(
    text=st.one_of(
        st.text(max_size=120),
        st.builds(
            lambda a, secret, b: f"{a} {secret} {b}",
            prose,
            st.one_of(
                github_tokens,
                st.just("password=examplepass123"),
                st.just("https://user:pass@example.com/path"),
            ),
            prose,
        ),
    ),
    syntax=syntaxes,
)
def test_find_secret_returns_none_iff_redact_text_leaves_text_unchanged(
    text: str, syntax: str
) -> None:
    """`find_secret` reports a finding iff `redact_text` changes the text (#8947)."""
    finding = find_secret(text, syntax=syntax)
    assert (finding is None) is (redact_text(text, syntax=syntax) == text)
    if finding is not None:
        assert finding.line >= 1
        assert finding.label.startswith("<masked-")
