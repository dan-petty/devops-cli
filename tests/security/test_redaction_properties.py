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
    mark=st.sampled_from(["", "'"]),
    after=st.sampled_from(["", "&page=2", "#top", '"', "\\", '\\"']),
    syntax=syntaxes,
)
def test_masking_a_secret_in_a_json_string_keeps_the_text_valid_json(
    keyword: str, secret: str, mark: str, after: str, syntax: str
) -> None:
    """The mask replaces the secret and never a quote of the JSON text around it (#2569)."""
    url = f"https://example.com/f?{keyword}={mark}{secret}{after}"
    reply = json.dumps({"url": url, "type": "file"})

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


@given(
    prefix=st.sampled_from(["", "db_", "X-", "app", "a.b."]),
    word=st.sampled_from(
        ["password", "PASSWORD", "Token", "secret", "api_key", "passphrase", "passwords", "pw"]
    ),
    value=st.text(max_size=40),
    number=st.integers(),
    cut=st.integers(min_value=0, max_value=30),
    syntax=syntaxes,
)
def test_json_with_a_credential_name_stays_json_and_masking_it_twice_changes_nothing(
    prefix: str, word: str, value: str, number: int, cut: int, syntax: str
) -> None:
    """This holds for a value of any text, for a number, and for a document inside a string, also
    when a log cut the inner document at any place."""
    name = prefix + word
    document = json.dumps({name: value, f"other_{word}": number, "n": 1})
    nested = json.dumps({"log": document[:-cut] if cut else document, "n": 1})

    once = mask_secrets(document, syntax=syntax)
    once_nested = mask_secrets(nested, syntax=syntax)

    assert json.loads(once)["n"] == 1
    assert json.loads(once_nested)["n"] == 1
    assert cut or json.loads(json.loads(once_nested)["log"])["n"] == 1
    assert mask_secrets(once, syntax=syntax) == once
    assert mask_secrets(once_nested, syntax=syntax) == once_nested


@given(
    name=st.sampled_from(["passwords", "DB_PW", "adminPassword"]),
    items=st.lists(st.one_of(st.text(max_size=20), st.integers(), st.none(), st.booleans())),
    indent=st.sampled_from([None, 2]),
    cut=st.integers(min_value=0, max_value=30),
    syntax=syntaxes,
)
def test_an_item_of_a_password_list_is_masked_as_one_value_is(
    name: str,
    items: list[str | int | bool | None],
    indent: int | None,
    cut: int,
    syntax: str,
) -> None:
    """The list stays a JSON list, also in a document inside a string that a log cut (#11540)."""
    document = json.dumps({name: items, "n": 1}, indent=indent)
    nested = json.dumps({"log": document[:-cut] if cut else document, "n": 1})

    once = mask_secrets(document, syntax=syntax)
    once_nested = mask_secrets(nested, syntax=syntax)

    assert json.loads(once) == {
        name: [
            json.loads(mask_secrets(json.dumps({name: item}), syntax=syntax))[name]
            for item in items
        ],
        "n": 1,
    }
    assert json.loads(once_nested)["n"] == 1
    if not cut:
        # An escape is longer in a string, so a short item can reach the length of a password there.
        inner = json.loads(json.loads(once_nested)["log"])
        pairs = zip(json.loads(once)[name], inner[name], strict=True)
        assert all(shown in (item, "<masked-password>") for item, shown in pairs)
    assert mask_secrets(once, syntax=syntax) == once
    assert mask_secrets(once_nested, syntax=syntax) == once_nested


@given(
    name=st.sampled_from(["DB_PASSWORD", "vault_token", "clientSecret", "OPENAI_API_KEY"]),
    secret=st.text(alphabet=_ALPHANUMERIC, min_size=24, max_size=48).filter(
        lambda text: any(char.isdigit() for char in text) and not text.isdigit()
    ),
    form=st.sampled_from(
        [
            "{}={}",
            "{}:={}",
            "{}: {}",
            "export {}={} next",
            '{}="{}"',
            "{{'{}': '{}'}}",
            '{{"{}": "{}"}}',
        ]
    ),
    syntax=syntaxes,
)
def test_no_part_of_a_named_secret_survives(name: str, secret: str, form: str, syntax: str) -> None:
    """Each form of an assignment masks the whole value and keeps the name."""
    masked = mask_secrets(form.format(name, secret), syntax=syntax)

    assert (secret[:6] in masked, secret[-6:] in masked, name in masked) == (False, False, True)
    assert mask_secrets(masked, syntax=syntax) == masked
