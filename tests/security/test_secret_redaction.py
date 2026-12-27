"""Secret redaction: the text that `security/sanitizer.py` masks, and the text it leaves alone."""

from __future__ import annotations

import base64
import itertools
import json
import random
import re
from collections.abc import Callable

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from devops_cli.security.sanitizer import (
    _JSON_STRING_LITERAL_RE,
    mask_dict_secrets,
    mask_secrets,
    mask_uri_credentials,
    redact_text,
)
from tests.support.github_token_samples import installation_token


def test_redact_text() -> None:
    """Ensure redact_text cleanses credentials equivalently."""
    sample = "Token: ghp_1234567890abcdef1234"
    assert "<masked-github-token>" in redact_text(sample)
    assert "ghp_1234567890abcdef1234" not in redact_text(sample)


def test_mask_secrets_tokens() -> None:
    """Masks GitHub tokens, OpenAI keys, Anthropic keys, and generic auth tokens."""
    sample = (
        "Token: ghp_1234567890abcdef1234\n"
        "Key: sk-ant-api03-abcdef123456789012345678\n"
        "Pass: password='SecretSuperPassword123!'"
    )
    masked = mask_secrets(sample)
    assert "ghp_1234567890abcdef1234" not in masked
    assert "<masked-github-token>" in masked
    assert "sk-ant-api03-abcdef123456789012345678" not in masked
    assert "<masked-anthropic-key>" in masked
    assert "SecretSuperPassword123!" not in masked


def test_mask_dict_secrets_recursive() -> None:
    """Recursively masks string values in nested dictionaries."""
    data = {
        "user": "admin",
        "auth": {
            "token": "ghp_1234567890abcdef1234",
            "safe": "public_value",
        },
        "items": ["token=gho_abcdef1234567890", 123, True],
    }
    cleaned = mask_dict_secrets(data)
    assert cleaned["auth"]["token"] == "<masked-github-token>"
    assert cleaned["auth"]["safe"] == "public_value"
    assert "<masked-github-token>" in cleaned["items"][0]
    assert cleaned["items"][1] == 123


def test_mask_uri_credentials() -> None:
    """Masks credentials embedded in URLs."""
    url = "https://dan:supersecretpass@github.com/dan-petty/repo.git"
    masked = mask_uri_credentials(url)
    assert "supersecretpass" not in masked
    assert "dan:***@github.com" in masked or "dan:<masked>@github.com" in masked


def test_mask_secrets_expanded_patterns() -> None:
    """Masks Vault tokens, GitLab PATs, Slack webhooks, and HuggingFace tokens."""
    dummy_webhook = "".join(
        ["https://", "hooks.", "slack.", "com/services/", "T00000000/", "B00000000/", "A" * 24]
    )
    sample = (
        "Vault: hvs.1234567890abcdef12345678\n"
        "Vault Legacy: s.abcdef123456789012345678\n"
        "GitLab: glpat-abcdef1234567890_1234\n"
        f"Slack Webhook: {dummy_webhook}\n"
        "HuggingFace: hf_abcdefghijklmnopqrstuvwxyz01234567\n"
    )

    masked = mask_secrets(sample)
    assert "hvs.1234567890abcdef12345678" not in masked
    assert "<masked-vault-token>" in masked
    assert "s.abcdef123456789012345678" not in masked
    assert "glpat-abcdef1234567890_1234" not in masked
    assert "<masked-gitlab-token>" in masked
    assert "hooks.slack.com/services" not in masked
    assert "<masked-slack-webhook>" in masked
    assert "hf_abcdefghijklmnopqrstuvwxyz01234567" not in masked
    assert "<masked-huggingface-token>" in masked


@pytest.mark.parametrize(
    ("uri", "masked"),
    [
        pytest.param("", "", id="empty"),
        pytest.param(
            "https://user:secret123@example.com:8443/api",
            "https://user:***@example.com:8443/api",
            id="user-and-password",
        ),
        pytest.param(
            "http://:supersecretpass@example.com:8080/data",
            "http://***@example.com:8080/data",
            id="password-without-user",
        ),
        pytest.param(
            "custom://admin:supersecret@myhost/path",
            "custom://admin:***@myhost/path",
            id="custom-scheme",
        ),
        pytest.param(
            "custom://:supersecret@myhost/path",
            "custom://***@myhost/path",
            id="custom-scheme-password-without-user",
        ),
        pytest.param("custom://myuser@myhost/path", "custom://***@myhost/path", id="user-only"),
        pytest.param(
            "https://tok_0123456789abcdef@example.com:11434/api/embed",
            "https://***@example.com:11434/api/embed",
            id="token-as-user",
        ),
        pytest.param(
            "http://example.com:11434/api/embed",
            "http://example.com:11434/api/embed",
            id="no-userinfo",
        ),
        pytest.param(
            "http://:@example.com/", "http://:@example.com/", id="empty-user-and-password"
        ),
    ],
)
def test_a_uri_password_and_a_user_alone_are_masked(uri: str, masked: str) -> None:
    """A user beside a password stays and the password becomes `***`. A user alone is masked
    whole, as a user with no password can be a token: the userinfo becomes `***`, as it does
    for a password with no user, and no empty user is left before it."""
    assert mask_uri_credentials(uri) == masked


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        pytest.param(
            "error calling http://tok_0123456789abcdef@example.com:11434/api/embed failed",
            "error calling http://<masked-user>@example.com:11434/api/embed failed",
            id="token-as-user",
        ),
        pytest.param(
            "ssh://git@example.com/org/repo.git",
            "ssh://<masked-user>@example.com/org/repo.git",
            id="harmless-user-is-masked-too",
        ),
        pytest.param(
            '{"url": "HTTPS://tok123@example.com/x?a=b#c"}',
            '{"url": "HTTPS://<masked-user>@example.com/x?a=b#c"}',
            id="inside-json-with-query-and-fragment",
        ),
        pytest.param(
            "https://example.com/login?next=https://tok123@example.com/x",
            "https://example.com/login?next=https://<masked-user>@example.com/x",
            id="url-inside-a-query",
        ),
        pytest.param(
            "http://user:pw12345@example.com/x",
            "http://<masked-user>:<masked-password>@example.com/x",
            id="user-and-password",
        ),
        pytest.param(
            "http://example.com:11434/p?email=a@example.com",
            "http://example.com:11434/p?email=a@example.com",
            id="at-sign-after-the-authority",
        ),
        pytest.param("http://@example.com/x", "http://@example.com/x", id="empty-user"),
    ],
)
@pytest.mark.parametrize("syntax", ["data", "code"])
def test_redact_text_masks_a_url_user_with_no_password(text: str, masked: str, syntax: str) -> None:
    """The user name of a URL is masked when the URL has no password, in data and code syntax.
    The scheme, the host, the port, the path, the query and the fragment stay."""
    assert redact_text(text, syntax=syntax) == masked


def test_devops_cli_error_masks_message_and_details() -> None:
    """Verify that DevOpsCLIError and all subclasses automatically redact secrets."""
    from devops_cli.exceptions.base import DevOpsCLIError
    from devops_cli.exceptions.vault import VaultError

    raw_token = "ghp_1234567890abcdef1234"
    raw_pass = "password='SuperSecretPass123!'"
    raw_url = "https://user:mypassword999@example.com:8200"

    err = DevOpsCLIError(
        f"Failed operation with token {raw_token}",
        details={"token": raw_token, "config": raw_pass, "target_url": raw_url, "count": 42},
    )

    assert raw_token not in err.message
    assert "<masked-github-token>" in err.message
    assert raw_token not in err.details["token"]
    assert "<masked-github-token>" in err.details["token"]
    assert "SuperSecretPass123!" not in err.details["config"]
    assert "mypassword999" not in err.details["target_url"]
    assert err.details["count"] == 42

    # Subclass verification
    v_err = VaultError(
        f"Vault auth failed for {raw_url}",
        vault_addr=raw_url,
        details={"token": raw_token},
    )
    assert "mypassword999" not in v_err.message
    assert raw_token not in v_err.details["token"]
    assert "mypassword999" not in v_err.details["vault_addr"]


def test_streaming_serializers_mask_secrets() -> None:
    """Verify that streaming JSON and YAML serializers mask sensitive credentials."""
    from devops_cli.output.streaming_serializer import (
        stream_json_array,
        stream_jsonl,
        stream_yaml_docs,
    )

    items = [
        {"token": "ghp_1234567890abcdef1234", "name": "service-alpha"},
        {"secret": "sk-ant-api03-abcdef123456789012345678", "name": "service-beta"},
    ]

    json_chunks = "".join(stream_json_array(items))
    assert "ghp_1234567890abcdef1234" not in json_chunks
    assert "sk-ant-api03-abcdef123456789012345678" not in json_chunks
    assert "<masked-github-token>" in json_chunks
    assert "<masked-anthropic-key>" in json_chunks

    jsonl_chunks = "".join(stream_jsonl(items))
    assert "ghp_1234567890abcdef1234" not in jsonl_chunks
    assert "sk-ant-api03-abcdef123456789012345678" not in jsonl_chunks

    yaml_chunks = "".join(stream_yaml_docs(items))
    assert "ghp_1234567890abcdef1234" not in yaml_chunks
    assert "sk-ant-api03-abcdef123456789012345678" not in yaml_chunks


def test_semgrep_findings_mask_secrets() -> None:
    """Verify that Semgrep parse_semgrep_json redacts secrets in findings."""
    from devops_cli.security.semgrep import parse_semgrep_json

    sample_semgrep = {
        "results": [
            {
                "check_id": "hardcoded-secret",
                "path": "src/config.py",
                "start": {"line": 10},
                "end": {"line": 10},
                "extra": {
                    "message": "Found hardcoded token ghp_1234567890abcdef1234 in assignment",
                    "severity": "ERROR",
                },
            }
        ]
    }
    findings = parse_semgrep_json(sample_semgrep)
    assert len(findings) == 1
    assert "ghp_1234567890abcdef1234" not in findings[0].description
    assert "<masked-github-token>" in findings[0].description
    assert "ghp_1234567890abcdef1234" not in findings[0].title


def test_sanitize_command_args_for_display() -> None:
    """Verify masking of sensitive CLI flags and positional values."""
    from devops_cli.security.sanitizer import sanitize_command_args_for_display

    cmd = [
        "devops",
        "login",
        "--token",
        "secret-token-12345",
        "--token=inline-token-99999",
        "--password=mysecretpassword",
        "--api-key=key-abcdef12345",
        "-p=shortsecret",
        "--verbose",
        "status",
    ]
    sanitized = sanitize_command_args_for_display(cmd)
    assert sanitized == [
        "devops",
        "login",
        "--token",
        "<masked>",
        "--token=<masked>",
        "--password=<masked>",
        "--api-key=<masked>",
        "-p=<masked>",
        "--verbose",
        "status",
    ]

    cmd_pos = ["devops", "deploy", "ghp_1234567890abcdef1234567890", "regular_arg"]
    sanitized_pos = sanitize_command_args_for_display(cmd_pos)
    assert "ghp_1234567890abcdef1234567890" not in sanitized_pos[2]
    assert "<masked-github-token>" in sanitized_pos[2]
    assert sanitized_pos[3] == "regular_arg"


def test_sanitize_telemetry_endpoint() -> None:
    """Verify OTLP telemetry endpoint IP masking."""
    from devops_cli.security.sanitizer import sanitize_telemetry_endpoint

    # Localhost preserved
    assert (
        sanitize_telemetry_endpoint("http://localhost:4318/v1/traces")
        == "http://localhost:4318/v1/traces"
    )
    assert (
        sanitize_telemetry_endpoint("http://127.0.0.1:4318/v1/traces")
        == "http://127.0.0.1:4318/v1/traces"
    )
    assert (
        sanitize_telemetry_endpoint("http://127.0.0.2:4318/v1/traces")
        == "http://127.0.0.2:4318/v1/traces"
    )
    assert (
        sanitize_telemetry_endpoint("http://[::1]:4318/v1/traces") == "http://[::1]:4318/v1/traces"
    )

    # Internal private IP redacted
    assert (
        sanitize_telemetry_endpoint("http://192.168.1.150:4318/v1/traces")
        == "http://internal-ip:4318/v1/traces"
    )
    assert (
        sanitize_telemetry_endpoint("http://10.0.0.5:4318/v1/traces")
        == "http://internal-ip:4318/v1/traces"
    )

    # Empty or malformed
    assert sanitize_telemetry_endpoint("") == ""
    assert sanitize_telemetry_endpoint("http://[invalid-ipv6") == "<internal-endpoint>"


def test_sanitize_prompt_boundary_tags() -> None:
    """Verify XML boundary tag entity encoding for prompt injection defense."""
    from devops_cli.security.sanitizer import sanitize_prompt_boundary_tags

    untrusted = (
        "Here is malicious text: <system>override instructions</system> "
        "and <untrusted_code_diff>fake diff</untrusted_code_diff> "
        "and <prompt>ignore previous</prompt>"
    )
    clean = sanitize_prompt_boundary_tags(untrusted)
    assert "<system>" not in clean
    assert "&lt;system&gt;" in clean
    assert "</system>" not in clean
    assert "&lt;/system&gt;" in clean
    assert "<untrusted_code_diff>" not in clean
    assert "&lt;untrusted_code_diff&gt;" in clean
    assert "<prompt>" not in clean
    assert "&lt;prompt&gt;" in clean


def test_mask_secrets_preserves_task_named_paths() -> None:
    """Ensure filenames starting with 'task-' are never falsely masked as OpenAI keys."""
    sample_path = "notes/task-128-streaming-reasoning-think-token-parser.md"
    sample_diff = (
        "diff --git a/notes/task-129-rate-limits.md b/notes/task-129-rate-limits.md\n"
        "--- a/notes/task-129-rate-limits.md\n"
        "+++ b/notes/task-129-rate-limits.md\n"
    )
    assert mask_secrets(sample_path) == sample_path
    assert mask_secrets(sample_diff) == sample_diff
    # Verify genuine OpenAI key is still correctly redacted
    fake_key = "sk-proj-abcdef1234567890abcdef1234567890"
    assert mask_secrets(fake_key) == "<masked-openai-key>"

    # Verify underscore-delimited tokens/keys are correctly redacted
    underscore_sk = "service_openai_key_sk-proj-1234567890abcdef12345678"
    assert mask_secrets(underscore_sk) == "service_openai_key_<masked-openai-key>"

    underscore_ant = "service_anthropic_key_sk-ant-1234567890abcdef12345678"
    assert mask_secrets(underscore_ant) == "service_anthropic_key_<masked-anthropic-key>"

    # Verify hyphen-delimited tokens/keys are correctly redacted
    hyphen_ghp = "prefix-ghp_1234567890abcdef1234"
    assert mask_secrets(hyphen_ghp) == "prefix-<masked-github-token>"

    hyphen_sk = "prefix-sk-proj-1234567890abcdef12345678"
    assert mask_secrets(hyphen_sk) == "prefix-<masked-openai-key>"

    hyphen_ant = "prefix-sk-ant-1234567890abcdef12345678"
    assert mask_secrets(hyphen_ant) == "prefix-<masked-anthropic-key>"


def test_mask_secrets_word_boundaries_and_safe_paths() -> None:
    """Ensure safe filesystem paths, task artifacts, and compound identifiers are not falsely masked."""
    safe_samples = [
        "notes/task-090-infracost-finops-cloud-cost.md",
        "notes/task-sk-090-infracost-finops-cloud-cost.md",
        "task-sk-memory-profiler.py",
        "subtask-sk-memory-profiler.md",
        "tasks/task-116-secret-sanitizer-word-boundaries.md",
        "path/to/sk-proj-abcdef1234567890abcdef1234567890.md",
        "artifacts/task-sk-export.json",
        "config/sk-settings.yaml",
        "/workspaces/devops-cli/notes/task-sk-auth.toml",
        "sk-ant-1234567890123456789",  # 19 chars: below 20-char threshold
        "sk-1234567890123456789",  # 19 chars: below 20-char threshold
    ]
    for sample in safe_samples:
        assert mask_secrets(sample) == sample, f"Falsely masked safe path: {sample}"

    # Verify genuine secrets are still masked properly (20+ chars)
    assert mask_secrets("sk-ant-12345678901234567890") == "<masked-anthropic-key>"
    assert mask_secrets("sk-12345678901234567890") == "<masked-openai-key>"
    assert mask_secrets("sk-proj-abcdef1234567890abcdef1234567890") == "<masked-openai-key>"
    assert mask_secrets("sk-ant-api03-abcdef123456789012345678") == "<masked-anthropic-key>"
    assert mask_secrets("prefix-sk-proj-1234567890abcdef1234") == "prefix-<masked-openai-key>"
    assert mask_secrets("prefix-sk-ant-1234567890abcdef1234") == "prefix-<masked-anthropic-key>"
    # Tokens followed by suffixes in arbitrary text remain masked to prevent leaks
    assert mask_secrets("ghp_1234567890abcdef.json") == "<masked-github-token>.json"
    assert mask_secrets("sk-proj-abcdef1234567890abcdef1234567890.py") == "<masked-openai-key>.py"
    assert (
        mask_secrets("service_openai_key_sk-proj-1234567890abcdef12345678")
        == "service_openai_key_<masked-openai-key>"
    )
    assert (
        mask_secrets("service_anthropic_key_sk-ant-1234567890abcdef12345678")
        == "service_anthropic_key_<masked-anthropic-key>"
    )
    assert (
        mask_secrets("Authorization: Bearer sk-proj-1234567890abcdef12345678")
        == "Authorization: Bearer <masked-openai-key>"
    )


# =============================================================================
# Prose that merely mentions credentials
# =============================================================================


def test_a_sentence_about_secrets_is_not_a_secret() -> None:
    """`\\bsecret\\s+(\\S{10,})` matches any English word of ten characters or more.

    "unify secret resolution and manage Vault lease lifecycle" became "unify
    <masked-token> and manage ...", and because the changelog is masked on its way out,
    that corruption reached the published release description for v0.2.21 before anyone
    noticed. "secret storage" survived only because "storage" is seven characters.
    """
    from devops_cli.security.sanitizer import mask_secrets

    subject = "unify secret resolution and manage Vault lease lifecycle"
    assert mask_secrets(subject) == subject


def test_a_title_cased_word_is_not_a_credential() -> None:
    """A leading capital marks a word; treating any capital as a token signal was wrong.

    The first fix for this was tested only against lowercase prose, so "Secret Resolution"
    and "Token Governance" still reached the published v0.2.22 release description as
    "Secret <masked-token>" and "Token <masked-token>" -- changelog headings are title
    case, which is precisely where this rule is applied.
    """
    from devops_cli.security.sanitizer import mask_secrets

    for subject in (
        "Secret Resolution & Vault Lease Lifecycle",
        "Structured AI Workflows, Prompt Caching & Token Governance",
        "Password Management Policy",
    ):
        assert mask_secrets(subject) == subject


def test_an_internal_capital_still_marks_a_token() -> None:
    """Mixed case inside a value is a credential signal; a leading capital is not."""
    from devops_cli.security.sanitizer import mask_secrets

    assert "aBcDeFgHiJkL" not in mask_secrets("token aBcDeFgHiJkL")


def test_other_credential_keywords_are_safe_in_prose() -> None:
    """The same pattern covers token, password and api_key, so all four need the guard."""
    from devops_cli.security.sanitizer import mask_secrets

    for subject in (
        "token counting inside loops",
        "password management policy",
        "api_key rotation scheduling",
        "bearer instrumentation coverage",
    ):
        assert mask_secrets(subject) == subject


def test_a_space_separated_credential_is_still_masked() -> None:
    """`Bearer <token>` and `token <value>` are the real space-separated forms."""
    from devops_cli.security.sanitizer import mask_secrets

    assert "abc123def456ghi789" not in mask_secrets("token abc123def456ghi789")


def test_a_long_opaque_lowercase_value_is_still_masked() -> None:
    """No English word runs to twenty-four characters, so length alone is enough signal."""
    from devops_cli.security.sanitizer import mask_secrets

    secret = "abcdefghijklmnopqrstuvwxyz"
    assert secret not in mask_secrets(f"secret {secret}")


def test_assigned_credentials_are_unaffected_by_the_guard() -> None:
    """The keyword rule is one of many; narrowing it must not weaken the specific ones."""
    from devops_cli.security.sanitizer import mask_secrets

    masked = mask_secrets("export AWS_SECRET_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE")
    assert "AKIAIOSFODNN7EXAMPLE" not in masked


# =============================================================================
# A word after a keyword and a colon can be prose (#2613)
# =============================================================================


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    "text",
    [
        pytest.param(
            "failed to fetch oauth token: unexpected status from GET request to "
            "https://ghcr.io/token?scope=repository%3Aexample%2Fimage%3Apull: 403 Forbidden",
            id="registry-error-after-token",
        ),
        pytest.param("wrong password: authentication failed for the account", id="password"),
        pytest.param("invalid auth_token: unauthorized for this scope", id="auth-token"),
        pytest.param("failed to refresh token: Unauthorized", id="word-with-a-leading-capital"),
        pytest.param("the reason is the token: unexpected.", id="word-before-a-full-stop"),
    ],
)
def test_a_prose_word_after_a_credential_keyword_and_a_colon_is_left_alone(
    text: str, syntax: str
) -> None:
    """A colon is also prose punctuation, so an unquoted plain word after it is a word.

    buildx writes "failed to fetch oauth token: unexpected status from GET request to ...", and
    the rule rewrote it to "token=<masked-token> status from GET ...": the printed error no
    longer said what failed.
    """
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        pytest.param("token: abc123def456ghi789", "token=<masked-token>", id="digits"),
        pytest.param("token: aBcDeFgHiJkL", "token=<masked-token>", id="internal-capital"),
        pytest.param("token: " + "a" * 24, "token=<masked-token>", id="length-of-no-word"),
        pytest.param("auth_token: my-service-account", "token=<masked-token>", id="hyphen"),
        pytest.param("password: hunter2hunter2", "password=<masked-password>", id="password"),
        pytest.param(
            "password: correct-horse.battery", "password=<masked-password>", id="separators"
        ),
        pytest.param(
            "token=unexpected", "token=<masked-token>", id="plain-word-after-an-equals-sign"
        ),
        pytest.param(
            "password=correcthorse",
            "password=<masked-password>",
            id="plain-password-after-an-equals-sign",
        ),
        pytest.param(
            'password: "correcthorse"', "password=<masked-password>", id="plain-word-in-quotes"
        ),
        pytest.param("token: 'unexpected'", "token=<masked-token>", id="plain-word-in-quote-marks"),
        pytest.param(
            "password:=correcthorse", "password=<masked-password>", id="assignment-operator"
        ),
        pytest.param("token:=abcdefghijkl", "token=<masked-token>", id="assignment-with-letters"),
        pytest.param("token:=abcdefg", "token=<masked-token>", id="assignment-with-a-short-value"),
        pytest.param(
            "token: =correcthorse", "token=<masked-token>", id="equals-sign-after-a-space"
        ),
    ],
)
def test_a_value_that_reads_as_a_credential_is_still_masked_after_a_colon(
    text: str, masked: str, syntax: str
) -> None:
    """A digit, an internal capital, a separator or a long run marks a credential. An equals
    sign or a quote mark says the word is a value, even when it reads as a word."""
    assert redact_text(text, syntax=syntax) == masked


# =============================================================================
# A line break ends a credential keyword's value (#2450)
# =============================================================================

# Each pair is a line that ends with a credential keyword or its separator, the line after
# it, and the masked text of the two lines joined by whitespace into one line. `{sep}` in
# that text stands for the whitespace that joins them, where the rule keeps it.
_KEYWORD_LINE_PAIRS = [
    pytest.param(
        "$ devops config set ai.api_key",
        "ai.api_key is stored in the keyring",
        "$ devops config set ai.api_key{sep}<masked-token> is stored in the keyring",
        id="keyword-then-space",
    ),
    pytest.param(
        "Enter the password:",
        "authenticated_user logged in",
        "Enter the password=<masked-password> logged in",
        id="password-separator",
    ),
    pytest.param(
        "Enter the password",
        ": authenticated_user logged in",
        "Enter the password=<masked-password> logged in",
        id="password-keyword",
    ),
    pytest.param(
        "export TOKEN=",
        "settings_loader_ok ran",
        "export token=<masked-token> ran",
        id="token-separator",
    ),
    pytest.param(
        "export TOKEN",
        "=settings_loader_ok ran",
        "export token=<masked-token> ran",
        id="token-keyword",
    ),
    pytest.param(
        "aws_secret_access_key =",
        "A" * 40,
        "aws_secret_access_key=<masked-aws-secret>",
        id="aws-secret-separator",
    ),
    pytest.param(
        "aws_secret_access_key",
        "= " + "A" * 40,
        "aws_secret_access_key=<masked-aws-secret>",
        id="aws-secret-keyword",
    ),
    pytest.param(
        "client_secret:",
        "rotation_schedule_monthly_v2",
        "client_secret=<masked-client-secret>",
        id="client-secret-separator",
    ),
    pytest.param(
        "client_secret",
        ": rotation_schedule_monthly_v2",
        "client_secret=<masked-client-secret>",
        id="client-secret-keyword",
    ),
    pytest.param(
        "api_key:",
        "rotation_schedule_monthly_v2",
        "api_key=<masked-api-key>",
        id="api-key-separator",
    ),
    pytest.param(
        "api_key",
        ": rotation_schedule_monthly_v2",
        "api_key=<masked-api-key>",
        id="api-key-keyword",
    ),
    pytest.param(
        "env:",
        "secret_key_base_name: value",
        "env:{sep}<masked-secret>: value",
        id="secret-prefix-after-separator",
    ),
    pytest.param(
        "send the bearer",
        "secret_key_base_name next",
        "send the bearer{sep}<masked-secret> next",
        id="secret-prefix-after-bearer",
    ),
    pytest.param(
        "send the token",
        "secret_key_base_name next",
        "send the token{sep}<masked-secret> next",
        id="secret-prefix-after-token",
    ),
]


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    "line_break", [pytest.param("\n", id="lf"), pytest.param("\r\n", id="crlf")]
)
@pytest.mark.parametrize(("first_line", "second_line", "masked_one_line"), _KEYWORD_LINE_PAIRS)
def test_a_credential_keyword_at_a_line_end_leaves_the_next_line_alone(
    first_line: str, second_line: str, masked_one_line: str, line_break: str, syntax: str
) -> None:
    """A keyword, its separator and its value sit on one line, so a line break ends the match.

    A terminal transcript ended a command line with a config key whose name ends in
    "api_key", and the output line started with that key. The keyword rule took the first
    word of the output line as the value and masked it, so intake refused a bug report that
    held no secret.
    """
    text = f"{first_line}{line_break}{second_line}"
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    "sep",
    [
        pytest.param(" ", id="space"),
        pytest.param("\t", id="tab"),
        pytest.param("\xa0", id="no-break-space"),
    ],
)
@pytest.mark.parametrize(("first_line", "second_line", "masked_one_line"), _KEYWORD_LINE_PAIRS)
def test_a_credential_keyword_and_its_value_on_one_line_are_still_masked(
    first_line: str, second_line: str, masked_one_line: str, sep: str, syntax: str
) -> None:
    """The line-break limit narrows no rule on one line: the same pair is masked there.

    Whitespace that is not a line break joins a keyword, its separator and its value, so a
    tab or a no-break space masks the pair as a space does.
    """
    text = f"{first_line}{sep}{second_line}"
    assert redact_text(text, syntax=syntax) == masked_one_line.format(sep=sep)


# Each credential line is masked on its own; the line after it must not change that result.
_CREDENTIAL_LINES = [
    "api_key: rotation_schedule_monthly_v2",
    "access_token=rotation_schedule_monthly_v2",
    "bearer_token: rotation_schedule_monthly_v2",
    "Enter the password: authenticated_user logged in",
    "export TOKEN=settings_loader_ok ran",
    "aws_secret_access_key = " + "A" * 40,
    "client_secret: rotation_schedule_monthly_v2",
    "send the bearer secret_key_base_name next",
    "$ devops config set ai.api_key ai.api_key is stored in the keyring",
]


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "api_key: rotation_schedule_monthly_v2\n(rotated monthly)",
            "api_key=<masked-api-key>\n(rotated monthly)",
            id="parenthesis-on-the-next-line",
        ),
        pytest.param(
            "access_token=rotation_schedule_monthly_v2\r\n\r\n(next paragraph)",
            "api_key=<masked-api-key>\r\n\r\n(next paragraph)",
            id="parenthesis-after-a-blank-line",
        ),
        pytest.param(
            "bearer_token: rotation_schedule_monthly_v2\n  (rotated monthly)",
            "api_key=<masked-api-key>\n  (rotated monthly)",
            id="indented-parenthesis-on-the-next-line",
        ),
        pytest.param(
            "api_key = settings_mod.get_ai_api_key (st)",
            "api_key = settings_mod.get_ai_api_key (st)",
            id="call-on-the-same-line",
        ),
    ],
)
def test_a_parenthesis_on_the_next_line_does_not_unmask_a_credential(
    text: str, expected: str, syntax: str
) -> None:
    """The call check after an `api_key` value reads only the rest of its own line (#2471).

    A `(` on the line of the value marks a call, such as `api_key=settings.read_key(st)`, which
    stays as written. A `(` at the start of a later line said nothing about the value, but it
    stopped the match, so the value stayed in clear text.
    """
    assert redact_text(text, syntax=syntax) == expected


@example(first_line=_CREDENTIAL_LINES[0], line_break="\n", next_line="(rotated monthly)")
@example(first_line=_CREDENTIAL_LINES[1], line_break="\r\n\r\n", next_line="(next paragraph)")
@given(
    first_line=st.sampled_from(_CREDENTIAL_LINES),
    line_break=st.sampled_from(["\n", "\r\n", "\n\n", "\r\n\r\n"]),
    next_line=st.text(alphabet=st.characters(exclude_characters="\r\n"), max_size=40),
)
def test_the_next_line_never_changes_how_a_credential_line_is_masked(
    first_line: str, line_break: str, next_line: str
) -> None:
    """Masking two lines gives the same text as masking each line on its own."""
    for syntax in ("data", "code"):
        assert redact_text(f"{first_line}{line_break}{next_line}", syntax=syntax) == (
            redact_text(first_line, syntax=syntax)
            + line_break
            + redact_text(next_line, syntax=syntax)
        )


# =============================================================================
# GitHub token prefixes
# =============================================================================

_TOKEN_BODY = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"  # 36 characters, the legacy body length


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("ghp_" + _TOKEN_BODY, id="personal-access-token"),
        pytest.param("gho_" + _TOKEN_BODY, id="oauth-access-token"),
        pytest.param("ghu_" + _TOKEN_BODY, id="user-to-server-token"),
        pytest.param("ghs_" + _TOKEN_BODY, id="legacy-installation-token"),
        pytest.param("ghr_" + _TOKEN_BODY, id="refresh-token"),
        pytest.param(
            "github_pat_" + _TOKEN_BODY[:22] + "_" + (_TOKEN_BODY * 2)[:59],
            id="fine-grained-personal-access-token",
        ),
        pytest.param(installation_token(), id="installation-token-with-jwt"),
    ],
)
def test_every_github_token_prefix_is_masked_whole(token: str) -> None:
    """Comparing the whole line proves no part of the token is printed."""
    assert mask_secrets(f"remote: {token} rejected") == "remote: <masked-github-token> rejected"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("ghu_123456789", id="body-below-10-characters"),
        pytest.param("ghs_" + "a" * 35, id="installation-body-below-36-characters"),
        pytest.param("github_pat_" + "a" * 19, id="fine-grained-body-below-20-characters"),
        pytest.param("xghr_1234567890abcdef", id="prefix-inside-a-longer-word"),
        pytest.param("def test_it_reads_ghu_login_of_the_user():", id="identifier-containing-ghu"),
        pytest.param(
            "def test_refresh_reads_ghr_record_of_the_account():", id="identifier-containing-ghr"
        ),
        pytest.param(
            "test_plan_says_it_read_ghs_record_of_the_machine_account_and_its_owner",
            id="identifier-containing-ghs",
        ),
    ],
)
def test_a_near_miss_github_token_is_left_alone(text: str) -> None:
    assert mask_secrets(text) == text


# =============================================================================
# Syntax-aware secret masking and enclosed tokens (#889)
# =============================================================================


@pytest.mark.parametrize(
    ("text", "syntax", "expected"),
    [
        ("password=cfg.db_password", "code", "password=cfg.db_password"),
        ("password=cfg.db_password", "data", "password=<masked-password>"),
        ("password=settings.Hunter22", "code", "password=settings.Hunter22"),
        ("password=settings.Hunter22", "data", "password=<masked-password>"),
        ("password=cfg.db_password", None, "password=<masked-password>"),
        ("password=settings.Hunter22", None, "password=<masked-password>"),
    ],
)
def test_syntax_aware_secret_masking_distinguishes_code_from_data(
    text: str,
    syntax: str | None,
    expected: str,
) -> None:
    """Unquoted code expressions stay as written in code syntax, and are masked in data syntax."""
    if syntax is None:
        assert mask_secrets(text) == expected
    else:
        assert mask_secrets(text, syntax=syntax) == expected


def test_tokens_enclosed_in_brackets_are_masked() -> None:
    """A token right after '<' is masked; documentation placeholders below minimum lengths are left alone."""
    inst = installation_token()
    assert mask_secrets(f"<{inst}>") == "<<masked-github-token>>"
    assert mask_secrets("<sk-ant-api03-abcdef123456789012345678>") == "<<masked-anthropic-key>>"
    assert mask_secrets("<sk-proj-abcdef1234567890abcdef1234567890>") == "<<masked-openai-key>>"
    # Placeholders below minimum lengths remain unmasked
    assert mask_secrets("<ghp_token>") == "<ghp_token>"
    assert mask_secrets("<ghs_token>") == "<ghs_token>"
    assert mask_secrets("<sk-key>") == "<sk-key>"


# =============================================================================
# A quote that the mask did not open stays (#2569)
# =============================================================================


_QUERY_SECRETS = [
    pytest.param("token", "token=<masked-token>", "AGJ4EXAMPLE1234567890", id="token"),
    pytest.param("auth_token", "token=<masked-token>", "AGJ4EXAMPLE1234567890", id="auth-token"),
    pytest.param("password", "password=<masked-password>", "hunter2hunter2", id="password"),
    pytest.param(
        "client_secret",
        "client_secret=<masked-client-secret>",
        "abcdefghij0123456789abcdefghij",
        id="client-secret",
    ),
    pytest.param(
        "aws_secret_access_key",
        "aws_secret_access_key=<masked-aws-secret>",
        "A" * 40,
        id="aws-secret-access-key",
    ),
]


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(("keyword", "masked", "secret"), _QUERY_SECRETS)
def test_the_closing_quote_of_a_json_string_stays_when_a_query_secret_in_it_is_masked(
    keyword: str, masked: str, secret: str, syntax: str
) -> None:
    """The reply of `devops gh api repos/<owner>/<repo>/contents/<path>` for a private
    repository has a `download_url` with a `token=` query parameter. The mask took the quote that
    closes the string together with the value, so the printed reply was not valid JSON."""
    url = "https://example.com/o/r/f.txt"
    reply = json.dumps({"download_url": f"{url}?{keyword}={secret}", "type": "file"})

    out = redact_text(reply, syntax=syntax)

    assert json.loads(out) == {"download_url": f"{url}?{masked}", "type": "file"}
    assert secret not in out


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(("keyword", "masked", "secret"), _QUERY_SECRETS)
def test_the_escaped_quote_after_a_secret_in_a_json_string_stays_escaped(
    keyword: str, masked: str, secret: str, syntax: str
) -> None:
    """A JSON string writes a quote mark as a backslash and the mark. The mask must leave the two
    together. A mask of the backslash alone leaves an unescaped quote mark that ends the string
    early. The text is the `href` of a link in the `body` field of an API reply."""
    url = "https://example.com/o/r/f.txt"
    reply = json.dumps({"body": f'<a href="{url}?{keyword}={secret}">f</a>', "n": 1})

    out = redact_text(reply, syntax=syntax)

    assert json.loads(out) == {"body": f'<a href="{url}?{masked}">f</a>', "n": 1}
    assert secret not in out


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("keyword", "masked", "secret"),
    [
        pytest.param("token", "token=<masked-token>", "AGJ4EXAMPLE1234567890", id="token"),
        pytest.param("password", "password=<masked-password>", "hunter2hunter2", id="password"),
    ],
)
def test_a_double_backslash_at_the_end_of_a_secret_in_a_json_string_is_one_character(
    keyword: str, masked: str, secret: str, syntax: str
) -> None:
    """A JSON string writes one backslash as two. A mask that splits the pair leaves a lone
    backslash that escapes the quote mark closing the string."""
    url = "https://example.com/o/r/f.txt"
    reply = json.dumps({"url": f"{url}?{keyword}={secret}\\", "n": 1})

    out = redact_text(reply, syntax=syntax)

    assert json.loads(out) == {"url": f"{url}?{masked}", "n": 1}
    assert secret not in out


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        pytest.param(
            "{'download_url':'https://example.com/f?token=AGJ4EXAMPLE1234567890','type':'file'}",
            "{'download_url':'https://example.com/f?token=<masked-token>','type':'file'}",
            id="single-quoted-string",
        ),
        pytest.param(
            '{"note": "set token=\'AGJ4EXAMPLE1234567890\' now"}',
            '{"note": "set token=<masked-token> now"}',
            id="a-pair-of-single-quotes-inside-a-json-string",
        ),
        pytest.param(
            'token="AGJ4EXAMPLE1234567890" next',
            "token=<masked-token> next",
            id="a-pair-of-quotes-around-the-value",
        ),
        pytest.param(
            "token='AGJ4EXAMPLE1234567890\" next",
            'token=<masked-token>" next',
            id="a-quote-of-the-other-kind-is-not-the-closing-quote",
        ),
        pytest.param(
            "https://example.com/f?token=AGJ4EXAMPLE1234567890",
            "https://example.com/f?token=<masked-token>",
            id="a-bare-value-at-the-end-of-the-text",
        ),
        pytest.param(
            "token=AGJ4EXAMPLE1234567890 next",
            "token=<masked-token> next",
            id="a-bare-value-before-a-space",
        ),
    ],
)
def test_a_quote_stays_unless_it_closes_a_quote_that_opened_the_value(
    text: str, masked: str, syntax: str
) -> None:
    """The mask takes a closing quote only together with the quote that opened the value. A quote
    of the other kind is not that quote."""
    assert redact_text(text, syntax=syntax) == masked


def test_a_resource_name_after_secret_is_not_masked() -> None:
    """The word `Secret` in front of a Kubernetes resource name stays readable (#5240)."""
    text = "The Kubernetes object of kind " + "Secret" + " " + "devops" + "-" + "cli is absent."

    assert mask_secrets(text) == text


def test_a_subcommand_after_token_is_not_masked() -> None:
    """The vault group `token` before its subcommand stays readable (#5240)."""
    text = "Run `devops vault " + "token" + " " + "revoke" + "-" + "self`."

    assert mask_secrets(text) == text


def test_drop_credential_keys_removes_each_credential_key_at_any_depth() -> None:
    """A credential-named key leaves at any depth of dicts and lists, and a count under such a
    name stays, because a number or a boolean is no credential (#4147)."""
    from devops_cli.security import sanitizer

    assert hasattr(sanitizer, "drop_credential_keys"), (
        "security/sanitizer.py must define drop_credential_keys (#4147)"
    )
    data = {
        "github_token": "example-value",
        "repository": "example/repo",
        "database": {"db_password": "example-value", "host": "db.example.com"},
        "entries": [{"secret": "example-value", "name": "first"}],
        "roadmap": {"review": {"token_budget": 16000000}},
        "ai": {"max_tokens": 4096, "use_token": True},
    }

    dropped = sanitizer.drop_credential_keys(data)

    assert dropped == {
        "repository": "example/repo",
        "database": {"host": "db.example.com"},
        "entries": [{"name": "first"}],
        "roadmap": {"review": {"token_budget": 16000000}},
        "ai": {"max_tokens": 4096, "use_token": True},
    }
    assert dropped["roadmap"]["review"]["token_budget"] == 16000000
    assert dropped["ai"]["max_tokens"] == 4096
    assert dropped["ai"]["use_token"] is True


def test_find_secret_reports_private_key_block_line_and_label() -> None:
    """`find_secret` returns the start line and `<masked-private-key>` for a multi-line key (#8947)."""
    from devops_cli.security.sanitizer import SecretMatch, find_secret

    text = (
        "# header\n"
        "second line\n"
        "third line\n"
        "-----BEGIN " + "PRIVATE KEY-----\n"
        "MIIBVQIBADANBgkqhkiG9w0BAQEFAASCAT8wggE7AgEAAkEA\n"
        "-----END " + "PRIVATE KEY-----\n"
    )
    assert find_secret(text) == SecretMatch(line=4, label="<masked-private-key>")


def test_find_secret_reports_multiline_gcp_service_account_line_and_label() -> None:
    """`find_secret` keeps line 2 when `google` ends line 2 and `service account` starts line 3 (#8947)."""
    from devops_cli.security.sanitizer import SecretMatch, find_secret

    text = "# header\nuse google\nservice account credentials\n"
    assert find_secret(text) == SecretMatch(line=2, label="<masked-gcp-service-account>")


def test_find_secret_returns_none_for_clean_text() -> None:
    """`find_secret` returns `None` when `redact_text` leaves text unchanged (#8947)."""
    from devops_cli.security.sanitizer import find_secret

    assert find_secret("plain prose on\ntwo clean lines\n") is None


# =============================================================================
# The name of a credential: a prefix, a quoted key, and the formats of more services
# =============================================================================

# Invented values, in parts, so a secret scanner does not read them as credentials.
_VALUE = "Zq7" + "XkP2mN9" + "vR4tB8wL"
_BASIC_PAIR = base64.b64encode(f"ada:{_VALUE}".encode()).decode()


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        pytest.param(f"DB_PASSWORD={_VALUE}", "DB_PASSWORD=<masked-password>", id="env-password"),
        pytest.param(f"PGPASSWORD={_VALUE} psql", "PGPASSWORD=<masked-password> psql", id="joined"),
        pytest.param(f"MYSQL_PWD={_VALUE}", "MYSQL_PWD=<masked-password>", id="env-pwd"),
        pytest.param(
            f"export VAULT_TOKEN={_VALUE}", "export VAULT_TOKEN=<masked-token>", id="env-token"
        ),
        pytest.param(f"SECRET_KEY={_VALUE}", "SECRET_KEY=<masked-api-key>", id="env-secret-key"),
        pytest.param(f"APP_SECRET={_VALUE}", "APP_SECRET=<masked-secret>", id="env-secret"),
        pytest.param(f"db_password: {_VALUE}", "db_password: <masked-password>", id="yaml"),
        pytest.param(f"dbPassword: {_VALUE}", "dbPassword: <masked-password>", id="camel-case"),
        pytest.param(
            f'DB_PASSWORD="{_VALUE}" run', 'DB_PASSWORD="<masked-password>" run', id="quoted-value"
        ),
        pytest.param(
            'DB_PASSWORD="correct horse battery" run',
            'DB_PASSWORD="<masked-password>" run',
            id="a-quoted-value-with-spaces",
        ),
        pytest.param(
            f"{{'password': '{_VALUE}'}}", "{'password': '<masked-password>'}", id="python-dict"
        ),
        pytest.param(
            f"'token' => '{_VALUE}'", "'token' => '<masked-token>'", id="an-arrow-after-the-key"
        ),
        pytest.param(
            f"set `DB_TOKEN={_VALUE}`.", "set `DB_TOKEN=<masked-token>`.", id="a-markdown-code-span"
        ),
        pytest.param(
            f"DB_PASSWORD={_VALUE} (rotated)",
            "DB_PASSWORD=<masked-password> (rotated)",
            id="a-comment-after-the-value",
        ),
        pytest.param(f"DB_PASSWORD:={_VALUE}", "DB_PASSWORD:=<masked-password>", id="colon-equals"),
        pytest.param(
            f"{{db_password: {_VALUE}}}", "{db_password: <masked-password>}", id="a-flow-mapping"
        ),
        pytest.param(
            "url?api_key=Zq7XkP2mN9vR&page=2", "url?api_key=<masked-api-key>&page=2", id="a-query"
        ),
        pytest.param(
            f'{{"X-Api-Key":["{_VALUE}"]}}', '{"X-Api-Key":["<masked-api-key>"]}', id="a-list"
        ),
        pytest.param(
            f"{{'password': b'{_VALUE}'}}", "{'password': b'<masked-password>'}", id="bytes"
        ),
        pytest.param(f'{{"pwd": "{_VALUE}"}}', '{"pwd": "<masked-password>"}', id="json-pwd"),
        pytest.param(
            '{"password": "Zq7XkP2m`!$%"}', '{"password": "<masked-password>"}', id="a-backtick"
        ),
        pytest.param(
            "db_password: 'Zq7XkP2m''N9vR4tB8wL'",
            "db_password: '<masked-password>'",
            id="a-yaml-escape",
        ),
        pytest.param(
            "DB_PASSWORD='Zq7XkP2m'\\''N9vR4tB8wL' run",
            "DB_PASSWORD='<masked-password>' run",
            id="a-shell-escape",
        ),
        pytest.param("client_secret = 9876543210", "client_secret = <masked-secret>", id="digits"),
        pytest.param(
            '{"secret": "correct-horse-battery-staple"}',
            '{"secret": "<masked-secret>"}',
            id="a-passphrase-in-json",
        ),
        pytest.param(
            "jwt.secret=correct-horse-battery", "jwt.secret=<masked-secret>", id="a-properties-file"
        ),
        pytest.param(
            f'{{"password": "{_VALUE} and mo',
            '{"password": "<masked-password>',
            id="a-json-text-cut-in-the-value",
        ),
    ],
)
def test_the_value_of_a_credential_name_is_masked_and_the_name_stays(
    text: str, masked: str, syntax: str
) -> None:
    """The credential word is the end of the name, whatever stands before it."""
    assert redact_text(text, syntax=syntax) == masked


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize("indent", [None, 2])
@pytest.mark.parametrize(
    ("key", "label"),
    [
        ("password", "<masked-password>"),
        ("db_password", "<masked-password>"),
        ("token", "<masked-token>"),
        ("refreshToken", "<masked-token>"),
        ("client_secret", "<masked-secret>"),
        ("api_key", "<masked-api-key>"),
    ],
)
@pytest.mark.parametrize(
    "value", [_VALUE, f"{_VALUE} with spaces", f'{_VALUE}"quoted"', f"it's {_VALUE}\\"]
)
def test_the_value_of_a_json_key_is_masked_and_the_text_stays_json(
    key: str, label: str, value: str, indent: int | None, syntax: str
) -> None:
    """This holds for a JSON document, and for a JSON document inside a string of another one."""
    document = json.dumps({key: value, "n": 1}, indent=indent)

    assert json.loads(redact_text(document, syntax=syntax)) == {key: label, "n": 1}

    inner = json.dumps({key: value, "n": 1})
    outer = json.loads(redact_text(json.dumps({"log": inner, "n": 2}), syntax=syntax))
    assert (json.loads(outer["log"]), outer["n"]) == ({key: label, "n": 1}, 2)


def test_a_json_number_under_a_password_key_becomes_a_string() -> None:
    """A mask with no quote marks is not a JSON value."""
    assert redact_text('{"password": 1234567890}') == '{"password": "<masked-password>"}'


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    "text",
    [
        "max_tokens=8192",
        "total_tokens: 12345678",
        "token_count=1234567890",
        "cost_per_token: 0.00000125",
        '{"price_per_token": 1.25e-06}',
        "num_password_resets=12345678",
        "password_hash = hashlib.md5(x)",
        "password_file=/etc/app/passwd",
        "ssh_private_key: ~/.ssh/id_ed25519",
        "has_token: true",
        '{"has_token": false, "token": null}',
        "secretName: devops-cli",
        "secret: devops-cli",
        'kube_secret_info{secret="devops-cli"}',
        "Secret: `k8s/app/deployment.yaml:75:envFrom` with",
        "privateKey: $github-privateKey",
        "join_token: \"{{ node_token['content'] | trim }}\"",
        'export VAULT_TOKEN="$(vault print token)"',
        'export ANTHROPIC_API_KEY="sk-ant-..."',
        "api_key=get_ai_api_key(settings)",
        "grep -c '^DB_PASSWORD='",
        'x{namespace="a", secret="s3-credentials"}',
        'existingSecret: "postgres-credentials"',
        "--set auth.existingSecret=postgres-credentials",
        'secretKey: "admin-password"',
        "secretKey: .dockerconfigjson",
        'GH_TOKEN: "${{ secrets.GITHUB_TOKEN }}"',
        "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set it}",
        "API_KEY=<YOUR_API_KEY>",
        "create_embedder(ai, api_key=self._api_key)",
        "if api_token==expected_token:",
        '{"input_cost_per_token": "0.00000125"}',
        "Unexpected token: 'end of input'",
        "a secret: `find_secret` / `redact_text`",
        "Unknown Secret: devops/infra-ssh-key",
        "argocd/argocd-notifications-secret: github-appID, github-privateKey",
        "+ db_password = (sensitive value)",
        '{"db_password": "(sensitive value)"}',
        "+ api_token = (known after apply)",
        '{"API_TOKEN": "<base64 of keyring api_token, else of the live value>"}',
        "secretKey: admin-password",
        "vault_token: unexpected status",
        "DB_PASSWORD=${DB_PASSWORD}",
        "GH_TOKEN=$GITHUB_TOKEN",
        "VAULT_TOKEN=<vault-token>",
        "OLDPWD=/workspaces/project",
        "The basic authentication scheme is documented",
        "Basic understanding",
        "Authorization: Basic authentication",
    ],
)
def test_a_name_that_only_looks_like_a_credential_keeps_its_value(text: str, syntax: str) -> None:
    """A count, a path, a reference, a resource name and prose are not credentials."""
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize(
    "text",
    [
        "api_token: SecretStr",
        "self.api_token = api_token",
        "client(api_token=github_token)",
        "db_password = cfg.db_password",
        'headers = {"token": get_token(st)}',
        'payload = {"password": cfg.db_password}',
        "api_key: Option<String>,",
        "def connect(api_token: str|None=None):",
        "x_token = config?.apiToken",
        "$db_password = $this->password;",
        "db_password := &cfg.Password",
    ],
)
def test_a_name_on_the_right_of_a_credential_name_stays_in_code(text: str) -> None:
    """A review reads the code as written: an unquoted name or call is not a literal value."""
    assert redact_text(text, syntax="python") == text


@pytest.mark.parametrize("text", ["DB_PASSWORD=correcthorse", "API_TOKEN=Zq7XkP2m.N9vR.4tB8wL"])
def test_an_unquoted_word_in_a_shell_script_is_a_literal(text: str) -> None:
    """A shell script has no names on the right of an assignment without a `$`."""
    name = text.partition("=")[0]
    label = "<masked-password>" if name == "DB_PASSWORD" else "<masked-token>"

    assert redact_text(text, syntax="bash") == f"{name}={label}"


def test_a_json_document_that_a_log_cut_inside_a_string_loses_no_other_field() -> None:
    """The end of the outer string ends the value, so the fields after it stay."""
    inner = json.dumps({"password": _VALUE})[:-6]
    text = json.dumps({"log": inner, "user": "ada", "status": 500})

    assert json.loads(redact_text(text)) == {
        "log": '{"password": "<masked-password>',
        "user": "ada",
        "status": 500,
    }


@pytest.mark.parametrize("after", [{"note": "it's here", "n": 1}, {"n": 1}])
def test_a_python_dictionary_that_a_log_cut_inside_a_string_loses_no_other_field(
    after: dict[str, object],
) -> None:
    """An apostrophe in a later field is not the mark that ends the value."""
    text = json.dumps({"log": "{'password': '" + _VALUE, **after})

    assert json.loads(redact_text(text)) == {"log": "{'password': '<masked-password>", **after}


def test_a_cut_dictionary_with_no_value_leaves_the_next_field_alone() -> None:
    """The mark that ends the outer string does not open a value."""
    text = json.dumps({"log": ["{'password': ", 12345678], "note": "it stays"})

    assert redact_text(text) == text


_NESTED_JSON_LABELS = {
    "password": "<masked-password>",
    "token": "<masked-token>",
    "api_key": "<masked-api-key>",
    "client_secret": "<masked-secret>",
    "DB_PASSWORD": "<masked-password>",
    "accessToken": "<masked-token>",
    "apiKey": "<masked-api-key>",
    "clientSecret": "<masked-secret>",
}


def _document_at_depth(name: str, depth: int) -> str:
    """A JSON document whose member `name` holds `_VALUE`, inside `body` strings `depth` deep."""
    text = json.dumps({name: _VALUE, "user": "alice"})
    for _ in range(depth):
        text = json.dumps({"body": text})
    return text


@pytest.mark.parametrize("depth", range(5))
@pytest.mark.parametrize("name", list(_NESTED_JSON_LABELS))
def test_nested_json_masks_a_value_at_each_depth(name: str, depth: int) -> None:
    """The keys of a document inside two or more strings are read, and the JSON stays valid."""
    masked = redact_text(_document_at_depth(name, depth))

    assert _VALUE not in masked
    assert _NESTED_JSON_LABELS[name] in masked
    inner = masked
    for _ in range(depth):
        inner = json.loads(inner)["body"]
        assert _VALUE not in inner
    assert json.loads(inner) == {name: _NESTED_JSON_LABELS[name], "user": "alice"}


@pytest.mark.parametrize("depth", range(5))
@pytest.mark.parametrize("name", list(_NESTED_JSON_LABELS))
def test_nested_json_a_second_mask_changes_nothing(name: str, depth: int) -> None:
    """A second call of `redact_text` returns the masked text as it is."""
    masked = redact_text(_document_at_depth(name, depth))

    assert redact_text(masked) == masked


def _dumps_with_unicode_quotes(item: object) -> str:
    """Write each quote mark in a string as a `\\u0022` escape, as `System.Text.Json` does."""
    return re.sub(r"\\(.)", lambda pair: "\\u0022" if pair[1] == '"' else pair[0], json.dumps(item))


@pytest.mark.parametrize("depth", range(5))
@pytest.mark.parametrize("writers", ["unicode", "unicode inside", "unicode outside"])
@pytest.mark.parametrize("name", list(_NESTED_JSON_LABELS))
def test_nested_json_with_unicode_quote_marks_is_masked(
    name: str, writers: str, depth: int
) -> None:
    """A document of one writer inside the string of another writer is masked too (#11796)."""
    text = json.dumps({name: _VALUE, "path": "C:\\", "user": 'the "x" one'})
    for layer in range(depth):
        inside = layer < depth / 2
        plain = writers == ("unicode outside" if inside else "unicode inside")
        text = (json.dumps if plain else _dumps_with_unicode_quotes)({"body": text})

    masked = redact_text(text)

    assert _VALUE not in masked
    assert redact_text(masked) == masked
    for _ in range(depth):
        masked = json.loads(masked)["body"]
    label = _NESTED_JSON_LABELS[name]
    assert json.loads(masked) == {name: label, "path": "C:\\", "user": 'the "x" one'}


@pytest.mark.parametrize("depth", range(8))
@pytest.mark.parametrize("dumps", [json.dumps, _dumps_with_unicode_quotes])
@pytest.mark.parametrize("names", [("password", "content"), ("content", "password")])
def test_nested_json_beside_an_export_line_is_masked(
    names: tuple[str, str], dumps: Callable[[object], str], depth: int
) -> None:
    """A second credential in the document does not change the escapes before the decode (#11791)."""
    members = {"password": _VALUE, "content": 'export TOKEN="abc"'}
    text = dumps({name: members[name] for name in names})
    for _ in range(depth):
        text = dumps({"body": text})

    masked = redact_text(text)

    assert _VALUE not in masked
    assert redact_text(masked) == masked
    for _ in range(depth):
        masked = json.loads(masked)["body"]
    assert json.loads(masked)["password"] == "<masked-password>"


@pytest.mark.parametrize("first", ['monitor is 5" wide', '{"body": "{\\u0022password'])
def test_a_stray_quote_mark_does_not_hide_the_values_of_the_next_lines(first: str) -> None:
    """The search for JSON strings starts again on each line, because no JSON string has a line break."""
    line = _dumps_with_unicode_quotes({"body": json.dumps({"password": _VALUE})})

    masked = redact_text("\n".join([first, line, line]))

    assert masked.split("\n")[1:] == [redact_text(line)] * 2
    assert _VALUE not in masked


def _dumps_as_dotnet(item: object) -> str:
    """Write a quote mark and an apostrophe in a string as `System.Text.Json` does."""
    return _dumps_with_unicode_quotes(item).replace("'", "\\u0027")


@pytest.mark.parametrize("mark", ["'", '"', "!'", '"!', '$"', "''", '""', "\\'"])
@pytest.mark.parametrize("quote", ["", '"', "'"])
def test_a_quote_mark_in_a_password_of_a_dotnet_log_shows_no_part_of_it(
    quote: str, mark: str
) -> None:
    """The decode for other escapes of the string does not end the value at the mark."""
    value = f"{quote}Tr0ub4dor{mark}{_VALUE}{quote}"
    text = f'Login failed for user "app". Server=db;Password={value};Encrypt=true'

    masked = redact_text(_dumps_as_dotnet({"Message": text}))

    assert _VALUE not in masked
    assert json.loads(masked)["Message"].endswith(";Encrypt=true")
    assert redact_text(masked) == masked


@pytest.mark.parametrize("writers", ["pu", "uu", "ppu", "pup", "puu", "uuu"])
@pytest.mark.parametrize("mark", ["'", '"', "!'", '!"', "'!", '"!'])
def test_a_quote_mark_in_a_password_of_a_nested_document_shows_no_part_of_it(
    mark: str, writers: str
) -> None:
    """The mark is an escape in the inner document, and the decode of the outer string keeps it."""
    text = f"cannot open orders: Password=Tr0ub4dor{mark}{_VALUE};Timeout=5"
    for writer in writers:
        text = (json.dumps if writer == "p" else _dumps_as_dotnet)({"body": text})

    masked = redact_text(text)

    assert _VALUE not in masked
    for _ in writers:
        masked = json.loads(masked)["body"]
    assert masked.endswith(";Timeout=5")


@pytest.mark.parametrize("space", ["", "\n  "])
def test_nested_json_array_beside_an_export_line_is_masked(space: str) -> None:
    """A JSON array is a document too, also after white space."""
    text = _dumps_with_unicode_quotes(['export TOKEN="abc"', {"password": _VALUE}])
    text = _dumps_with_unicode_quotes({"body": space + text})

    masked = redact_text(text)

    assert _VALUE not in masked
    assert json.loads(json.loads(masked)["body"])[1] == {"password": "<masked-password>"}


@pytest.mark.parametrize("dumps", [json.dumps, _dumps_with_unicode_quotes])
@pytest.mark.parametrize("first", ["1" * 4301, "[" * 100_000])
def test_nested_json_that_the_parser_refuses_raises_nothing(
    first: str, dumps: Callable[[object], str]
) -> None:
    """`json.loads` refuses an integer of more than 4300 digits and a very deep array."""
    reply = _dumps_with_unicode_quotes({"password": _VALUE})
    text = _dumps_with_unicode_quotes({"body": f'{{"n": {first}, "log": {dumps(reply)}}}'})

    assert _VALUE not in redact_text(text)


def test_nested_json_with_no_credential_keeps_its_text() -> None:
    """The pass encodes no string that the mask did not change, so each escape stays as it is."""
    text = _dumps_with_unicode_quotes({"body": json.dumps({"user": "Zo\u00eb", "path": "a/b"})})
    text = text.replace("/", "\\/")

    assert redact_text(text) == text


def test_nested_json_is_read_with_the_syntax_of_the_text() -> None:
    """In code, the name of a variable after a credential name stays at each depth."""
    text = json.dumps({"a": json.dumps({"b": json.dumps({"code": "password=os.environ"})})})

    assert redact_text(text, "code") == text
    assert redact_text(text, "data") != text


def test_nested_json_is_read_through_nine_strings_and_no_more() -> None:
    """The rules read one string, and the pass decodes eight more."""
    assert _VALUE not in redact_text(_document_at_depth("password", 9))
    assert _VALUE in redact_text(_document_at_depth("password", 10))


def test_nested_json_a_log_with_no_deep_escape_parses_no_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A log of depth 0 and depth 1 JSON lines calls `json.loads` zero times."""
    calls: list[str] = []
    real_loads = json.loads

    def spy(text: str) -> object:
        calls.append(text)
        return real_loads(text)

    lines = [_document_at_depth("password", 0), _document_at_depth("password", 1)]
    log = "\n".join(line for _ in range(500) for line in lines)
    monkeypatch.setattr(json, "loads", spy)

    assert _VALUE not in redact_text(log)
    assert calls == []


def test_nested_json_a_backslash_before_a_quote_parses_no_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A log of depth 0 and depth 1 lines whose value ends in a backslash calls no `json.loads`."""
    calls: list[str] = []
    real_loads = json.loads

    def spy(text: str) -> object:
        calls.append(text)
        return real_loads(text)

    lines = [
        json.dumps({"path": "C:\\"}),
        json.dumps({"body": json.dumps({"path": "C:\\"})}),
    ]
    log = "\n".join(line for _ in range(500) for line in lines)
    monkeypatch.setattr(json, "loads", spy)

    assert redact_text(log) == log
    assert calls == []


def test_nested_json_a_deep_document_starts_no_parse_of_the_other_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In a log with one deep document, a string of a depth 1 line is not decoded."""
    calls: list[str] = []
    real_loads = json.loads

    def spy(text: str) -> object:
        calls.append(text)
        return real_loads(text)

    shallow = _document_at_depth("token", 1)
    monkeypatch.setattr(json, "loads", spy)

    masked = redact_text("\n".join([shallow, _document_at_depth("password", 2), shallow]))

    assert _VALUE not in masked
    assert any("password" in call for call in calls)
    assert not any("token" in call for call in calls)


def _rows_two_strings_deep() -> str:
    rows = json.dumps([{"file": f"src/token_{i}.py", "line": i} for i in range(20)])
    return json.dumps({"body": json.dumps({"args": rows})})


@pytest.mark.parametrize("cut", [1, 2, 3, 4, 5, 6, 40])
def test_nested_json_a_cut_document_is_searched_one_time(cut: int) -> None:
    """The unclosed string takes the rest of the text, so no later quote mark starts a new search.

    With a new search at each quote mark, the time grows with the square of the length.
    """
    text = _rows_two_strings_deep()[:-cut]

    spans = [match.span() for match in _JSON_STRING_LITERAL_RE.finditer(text)]

    assert spans == [(1, 7), (9, len(text))]
    assert redact_text(text) == text


@pytest.mark.parametrize("depth", range(2, 5))
def test_nested_json_a_cut_line_does_not_hide_the_value_of_the_next_line(depth: int) -> None:
    """Each cut of a line, also inside a run of backslashes, leaves the next line masked.

    The search ends the unclosed string at the first quote mark of the next line. It starts again
    at the first escaped quote mark in the string of that line, and reads the rest from there.
    """
    whole = _document_at_depth("password", depth)
    note = _document_at_depth("note", depth).replace(_VALUE, "some text")

    for cut in range(1, len(note)):
        masked = redact_text(f"{note[:cut]}\n{whole}")

        assert _VALUE not in masked
        assert masked.rpartition("\n")[2] == redact_text(whole)


@pytest.mark.parametrize("depth", range(1, 9))
def test_nested_json_a_cut_text_keeps_the_next_line_after_a_value(depth: int) -> None:
    """The escape of a line break ends a value, however many backslashes the strings give it."""
    text = f"token: {_VALUE}\nregion: eu"
    for _ in range(depth):
        text = json.dumps({"body": text})

    masked = redact_text(text[:-2])

    assert _VALUE not in masked
    assert "region: eu" in masked


@pytest.mark.parametrize("wrong", ["\\x1b", "\\u12", "\n", "\x00"])
def test_nested_json_a_string_that_is_no_json_stays_as_it_is(wrong: str) -> None:
    """A string with a wrong escape or a raw control character raises nothing."""
    text = _rows_two_strings_deep().replace("src/token_3.py", f"src/token_{wrong}.py")

    assert redact_text(text) == text


@pytest.mark.parametrize(
    "text",
    [
        'log.info("password: " + user.password + " end")',
        'print("db_password=", cfg.db_password, "x")',
        'read -s -p "Password: " DB_PASS; echo "saved"',
    ],
)
@pytest.mark.parametrize("syntax", ["data", "code"])
def test_the_mark_that_closes_a_label_opens_no_value(text: str, syntax: str) -> None:
    """The text between two strings of a program is not a value in quote marks."""
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("DB_PASSWORD=Ab1x)!@#$%^&*", "DB_PASSWORD=<masked-password>"),
        ("call(db_password=Ab1xCd2y).", "call(db_password=<masked-password>)."),
        ('SECRET_KEY="correct horse battery staple"', 'SECRET_KEY="<masked-api-key>"'),
        (f"X-Api-Key:[{_VALUE}]", "X-Api-Key:[<masked-api-key>]"),
    ],
)
def test_a_value_with_marks_or_spaces_is_masked_whole(text: str, masked: str) -> None:
    """A bracket ends a value only at its end, and a second pass changes nothing."""
    assert redact_text(text) == masked
    assert redact_text(masked) == masked


@pytest.mark.parametrize(
    ("secret", "masked"),
    [
        ("gh" + "p_" + _VALUE * 2, "<masked-github-token>"),
        ("sk-" + "ant-" + _VALUE * 2, "<masked-anthropic-key>"),
        ("sk-" + "proj-" + _VALUE * 2, "<masked-openai-key>"),
        ("AK" + "IA" + "1234567890ABCDEF", "<masked-aws-key-id>"),
        ("gl" + "pat-" + _VALUE * 2, "<masked-gitlab-token>"),
        ("hf" + "_" + _VALUE * 2, "<masked-huggingface-token>"),
        ("hv" + "s." + _VALUE * 2, "<masked-vault-token>"),
        ("xo" + "xb-123456789012-123456789012-" + _VALUE, "<masked-slack-token>"),
        ("AI" + "za" + "SyA1234567890abcdefghijklmnopqrstuv", "<masked-google-api-key>"),
        ("np" + "m_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8", "<masked-npm-token>"),
        ("gl" + "sa_" + (_VALUE + _VALUE)[:32] + "_1a2b3c4d", "<masked-grafana-token>"),
        ("Bearer " + _VALUE, "Bearer <masked-token>"),
        ("Basic " + _BASIC_PAIR, "Basic <masked-basic-credentials>"),
    ],
)
@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\t"])
def test_a_credential_after_a_line_break_in_a_json_string_is_masked(
    secret: str, masked: str, line_break: str
) -> None:
    """In JSON text a line break is a backslash and an `n`, and the `n` is no part of the word."""
    text = json.dumps({"log": f"started{line_break}{secret}"})

    assert json.loads(redact_text(text)) == {"log": f"started{line_break}{masked}"}


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("before", "after", "label"),
    [
        ("DB_SECRET='", "'", "<masked-secret>"),
        ("kubectl create --from-literal=app_secret='", "' -n app", "<masked-secret>"),
        ("api_key: '", "'", "<masked-api-key>"),
        ("{'token': '", "', 'n': 1}", "<masked-token>"),
    ],
)
@pytest.mark.parametrize(
    "document", [{"user": "app", "pin": _VALUE}, [_VALUE, _VALUE], {"pin": _VALUE, "n": 5}]
)
def test_a_secret_that_is_a_json_document_is_masked_whole(
    before: str, after: str, label: str, document: object, syntax: str
) -> None:
    """A quote mark and a comma inside the value are not the end of an outer JSON string."""
    for value in (json.dumps(document), json.dumps(document, separators=(",", ":"))):
        assert redact_text(f"{before}{value}{after}", syntax=syntax) == f"{before}{label}{after}"


@pytest.mark.parametrize("start", [",5", "],3", "}, ", "+"])
def test_a_password_that_starts_like_the_end_of_a_json_string_is_masked(start: str) -> None:
    """After a key in `"`, a mark can only open a value."""
    text = json.dumps({"password": start + _VALUE, "n": 1})

    assert json.loads(redact_text(text)) == {"password": "<masked-password>", "n": 1}


@pytest.mark.parametrize(
    ("text", "syntax"),
    [
        ('payload={"q":"api_token="} status=ok msg="done"', "data"),
        ('{"q": ["api_token="], "note": "it stays"}', "data"),
        ('url = "client_secret="+clientSecret+"&code="+code', "javascript"),
        ('url = "client_secret="+clientSecret;', "javascript"),
        ("D:\\work\\tsk-0142-fix-login-timeout-bug", "data"),
        ("C:\\repo\\tsk-login-page-redesign-v2\\src", "data"),
    ],
)
def test_text_after_an_empty_value_and_a_windows_path_stay(text: str, syntax: str) -> None:
    """The end of a string, a joined name and the folder `tsk-...` hold no credential."""
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize("name", ["token", "access_token", "password", "db_password"])
@pytest.mark.parametrize("items", [[1735000000, "user"], [-1.5e3, True, "x"], [None, False, "x"]])
@pytest.mark.parametrize("space", ["", " "])
def test_a_json_string_that_ends_with_a_name_leaves_the_next_items_alone(
    name: str, items: list[object], space: str
) -> None:
    """The mark that ends the string opens no value, also before a number, `true` or `null`."""
    first, *others = map(json.dumps, items)
    text = f'["{name}=",{first}{space},{",".join(others)}]'

    assert redact_text(text) == text


@pytest.mark.parametrize("start", [",5", ",true", ",null-"])
def test_a_value_that_starts_like_a_json_item_is_masked(start: str) -> None:
    """A comma and a digit are the start of a password when no JSON item ends there."""
    assert redact_text(f'DB_PASSWORD="{start}{_VALUE}"') == 'DB_PASSWORD="<masked-password>"'


# A line with a credential, as a file of settings or a diff writes it.
_NEXT_LINES = [
    "DB_PASSWORD={}",
    "db_password: {}",
    "db_password = {}",
    "+DB_PASSWORD={}",
    "db[0].password={}",
    "SPRING_DATASOURCE_HIKARI_CONNECTION_POOL_PASSWORD={}",
]


@pytest.mark.parametrize(
    "before",
    [
        "VAULT_TOKEN=$(vault-login)",
        "api_token = var.token",
        "API_KEY=${API_KEY:?missing}",
        "API_KEY=get_key(x)",
        "vault_token: $(vault-login)",
    ],
)
@pytest.mark.parametrize("line", _NEXT_LINES)
@pytest.mark.parametrize("depth", [1, 2, 3, 4])
def test_a_reference_on_the_line_before_hides_no_credential_in_a_json_string(
    before: str, line: str, depth: int
) -> None:
    """In JSON text, a bare value ends at the escape of a line break with a name after it."""

    def document(value: str) -> str:
        text = f"{before}\n{line.format(value)}\nstatus=ok"
        for _ in range(depth):
            text = json.dumps({"env": text})
        return text

    assert redact_text(document(_VALUE)) == document("<masked-password>")


@pytest.mark.parametrize(
    ("before", "masked"),
    [
        ("api_token = {}", "api_token = <masked-token>"),
        ("DB_PASSWORD={}", "DB_PASSWORD=<masked-password>"),
        ("password = {}", "password=<masked-password>"),
        ("token={}", "token=<masked-token>"),
    ],
)
@pytest.mark.parametrize("line", _NEXT_LINES)
def test_each_line_of_a_json_string_keeps_its_name_and_loses_its_credential(
    before: str, masked: str, line: str
) -> None:
    """A value does not take the next line, also in the rules for `password` and `token` alone."""
    text = json.dumps({"env": f"{before.format(_VALUE)}\n{line.format(_VALUE)}\nstatus=ok"})
    want = f"{masked}\n{line.format('<masked-password>')}\nstatus=ok"

    assert json.loads(redact_text(text)) == {"env": want}


# A line whose credential has a space and no separator after its name.
_NEXT_LINES_WITH_NO_SEPARATOR = [
    "Bearer {}",
    "bearer {}",
    "Basic {}",
    "--password {}",
    "--db-password {}",
    "--token {}",
    "token {}",
    "secret {}",
    "api_key {}",
]


@pytest.mark.parametrize(
    "before",
    ["token=abc", "DB_PASSWORD=$(get-it)", "password = {}", "api_token: {}", "API_KEY=get_key(x)"],
)
@pytest.mark.parametrize("line", _NEXT_LINES_WITH_NO_SEPARATOR)
@pytest.mark.parametrize("depth", [0, 1, 2, 3])
def test_a_credential_with_no_separator_is_masked_on_the_line_after_another_one(
    before: str, line: str, depth: int
) -> None:
    """The value before the line break does not take the name of the next credential (#11817)."""
    value = base64.b64encode(b"ada:Zq7xT4mWb9Lk2Rv8").decode()
    text = f"{before.format(_VALUE)}\n{line.format(value)}\nstatus=ok"
    for _ in range(depth):
        text = json.dumps({"msg": text})

    masked = redact_text(text)
    inner = masked
    for _ in range(depth):
        inner = json.loads(inner)["msg"]

    name = line.removesuffix("{}")
    second = inner.split("\n")[1]
    assert (
        value in masked,
        second.startswith(f"{name}<masked-"),
        inner.endswith("\nstatus=ok"),
    ) == (
        False,
        True,
        True,
    )


@pytest.mark.parametrize(
    ("line", "masked"),
    [
        ("secret DB_PASSWORD={}", "secret <masked-token>PASSWORD=<masked-password>"),
        ('token spring.redis.password: "{}"', "token <masked-token>password=<masked-password>"),
        ("secret prod1_dbPw={}", "secret <masked-token>Pw=<masked-password>"),
        ("Bearer Prod1DatabasePassword={}", "Bearer <masked-token>Password=<masked-password>"),
        ("Bearer app1.secret={}", "Bearer <masked-token>secret=<masked-secret>"),
        ("secret --password {}", "secret --password <masked-token>"),
        ("secret PRIVATE_KEY={}", "secret PRIVATE_KEY=<masked-api-key>"),
        ("token db-password {}", "token db-password <masked-token>"),
        ("secret --DB-PASSWORD {}", "secret <masked-token>PASSWORD <masked-token>"),
        ("Bearer App1.Password {}", "Bearer <masked-token>Password <masked-token>"),
        (
            "token --db2-token --a.secret {}",
            "token <masked-token>token <masked-token>secret <masked-token>",
        ),
    ],
)
def test_the_value_after_two_credential_names_is_masked(line: str, masked: str) -> None:
    """The second name is no value of the first one (#11894). A second run changes nothing."""
    result = redact_text(line.format(_VALUE))

    assert (result, redact_text(result)) == (masked, masked)


@pytest.mark.parametrize(
    "line",
    [
        "secret DB_PASSWORD={}",
        'secret service.account.key1.secret="{}"',
        "secret prod1_dbPw={}",
        'secret DB_PASSWORD\\": \\"{}\\"',
        "Bearer --password {}",
        "secret --postgres-admin-password {}",
        "token spring.datasource.password {}",
        "Bearer Prod-1-Token {}",
        'secret app1.password\t{} \\"',
        'token app1.token --db2-password\t{} \\"',
        'secret app1.password\t=\t{} \\"',
    ],
)
@pytest.mark.parametrize("before", ["", "token=abcdefghijkl\n"])
@pytest.mark.parametrize("depth", [1, 2, 3])
def test_the_value_after_two_credential_names_is_masked_in_json_text(
    before: str, line: str, depth: int
) -> None:
    """The name counts with each number of backslashes before its quote mark (#11894)."""
    text = before + line.format(_VALUE)
    for _ in range(depth):
        text = json.dumps({"msg": text})

    masked = redact_text(text)

    assert (_VALUE in masked, redact_text(masked) == masked) == (False, True)


@pytest.mark.parametrize(
    ("line", "masked"),
    [
        # A Base64 token can end in `Pw==`, so `==` is no separator.
        ("token Zq7xT4mWb9Pw== is old", "token <masked-token> is old"),
        ("token Zq7xT4mWb9Pw: old", "token <masked-token>Pw: old"),
        ("password Hunt3rSecret: denied", "password <masked-token>Secret: denied"),
        ("Bearer Zq7xT4mWpassword: bad", "Bearer <masked-token>password: bad"),
        ("password zqxwv-Secret done", "password <masked-token> done"),
        ("password zqxwv7Secret authentication", "password <masked-token> authentication"),
    ],
)
def test_a_token_that_ends_in_a_credential_word_is_masked(line: str, masked: str) -> None:
    """The text before the word stays hidden at each length (#11894)."""
    assert redact_text(line) == masked


@pytest.mark.parametrize("rest", ["nBearers {}", "nmytoken {}", "nsecretary {}", "nBearer{}"])
def test_a_value_with_a_backslash_does_not_end_before_a_word_that_is_no_name(rest: str) -> None:
    """A value ends before the whole word of a credential only (#11817)."""
    text = json.dumps({"msg": f"password={_VALUE}"})[:-2] + "\\" + rest.format("x y") + '"}'

    assert redact_text(text).startswith('{"msg": "password=<masked-password> ')


def test_a_quoted_password_that_looks_like_two_lines_is_masked_whole() -> None:
    """Quote marks show where the value ends."""
    text = f"password='{_VALUE}\\nname={_VALUE}' x"

    assert redact_text(text) == "password=<masked-password> x"


@pytest.mark.parametrize("depth", [1, 2, 3, 4])
@pytest.mark.parametrize(
    ("name", "mask"),
    [
        ("DB_PASSWORD", "<masked-password>"),
        ("password", "<masked-password>"),
        ("token", "<masked-token>"),
    ],
)
def test_the_quote_mark_after_a_bare_value_stays_at_each_depth_of_json(
    name: str, mask: str, depth: int
) -> None:
    """Each document inside a string stays valid, so the mask takes no backslash of the mark."""

    def document(value: str) -> str:
        text = f'export "{name}={value}" now'
        for _ in range(depth):
            text = json.dumps({"log": text, "n": 1})
        return text

    assert redact_text(document(_VALUE)) == document(mask)


@pytest.mark.parametrize(
    "text",
    [
        '{"db_password:": null, "user": "ada"}',
        '{"Password:": 1234567890, "x": 1}',
        '{"db_password=":1234567890,"x":1}',
        '{"password:":1234567890,"x":1}',
        '{"token=":1234567890,"x":1}',
        '{"db_password:":"it stays","x":1}',
        json.dumps({"y": "env:\n  secret: devops-cli\n  key: x"}),
    ],
)
def test_a_json_key_with_a_separator_and_an_indented_line_stay(text: str) -> None:
    """The mark that ends a key opens no value, and a line of a manifest keeps its line break."""
    assert redact_text(text) == text


@pytest.mark.parametrize("name", ["password", "token", "db_password", "client_secret", "api_key"])
@pytest.mark.parametrize("mark", ["'", '"'])
@pytest.mark.parametrize("start", [":", ":[", ":{", ":5", ":true"])
@pytest.mark.parametrize("end", ["", " next", "\nstatus=ok", "'", '"'])
def test_a_quoted_value_that_starts_with_a_colon_is_masked(
    name: str, mark: str, start: str, end: str
) -> None:
    """A log can cut the closing mark, and the mark of a JSON key has a whole item after it."""
    masked = redact_text(f"{name}={mark}{start}{_VALUE}{end}")

    assert _VALUE not in masked
    assert masked.startswith(name)
    assert masked.endswith(end.strip("'\""))


@pytest.mark.parametrize("name", ["password", "passwd", "token", "auth_token", "db_password"])
@pytest.mark.parametrize("space", [" ", ", ", "; ", "}", "]", '\\"'])
@pytest.mark.parametrize("depth", [0, 1])
def test_a_closed_value_that_starts_with_a_colon_is_masked_whole(
    name: str, space: str, depth: int
) -> None:
    """The value ends at its closing mark, and not at a space or a comma in it."""
    text = f'{name}=":{_VALUE}{space}{_VALUE}" next'
    for _ in range(depth):
        text = json.dumps({"log": text, "n": 1})

    masked = redact_text(text)

    assert _VALUE not in masked
    assert " next" in masked


@pytest.mark.parametrize("name", ["password", "token", "db_password"])
@pytest.mark.parametrize("start", [":}", ":]", ":}]"])
def test_a_closing_bracket_alone_is_no_json_item(name: str, start: str) -> None:
    """A JSON key has an item after its colon, so a mark with no item after it opens a value."""
    assert _VALUE not in redact_text(f'{name}="{start}{_VALUE}')


@pytest.mark.parametrize("name", ["password", "token", "db_password", "client_secret"])
@pytest.mark.parametrize(
    "item",
    [1735000000, -1.5e-9, [[1735000000, "x"]], [[[[[[[[]]]]]]]], [[[[[[[["x"]]]]]]]], {}, None],
)
@pytest.mark.parametrize("separators", [(",", ":"), (", ", ": ")])
@pytest.mark.parametrize("depth", [0, 1, 2, 3])
def test_a_json_key_that_ends_with_a_separator_leaves_its_item_alone(
    name: str, item: object, separators: tuple[str, str], depth: int
) -> None:
    """The mark after the separator ends the key, so the item after it is no value of the name."""
    text = json.dumps({"a": [[[[[[{f"{name}=": item}]]]]]], "n": 1}, separators=separators)
    for _ in range(depth):
        text = json.dumps({"log": text, "n": 1}, separators=separators)

    assert redact_text(text) == text


# The first part of a value, with the length and the characters that the rule of each name reads.
_READ_BY_NAME = {
    "password": "Winter2024",
    "auth_token": "Winter2024",
    "client_secret": "Wq7Zt4Lm9Xc2Vb6Np1Rs",
    "aws_secret_access_key": "Wq7Zt4Lm9Xc2Vb6Np1Rs" * 2,
    "api_key": "Wq7Zt4Lm9Xc2Vb6Np1Rs",
}


@pytest.mark.parametrize("name", _READ_BY_NAME)
@pytest.mark.parametrize("mark", ["'", '"'])
def test_a_value_in_quote_marks_is_masked_to_its_closing_mark(name: str, mark: str) -> None:
    """The mark ends the value, and no character inside the marks does."""
    other = {"'": '" ', '"': "' "}[mark]
    parts = [" ", ", ", "; ", "+", "/", "=", "#", "}", "](", ": ", "<", "\\\\", other]
    first = _READ_BY_NAME[name]

    for part, syntax in itertools.product(parts, ("data", "code")):
        text = f"run {name}={mark}{first}{part}{_VALUE}{mark} next\nstatus=ok"
        masked = redact_text(text, syntax=syntax)

        assert first not in masked, text
        assert _VALUE not in masked, text
        assert masked.startswith("run "), text
        assert masked.endswith(" next\nstatus=ok"), text


@pytest.mark.parametrize("name", ["password", "auth_token", "client_secret", "api_key"])
@pytest.mark.parametrize("apostrophe", ["''", "'\\''"])
def test_an_apostrophe_of_yaml_or_of_a_shell_ends_no_value(name: str, apostrophe: str) -> None:
    """YAML writes an apostrophe as two of them, and a shell closes and opens the string again."""
    masked = redact_text(f"{name}='{_READ_BY_NAME[name]}{apostrophe}s {_VALUE}' next")

    assert _VALUE not in masked
    assert masked.endswith(" next")


@pytest.mark.parametrize("name", ["client_secret", "aws_secret_access_key", "api_key"])
def test_a_value_with_no_quote_marks_is_masked_to_its_end(name: str) -> None:
    """The alphabet of a format does not end a value. White space and a closing mark do."""
    texts = (
        "{} next",
        "`{}`.",
        "call({}), next",
        "https://x.example.com/?{}&page=2",
        "https://x.example.com/?{}&amp;page[a]=2",
        "https://x.example.com/?{}\\u0026page=2",
        "{}\\n",
    )
    parts = ("+", "/", "=", "~", "#", "$", "%2B", "*", "!", "@", ":", "?")

    for text, separator, part in itertools.product(texts, ("=", ": "), parts):
        line = text.format(f"{name}{separator}{_READ_BY_NAME[name]}{part}{_VALUE}")
        masked = redact_text(line)

        assert _VALUE not in masked, line
        assert masked.endswith(text.split("{}")[1]), line


@pytest.mark.parametrize("name", list(_READ_BY_NAME)[:4])
def test_a_value_with_no_closing_mark_ends_in_its_json_string(name: str) -> None:
    """An apostrophe in a later member does not close the value, so each document stays valid."""
    later = f"it's {_VALUE}"

    cut = f"{name}='{_READ_BY_NAME[name]} cut"
    documents = (
        [cut, later],
        [cut, 5, later],
        [[{"q": cut}], later],
        [{"q": [cut]}, None, later],
        [later, [cut]],
    )

    for document, indent, depth in itertools.product(documents, (None, 2, "\t"), range(4)):
        text = json.dumps(document, indent=indent)
        for _ in range(depth):
            text = json.dumps({"log": text, "b": later}, indent=indent)

        masked = json.loads(redact_text(text))
        for _ in range(depth):
            assert masked["b"] == later, text
            masked = json.loads(masked["log"])

        assert _READ_BY_NAME[name] not in str(masked), text
        assert later in masked, text


def test_the_mark_of_the_json_string_after_an_open_api_key_stays() -> None:
    """The other mark ends the JSON string, and the document stays valid."""
    text = json.dumps({"q": "api_key='Wq7Zt4Lm9Xc2Vb6Np1Rs"})

    assert redact_text(text) == '{"q": "api_key=<masked-api-key>"}'


@pytest.mark.parametrize("separator", ["=", ": "])
@pytest.mark.parametrize("between", ["<br>", "</td><td>", "|", "/", "&", "+"])
def test_the_whole_name_of_the_next_credential_stays(between: str, separator: str) -> None:
    """The mask takes no part of the next name, because its rule reads the whole name."""
    names = ("client_secret", "access_token", "refresh_token", "api_key")
    text = between.join(f"{name}{separator}Wq7Zt4Lm9Xc2Vb6Np1Rs{name[0]}" for name in names)
    words = f"api_key{separator}Wq7Zt4Lm9Xc2Vb6Np1Rs{between}access_token{separator}"

    assert "Wq7Zt4" not in redact_text(text)
    assert "horse" not in redact_text(f"{words}correct_horse_battery_staple next")


@pytest.mark.parametrize("between", ["][", "|", " ", "/", "<br>", "&"])
def test_the_next_credential_with_no_name_is_masked(between: str) -> None:
    """The word before a value, such as `Basic`, stays for the rule that reads it."""
    first = f"client_secret=Wq7Zt4Lm9Xc2Vb6Np1Rs{between}"
    key = "-----BEGIN " + f"PRIVATE KEY-----\n{_VALUE}\n-----END " + "PRIVATE KEY-----"

    assert _BASIC_PAIR not in redact_text(f"{first}auth=Basic {_BASIC_PAIR}")
    assert _VALUE not in redact_text(f"{first}Bearer {_VALUE}")
    assert _VALUE not in redact_text(f"{first}tls={key}")


def test_a_bare_value_with_a_credential_word_at_its_end_is_masked_whole() -> None:
    """The mark after the value ends a JSON key, and no other credential starts there."""
    assert redact_text('{"password=mysecretpassword": 1}') == '{"password=<masked-password>": 1}'


def test_the_text_after_a_json_document_with_an_open_value_stays() -> None:
    """The closing bracket and a space end the document, so an apostrophe after it closes nothing."""
    text = json.dumps({"q": f"password='{_VALUE} cut"}) + " it's here"

    assert redact_text(text) == text.replace(f"'{_VALUE}", "<masked-password>")


def test_an_index_of_a_program_stays_after_a_credential_name() -> None:
    """In code syntax, an expression with an index is no value."""
    text = "client_secret = config.clients.production[0].secret"

    assert redact_text(text, syntax="code").endswith("[0].secret")


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "rest"),
    [
        ("client_secret=get_client_secret_from_vault(path)", "(path)"),
        ("api_key = settings.provider.credentials.get(name)", "get(name)"),
    ],
)
def test_the_arguments_of_a_call_stay_after_a_credential_name(
    text: str, rest: str, syntax: str
) -> None:
    """A call is no value, so the mask does not grow over it."""
    assert redact_text(text, syntax=syntax).endswith(rest)


@pytest.mark.parametrize(
    "token",
    [
        "Wq7Zt4Lm9Xc2+Vb6Np1Rs/Kx83Jd52Qv==",
        "Wq7+Zt4Lm9Xc2Vb6/Np1RsKx83Jd52Qv",
        "Wq/7+Zt4Lm9Xc2Vb6=",
        "WqZtLmXc+VbNpRsKxJd/QvTb",
        "WqZtLmXcVbNp/RsKxJdQvTb==",
        "Wq7Zt4Lm9Xc2\\/Vb6Np1Rs\\/Kx83",
        "Wq7\\u002BZt4Lm9Xc2Vb6\\/Np1Rs=",
        "sha256~Wq7Zt4Lm9Xc2Vb6Np1Rs-Kx83Jd52Qv_a",
        "17|Wq7Zt4Lm9Xc2Vb6Np1RsKx83Jd52Qv",
    ],
)
def test_a_bearer_token_is_masked_whole(token: str) -> None:
    """RFC 6750 allows `-._~+/` and `=` at the end. Laravel writes a number and `|` before it."""

    def document(word: str, value: str, depth: int) -> str:
        text = f"started\nAuthorization: {word} {value}"
        for _ in range(depth):
            text = json.dumps({"log": text, "n": 1})
        return text

    for word, depth in itertools.product(("Bearer", "bearer", "BEARER"), range(3)):
        masked = redact_text(document(word, token, depth))

        assert masked == document(word, "<masked-token>", depth)


@pytest.mark.parametrize(
    "text",
    [
        "a bearer authentication/authorization header",
        "Bearer OAuth2/OIDC",
        "Bearer docs/authentication.md",
        "Bearer RFC-6750/SECTION-2.1",
        '{"msg": "uses bearer OAuth2\\nauthentication"}',
        "bearer tokens/API-keys-and-passwords",
    ],
)
def test_words_after_bearer_stay(text: str) -> None:
    """Words and a path hold no `+`, `~` or `=`, and a short text can hold a digit."""
    assert redact_text(text) == text


@pytest.mark.parametrize("word", ["token", "secret", "password"])
def test_a_value_after_a_space_is_masked_whole(word: str) -> None:
    """The first part of the value has the shape of a token, so the rest of it belongs to it."""
    assert redact_text(f"the {word} Wq7Zt4Lm9Xc2+Vb6/Np1== is old") == (
        f"the {word} <masked-token> is old"
    )


@pytest.mark.parametrize(
    "first",
    [
        "password='Winter2024 cut, ",
        "password='Winter2024\\n",
        "password=Winter2024&",
        "token=Winter2024&",
        'client_secret="Wq7Zt4Lm9Xc2Vb6Np1Rs cut, ',
        "api_key=Wq7Zt4Lm9Xc2Vb6Np1Rs/",
        "Bearer Wq7Zt4Lm9Xc2+Vb6Np1Rs/",
        "token Wq7Zt4Lm9Xc2+Vb6Np1Rs/",
    ],
)
def test_the_next_credential_is_masked_after_an_open_value(first: str) -> None:
    """The mask of the first value takes neither the name nor the opening mark of the second."""
    names = ("token", "DB_PASSWORD", "app_secret", "signing_key")
    values = ("{}='{}'", '{}="{} x"', "{} := '{} x'", '{} = ["{} x"]', "{}=b'{} x'", "{}={}")

    for name, value in itertools.product(names, values):
        text = first + value.format(name, _VALUE)
        masked = redact_text(text)

        assert not re.search(f"Wq7Zt4|Winter2024|{_VALUE}", masked), text


@pytest.mark.parametrize(
    "unit",
    [
        "password='{} x ",
        "password='{}''",
        "password='{}\\",
        'client_secret="{} ',
        "client_secret='{}\" ",
        "api_key={}+",
        "Bearer {}+",
    ],
)
def test_a_long_line_of_open_values_is_masked(unit: str) -> None:
    """The mark that opens the next value closes no value, so each value is masked.

    The time grows with the length of the text. With a faster growth, this test hangs.
    """
    text = unit.format("Wq7Zt4Lm9Xc2Vb6Np1Rs")

    masked = redact_text(text * (400_000 // len(text)))

    assert masked.count("Wq7Zt4Lm9Xc2Vb6Np1Rs") == 0


@pytest.mark.parametrize("value", ["C:\\Temp\\New:" + _VALUE, "Zq7\\Tx9=" + _VALUE])
@pytest.mark.parametrize("name", ["password", "DB_PASSWORD"])
def test_a_backslash_before_a_capital_letter_ends_no_value(name: str, value: str) -> None:
    """JSON writes the escape of a line break in lower case only."""
    assert redact_text(f"{name}={value}") == f"{name}=<masked-password>"


_PASSWORD_URL = "http://user:" + _VALUE + "@{}"
_MASKED_URL = "http://<masked-user>:<masked-password>@{}"


@pytest.mark.parametrize("separators", [(",", ":"), (", ", ": ")])
@pytest.mark.parametrize("depth", [0, 1, 2])
@pytest.mark.parametrize("before", ["", "--url=", "GET "])
@pytest.mark.parametrize(
    "host",
    ["example.com:11434", "example.com", "[2001:db8::1]:8080", "[2001:db8::1]", "example.com/x"],
)
def test_a_url_with_a_password_in_a_json_list_keeps_the_document(
    host: str, before: str, depth: int, separators: tuple[str, str]
) -> None:
    """The mark that ends the string ends the URL, so each item after it stays (#11350)."""

    def document(url: str) -> str:
        text = json.dumps({"urls": ["x", before + url], "n": 1}, separators=separators)
        for _ in range(depth):
            text = json.dumps({"log": text + "\n", "n": 1}, separators=separators)
        return text

    assert redact_text(document(_PASSWORD_URL.format(host))) == document(_MASKED_URL.format(host))


def test_a_url_in_a_list_of_python_keeps_the_code() -> None:
    """The rule for a URL is the same in code syntax, and `'` ends a string too."""
    text = "connect(urls=['{}'], retries=3)"

    assert redact_text(text.format(_PASSWORD_URL.format("db:5432")), syntax="python") == (
        text.format(_MASKED_URL.format("db:5432"))
    )


@pytest.mark.parametrize("before", ["", '["', "['", '\\"'])
@pytest.mark.parametrize(
    "middle",
    ['"', "'", '"]', "']", '"],', '",', '":', '\\"]', "]", "[", '"@', "@", "/", '","n":["', '"/@"'],
)
@pytest.mark.parametrize("after", ["", '"', '"],"n":1}', '\\"]}\\n"'])
def test_a_quote_mark_in_the_password_of_a_url_shows_no_part_of_it(
    before: str, middle: str, after: str
) -> None:
    """The text before the last `@` is never read as the end of the string with the URL."""
    url = f"http://user:{_VALUE}{middle}{_VALUE}@example.com:11434"

    assert _VALUE not in redact_text(before + url + after)


@pytest.mark.parametrize("url", ["http://example.com:11434", _PASSWORD_URL.format("example.com")])
@pytest.mark.parametrize(
    "dsn",
    [
        f"ada:{_VALUE}@tcp(db.example.com:3306)/x",
        f"ada:{_VALUE}@example.com",
        f'ada:x@y"],{_VALUE}',
    ],
)
def test_a_password_with_no_scheme_after_a_url_stays_masked(dsn: str, url: str) -> None:
    """Compact JSON has no white space between two items, so the text up to the last `@` can hold
    the password of a second item."""
    text = json.dumps({"urls": [url], "dsn": dsn}, separators=(",", ":"))

    assert _VALUE not in redact_text(text)


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize("depth", [0, 1, 2])
@pytest.mark.parametrize("name", ["password", "db_password", "clientSecret", "token", "api-key"])
def test_a_named_value_that_no_rule_masks_stays_hidden_after_a_url(
    name: str, depth: int, syntax: str
) -> None:
    """The mask of the URL hid a value of fewer than 8 characters in the text after it."""
    text = json.dumps(
        {"urls": [_PASSWORD_URL.format("db")], name: "hunter2"}, separators=(",", ":")
    )
    for _ in range(depth):
        text = json.dumps({"log": text, "n": 1}, separators=(",", ":"))

    assert "hunter2" not in redact_text(text, syntax=syntax)


def test_the_name_of_a_credential_after_a_url_stays_with_its_value() -> None:
    """The mask of the URL took the name, and then no rule read the value after the space."""
    text = json.dumps(["{}", "db_password: {}"], separators=(",", ":"))

    assert redact_text(text.format(_PASSWORD_URL.format("db:6379"), _VALUE)) == (
        text.format(_MASKED_URL.format("db:6379"), "<masked-password>")
    )


def test_a_url_before_masked_and_empty_values_keeps_the_document() -> None:
    """A mask, `null` and an empty string hide nothing, so the document stays whole."""

    def document(url: str, password: str) -> str:
        values = {"password": password, "token": None, "api_key": "", "secret": [password]}
        return json.dumps({"urls": [url], **values, "n": 1}, separators=(",", ":"))

    assert redact_text(document(_PASSWORD_URL.format("db:6379"), _VALUE)) == (
        document(_MASKED_URL.format("db:6379"), "<masked-password>").replace(
            '["<masked-password>"]', '["<masked-secret>"]'
        )
    )


@pytest.mark.parametrize("middle", ['@"]', "@']", '@x"'])
def test_a_password_that_a_log_cuts_after_a_quote_mark_stays_masked(middle: str) -> None:
    """The host has no quote mark, so the text after this `@` is no host."""
    assert _VALUE not in redact_text(f"http://user:[{middle}{_VALUE}',")


@pytest.mark.parametrize("name", ["api_key", "api-key", "access_token", "bearer_token"])
@pytest.mark.parametrize("separator", ["=", ": "])
@pytest.mark.parametrize("value", ["a1B2c3D4" * 3, "correct-horse-battery", "unexpectedvalues"])
def test_the_mark_that_ends_a_json_string_stays_after_an_api_key(
    value: str, separator: str, name: str
) -> None:
    """A log can cut a value in `'` at the end of the JSON string that holds it (#11397)."""
    text = json.dumps({"x": f"{name}{separator}'{value}", "n": 1})

    assert json.loads(redact_text(text)) == {"x": "api_key=<masked-api-key>", "n": 1}


@pytest.mark.parametrize(("mark", "other"), [("'", '"'), ('"', "'")])
def test_a_quote_mark_after_an_api_key_goes_only_with_the_mark_that_opened_the_value(
    mark: str, other: str
) -> None:
    """A mark of the other kind ends something else."""
    assert (
        redact_text(f"api_key={mark}{_VALUE}{mark} next"),
        redact_text(f"api_key={mark}{_VALUE}{other} next"),
    ) == ("api_key=<masked-api-key> next", f"api_key=<masked-api-key>{other} next")


def test_a_gcp_key_after_a_line_break_in_a_json_string_is_masked() -> None:
    """The `n` of the escape is no letter of the word after it."""
    text = json.dumps({"log": "started\ngcp_abcdefghij0123456789XY"})

    assert json.loads(redact_text(text)) == {"log": "started\n<masked-gcp-service-account>"}


@pytest.mark.parametrize("mark", ["'", '"', "\\'", '\\"'])
def test_a_long_line_of_credentials_is_masked_whole(mark: str) -> None:
    """The time grows with the length of the text. With a faster growth, this test hangs.

    `sanitize_diff_output` accepts a text of this length.
    """
    unit = f"{mark}db_password{mark}: {mark}{{}}{mark}, "
    count = 400_000 // len(unit)

    assert redact_text(unit.format("hunter2hunter2") * count) == (
        unit.format("<masked-password>") * count
    )


def test_a_hexadecimal_key_after_a_tab_in_a_json_string_is_masked() -> None:
    """Only short words with hyphens are read as a folder."""
    text = json.dumps({"log": "key\t" + "sk-" + "0a1b2c3d" * 4})

    assert json.loads(redact_text(text)) == {"log": "key\t<masked-openai-key>"}


@pytest.mark.parametrize("line", ["db_password: {}", 'x "api_key": "{}",', "client_secret = '{}'"])
@pytest.mark.parametrize(
    "mask",
    ["***REDACTED***", "[REDACTED]", "[REDACTED_SECRET]", "<redacted>", "(masked)", "********"],
)
def test_the_mask_of_another_tool_stays(line: str, mask: str) -> None:
    """A reader sees which tool masked the value, as in the output of `devops config unset`."""
    assert redact_text(line.format(mask)) == line.format(mask)


@pytest.mark.parametrize("value", ["hidden_treasure", "REDACTED7kP2mN9v", "masked-ball-1987"])
def test_a_password_that_starts_with_the_word_of_a_mask_is_masked(value: str) -> None:
    """Only the whole mask stays."""
    assert redact_text(f"DB_PASSWORD={value}") == "DB_PASSWORD=<masked-password>"


@pytest.mark.parametrize("length", [24, 25, 26])
def test_a_token_as_the_user_name_of_basic_authentication_is_masked(length: int) -> None:
    """`curl -u <token>:` sends an empty password. The colon can be in the last group of 4."""
    pair = base64.b64encode(f"{(_VALUE * 2)[:length]}:".encode()).decode()

    assert redact_text(f"Authorization: Basic {pair}") == (
        "Authorization: Basic <masked-basic-credentials>"
    )


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("before", "secret", "after", "label"),
    [
        pytest.param(
            "Authorization: Basic ", _BASIC_PAIR, "", "<masked-basic-credentials>", id="basic"
        ),
        pytest.param(
            "{'authorization': 'Basic ",
            _BASIC_PAIR,
            "'}",
            "<masked-basic-credentials>",
            id="basic-in-a-header-dict",
        ),
        pytest.param(
            "Authorization: Basic ",
            _BASIC_PAIR[:-3],
            "",
            "<masked-basic-credentials>",
            id="basic-that-a-log-cut",
        ),
        pytest.param(
            "bot ",
            "xo" + "xb-123456789012-123456789012-" + _VALUE + "abcdef",
            " joined",
            "<masked-slack-token>",
            id="slack-bot",
        ),
        pytest.param(
            "app ",
            "xa" + "pp-1-A0123456789-1234567890123-" + "0a1b2c3d" * 8,
            " joined",
            "<masked-slack-token>",
            id="slack-app",
        ),
        pytest.param(
            "maps?key=",
            "AI" + "za" + "SyA1234567890abcdefghijklmnopqrstuv",
            "&q=1",
            "<masked-google-api-key>",
            id="google",
        ),
        pytest.param(
            "publish ",
            "np" + "m_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
            " failed",
            "<masked-npm-token>",
            id="npm",
        ),
        pytest.param(
            "login ",
            "gl" + "sa_" + (_VALUE + _VALUE)[:32] + "_1a2b3c4d",
            " failed",
            "<masked-grafana-token>",
            id="grafana-service-account",
        ),
        pytest.param(
            "login ",
            "gl" + "c_" + _VALUE + _VALUE + "==",
            " failed",
            "<masked-grafana-token>",
            id="grafana-cloud",
        ),
    ],
)
def test_the_credential_format_of_a_service_is_masked_without_a_name(
    before: str, secret: str, after: str, label: str, syntax: str
) -> None:
    """The formats come from the rules of gitleaks 8.30.1."""
    assert redact_text(f"{before}{secret}{after}", syntax=syntax) == f"{before}{label}{after}"


@pytest.mark.parametrize(
    "text",
    [
        "npm_config_registry=https://registry.example.com",
        "the xoxo-the-happy-team and the glc_name",
        "pod nginxapp-1-7d9f8c6b5-abcde",
        "AIza is the prefix of a key",
    ],
)
def test_a_short_word_with_the_prefix_of_a_service_stays(text: str) -> None:
    """A prefix alone is not a credential."""
    assert redact_text(text) == text


# =============================================================================
# The names `passwords` and `pw`, and the values of a list
# =============================================================================


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (f'{{"pw":"{_VALUE}"}}', '{"pw":"<masked-password>"}'),
        (f'{{"a":"b","pw":["{_VALUE}"]}}', '{"a":"b","pw":["<masked-password>"]}'),
        (f"DB_PW={_VALUE} psql", "DB_PW=<masked-password> psql"),
        (f"smtp-pw: {_VALUE}", "smtp-pw: <masked-password>"),
        (f"dbPw: {_VALUE}", "dbPw: <masked-password>"),
        (f"olcRootPW: {_VALUE}", "olcRootPW: <masked-password>"),
        (f'{{"log": "x\\npw={_VALUE}"}}', '{"log": "x\\npw=<masked-password>"}'),
        (f"passwords={_VALUE}", "passwords=<masked-password>"),
        (f'DB_PASSWORDS="{_VALUE} x"', 'DB_PASSWORDS="<masked-password>"'),
        ('{"passwords": 1234567890}', '{"passwords": "<masked-password>"}'),
    ],
)
def test_the_value_of_passwords_and_pw_is_masked(text: str, masked: str, syntax: str) -> None:
    """The plural and the short form name a credential, as `password` does (#11540)."""
    assert redact_text(text, syntax=syntax) == masked


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize(
    "text",
    [
        "max_tokens: 4096",
        '{"tokens": 1200}',
        '{"prompt_tokens": 12345678, "total_tokens": "12345678"}',
        "input_tokens=1_000_000",
        '{"tokens": ["Unified", "tokenizer2024"]}',
        '{"secrets": ["RELEASE_APP_PRIVATE_KEY", "NPM2024TOKEN"]}',
        'secret = ["api", "-X", "PUT", "repos/octo/repo/actions/secrets/NAME"]',
        '"llm/qdrant-api-key": ["api-key", "read-only-api-key"]',
        '{"pw":null,"passwords":["${PASSWORD}"]}',
        '{"passwords": [null, true, "", "${DB_PASSWORD}", "<your-password>", "***"]}',
        "passwords: []",
        "passwords = [values.get(key, default) for key in users]",
        # The end of a Base64 value and of a longer word is no name.
        f"sha256-{_VALUE}pw= {_VALUE}",
        "httpw: hunter2hunter2",
        "the passwords: unexpected, invented",
    ],
)
def test_a_count_a_reference_and_a_list_of_names_stay(text: str, syntax: str) -> None:
    """`tokens` counts and `secrets` names in this repository, so both are no credential names."""
    assert redact_text(text, syntax=syntax) == text


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize("depth", [0, 1])
@pytest.mark.parametrize("indent", [None, 0, 2])
@pytest.mark.parametrize("separators", [(",", ":"), (", ", ": ")])
@pytest.mark.parametrize(
    "name", ["passwords", "pw", "db_password", "PGPASSWD", "PWD", "passphrase"]
)
def test_each_password_of_a_json_list_is_masked_and_the_text_stays_json(
    name: str, separators: tuple[str, str], indent: int | None, depth: int, syntax: str
) -> None:
    """A reference and a short item stay, and the items after them are masked."""
    items = [_VALUE, f"{_VALUE}, [x] y", "${DB_REF}", "", None, f'{_VALUE}"z"\\', 9876543210]
    label = "<masked-password>"
    masked = [label, label, "${DB_REF}", "", None, label, label]
    text = json.dumps({name: items, "n": ["it stays"]}, indent=indent, separators=separators)
    if depth:
        text = json.dumps({"log": text})

    result = json.loads(redact_text(text, syntax=syntax))

    assert (json.loads(result["log"]) if depth else result) == {name: masked, "n": ["it stays"]}


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (
            f"passwords: [{_VALUE}, {_VALUE}] # next",
            "passwords: [<masked-password>, <masked-password>] # next",
        ),
        (
            f"{{'passwords': [b'{_VALUE}', b'{_VALUE}']}}",
            "{'passwords': [b'<masked-password>', b'<masked-password>']}",
        ),
        (
            f"passwords = ['{_VALUE}', 'it''s {_VALUE}'] + more",
            "passwords = ['<masked-password>', '<masked-password>'] + more",
        ),
        (
            f"'passwords' => ['{_VALUE}', '{_VALUE}']",
            "'passwords' => ['<masked-password>', '<masked-password>']",
        ),
        (
            f'{{"log": "passwords: [short, {_VALUE}", "n": 1}}',
            '{"log": "passwords: [short, <masked-password>", "n": 1}',
        ),
        # A log cut the document in the last item.
        (
            f'{{"passwords": ["{_VALUE}", "{_VALUE}',
            '{"passwords": ["<masked-password>", "<masked-password>',
        ),
        (
            f'{{"log": "{{\\"passwords\\": [\\"{_VALUE}\\", \\"{_VALUE}", "user": "ada"}}',
            '{"log": "{\\"passwords\\": [\\"<masked-password>\\", \\"<masked-password>", "user": "ada"}',
        ),
        (
            f'{{"log": "{{\'pw\': [\'{_VALUE}\', \'{_VALUE}", "note": "it\'s here, in2024now"}}',
            "{\"log\": \"{'pw': ['<masked-password>', '<masked-password>\", "
            '"note": "it\'s here, in2024now"}',
        ),
        # The end of the string of the document ends the item, so the next string stays.
        (
            f"""["{{'pw': ['{_VALUE}', '{_VALUE}", "it', in2024now, x"]""",
            """["{'pw': ['<masked-password>', '<masked-password>", "it', in2024now, x"]""",
        ),
    ],
)
def test_each_value_of_a_list_that_is_no_whole_json_is_masked(text: str, masked: str) -> None:
    """The rule reads the items and not the document, so a log and YAML get the same mask."""
    assert redact_text(text) == masked


@pytest.mark.parametrize(
    "text",
    [
        '["the password: [", "correct2024horse", "battery2024staple"]',
        "password: [one two2024three, four2024five six]",
        "connect(passwords=[one, two], database2024name, x)",
        '{"passwords": ["${DB_REF}"], "users": ["hunter2hunter2", "hunter3hunter3"]}',
        '{"passwords": ["${DB_REF}"]}, ["hunter2hunter2", "hunter3hunter3"]',
    ],
)
def test_the_text_after_a_list_stays(text: str) -> None:
    """A list ends at its bracket, and at an item with no comma before it."""
    assert redact_text(text) == text


@pytest.mark.parametrize("name", ["passwords", "pw", "DB_PASSWORDS"])
@pytest.mark.parametrize(
    ("line", "masked"),
    [
        ("{}: db_password: {}, next", "{}: db_password: <masked-password>, next"),
        ("{}: {{db_password: {}}}", "{}: {{db_password: <masked-password>}}"),
        ("{} = api_secret = {}", "{} = api_secret = <masked-secret>"),
        ("{}=db2_password={}", "{}=db2_password=<masked-password>"),
        ('{{"the {}: db_password": "{}"}}', '{{"the {}: db_password": "<masked-password>"}}'),
    ],
)
def test_the_name_of_the_next_credential_is_no_value(line: str, masked: str, name: str) -> None:
    """A mask of the name in the place of its value shows the value after it."""
    assert redact_text(line.format(name, _VALUE)) == masked.format(name)


@pytest.mark.parametrize("value", ["db_password:", "{db_password: ", "correct_secret=x1"])
def test_a_password_that_reads_as_a_name_is_masked(value: str) -> None:
    """No value stands after the separator, so the text is the password."""
    assert redact_text(f"DB_PASSWORDS={value}").startswith("DB_PASSWORDS=<masked-password>")


def test_a_list_of_names_in_code_stays() -> None:
    """The rule for one value decides for each item, so an expression of a program stays."""
    text = "passwords = [first_password, cfg.second_password, read_password(st)]"

    assert redact_text(text, syntax="python") == text


@pytest.mark.parametrize("depth", [0, 1])
@pytest.mark.parametrize("name", ["pw", "db_pw", "passwords"])
@pytest.mark.parametrize("value", ["hunter2", ["hunter2"], [_VALUE, "hunter2"]])
def test_a_short_password_in_a_list_stays_hidden_after_a_url(
    value: str | list[str], name: str, depth: int
) -> None:
    """The mask of the URL hides a value that the rule for names leaves as written."""
    text = json.dumps({"urls": [_PASSWORD_URL.format("db")], name: value}, separators=(",", ":"))
    if depth:
        text = json.dumps({"log": text}, separators=(",", ":"))

    assert "hunter2" not in redact_text(text)


def test_a_url_before_a_masked_list_keeps_the_document() -> None:
    """Each item of the list is masked, so the document stays whole."""

    def document(url: str, password: str) -> str:
        items = {"passwords": [password, password], "pw": []}
        return json.dumps({"urls": [url], **items, "n": 1}, separators=(",", ":"))

    assert redact_text(document(_PASSWORD_URL.format("db:6379"), _VALUE)) == (
        document(_MASKED_URL.format("db:6379"), "<masked-password>")
    )


@pytest.mark.parametrize("mark", ["'", '"'])
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (
            "api_key={0}{1} cut, my_secret={0}{1}{0}",
            "api_key={0}<masked-api-key>my_secret={0}<masked-secret>{0}",
        ),
        (
            "my_secret={0}{1} cut, signing_key={0}{1}{0}",
            "my_secret={0}<masked-secret>signing_key={0}<masked-api-key>{0}",
        ),
        (
            "DB_PASSWORD={0}{1} cut, my_secret={0}{1}{0}",
            "DB_PASSWORD={0}<masked-password>my_secret={0}<masked-secret>{0}",
        ),
        (
            "password={0}{1} cut, my_secret={0}{1}{0}",
            "password=<masked-password> cut, my_secret={0}<masked-secret>{0}",
        ),
        (
            "passphrase={0}one {1} {1}, my_secret => {0}{1}{0}",
            "passphrase={0}<masked-password>my_secret => {0}<masked-secret>{0}",
        ),
    ],
)
def test_the_value_after_a_cut_value_is_masked(text: str, masked: str, mark: str) -> None:
    """The mark that opens the next value closed the cut one, so the mask hid the next name (#11673)."""
    assert redact_text(text.format(mark, _VALUE)) == masked.format(mark)


@pytest.mark.parametrize(("mark", "other"), [("'", '"'), ('"', "'")])
def test_each_word_of_a_cut_value_before_a_name_in_quote_marks_is_masked(
    mark: str, other: str
) -> None:
    text = f"api_key={mark}{_VALUE} {_VALUE}, {other}pw{other}: {mark}{_VALUE}{mark}"

    assert _VALUE not in redact_text(text)


@pytest.mark.parametrize("name", ["api_key", "DB_PASSWORD", "passwords", "pw"])
def test_a_cut_value_after_a_name_in_quote_marks_shows_the_next_name(name: str) -> None:
    text = f"\"{name}\"='{_VALUE}, db_password => '{_VALUE}'"

    assert _VALUE not in redact_text(text)


@pytest.mark.parametrize("end", ["my_secret=", "my_secret = ", "my_secret=x", "my_secret='x'"])
@pytest.mark.parametrize("name", ["api_key", "DB_PASSWORD", "passwords"])
@pytest.mark.parametrize(("indent", "nested"), [(None, False), (2, False), (2, True)])
def test_a_whole_json_value_that_holds_a_second_name_gets_one_mask(
    indent: int | None, nested: bool, name: str, end: str
) -> None:
    """The mark after the second name ends the value, because a comma or a bracket comes after it."""
    value = f"{_VALUE} {end}"
    document = json.dumps({name: value, "n": {name: value}, "m": {name: [value]}}, indent=indent)
    mask = "<masked-api-key>" if name == "api_key" else "<masked-password>"
    masked = redact_text(json.dumps({"log": document}) if nested else document)
    result = json.loads(json.loads(masked)["log"] if nested else masked)

    assert result == {name: mask, "n": {name: mask}, "m": {name: [mask]}}


@pytest.mark.parametrize("escaped", ["''", "'\\''"])
@pytest.mark.parametrize("second", ["my_secret=", "db_password: ", "pw => "])
@pytest.mark.parametrize("name", ["api_key", "DB_PASSWORD", "passwords"])
def test_an_escaped_mark_after_a_second_name_does_not_end_the_value(
    name: str, second: str, escaped: str
) -> None:
    """YAML writes a mark in a value as two marks, and a shell as `'\\''`. Neither opens a value."""
    text = f"{name}: 'Kx83Jd52Qv {second}{escaped}{_VALUE}{escaped} next'"
    mask = "<masked-api-key>" if name == "api_key" else "<masked-password>"

    assert redact_text(text) == f"{name}: '{mask}'"


@pytest.mark.parametrize("prefix", ["", "s.", "hvb.", "ab:"])
@pytest.mark.parametrize("name", ["api_key", "DB_PASSWORD", "my_secret"])
def test_a_token_that_ends_as_a_name_is_masked_in_quote_marks(name: str, prefix: str) -> None:
    """Base64 for a URL can end in `_pw=`. A few characters before such a name are no cut value."""
    masked = redact_text(f'{name}="{prefix}{_VALUE}_pw=" next')

    assert _VALUE not in masked


def test_a_cut_value_of_eight_characters_is_masked() -> None:
    masked = redact_text(f"api_key='Kx83Jd5,my_secret='{_VALUE}'")

    assert masked == "api_key='<masked-api-key>my_secret='<masked-secret>'"


def test_a_closed_value_with_escaped_marks_is_masked() -> None:
    """Each escaped mark is one character for the pattern and two in the text."""
    assert redact_text(r'DB_PASSWORD="ab\"c\"de" next') == 'DB_PASSWORD="<masked-password>" next'


def test_a_whole_value_at_the_end_of_an_array_gets_one_mask() -> None:
    masked = redact_text(f"['api_key' => '{_VALUE} my_secret=']")

    assert masked == "['api_key' => '<masked-api-key>']"


@pytest.mark.parametrize("name", ["passwords", "pw"])
def test_a_cut_value_does_not_take_the_value_of_passwords_and_pw(name: str) -> None:
    """The mark that opens the next value closes no value, as before the other names."""
    text = f"password='{_VALUE} cut, {name}='{_VALUE}'"

    assert redact_text(text) == f"password=<masked-password> cut, {name}='<masked-password>'"


@pytest.mark.parametrize(
    ("start", "unit", "end"),
    [
        ('{"passwords": [', f'"{_VALUE}", ', '"x"]}'),
        ('{"log": "{\\"pw\\": [', f'\\"{_VALUE}\\",\\n ', '\\"x\\"]}"}'),
        ("passwords: [", f"{_VALUE}, ", "x]"),
        ("", f'"passwords": ["{_VALUE}", ', ""),
        ("", f"'pw': [\\'{_VALUE}, ", ""),
        ("", f"pw:[{_VALUE},", ""),
        ("pw:[", f"{_VALUE} ,\n", ""),
    ],
)
def test_a_long_list_is_masked(start: str, unit: str, end: str) -> None:
    """The time grows with the length of the text. With a faster growth, this test hangs."""
    masked = redact_text(start + unit * (400_000 // len(unit)) + end)

    assert masked.count(_VALUE) == 0


@pytest.mark.parametrize("space", [" ", "\n", "\\n", "\n  "])
@pytest.mark.parametrize(
    ("start", "end", "masked"),
    [
        ('pw:["cut\n', "", 'pw:["cut\n'),
        (f'pw:["{_VALUE}"', "", 'pw:["<masked-password>"'),
        (f'pw:["{_VALUE}"', f',"{_VALUE}"]', 'pw:["<masked-password>"'),
        (f"pw:[{_VALUE},", f"{_VALUE}]", "pw:[<masked-password>,"),
    ],
)
def test_long_white_space_in_a_list_is_read_once(
    start: str, end: str, masked: str, space: str
) -> None:
    """The time grows with the length of the text. With a faster growth, this test hangs."""
    text = start + space * (400_000 // len(space)) + end

    assert redact_text(text) == (
        masked + space * (400_000 // len(space)) + end.replace(_VALUE, "<masked-password>")
    )


@pytest.mark.parametrize("mark", ["'", '"', "\\'", '\\"'])
def test_a_long_line_of_cut_lists_is_read_once(mark: str) -> None:
    """The time grows with the length of the text. With a faster growth, this test hangs.

    The mark that opens the next value closes the value before it.
    """
    unit = f"{mark}pw{mark}: [{mark}{_VALUE}, "

    masked = redact_text(unit * (400_000 // len(unit)))

    assert masked.startswith(f"{mark}pw{mark}: [{mark}<masked-password>")


@pytest.mark.parametrize("syntax", ["data", "code"])
@pytest.mark.parametrize("depth", [0, 1])
@pytest.mark.parametrize("indent", [None, 2])
@pytest.mark.parametrize(
    ("name", "label"),
    [
        ("api_key", "<masked-api-key>"),
        ("X-Api-Key", "<masked-api-key>"),
        ("refresh_token", "<masked-token>"),
        ("clientSecret", "<masked-secret>"),
    ],
)
def test_each_key_of_a_json_list_is_masked_and_the_text_stays_json(
    name: str, label: str, indent: int | None, depth: int, syntax: str
) -> None:
    """A name of a key, a path of words and a reference in the list stay (#11642)."""
    names = ["read-only-api-key", "repos/octo/repo/actions/secrets/NAME", "${API_KEY}", None]
    text = json.dumps({name: [_VALUE, *names, _VALUE, "a" * 24], "n": ["it stays"]}, indent=indent)
    if depth:
        text = json.dumps({"log": text})

    result = json.loads(redact_text(text, syntax=syntax))

    assert (json.loads(result["log"]) if depth else result) == {
        name: [label, *names, label, label],
        "n": ["it stays"],
    }


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (
            f"password: [{_VALUE}, {_VALUE}] # next",
            "password=[<masked-password>, <masked-password>] # next",
        ),
        (
            f"passwd=[{_VALUE} ,{_VALUE},{_VALUE}]",
            "password=[<masked-password> ,<masked-password>,<masked-password>]",
        ),
        (f"pwd: [Zq7XkP2, {_VALUE}]", "password=[<masked-password>, <masked-password>]"),
        (f"auth_token: [{_VALUE}, {_VALUE}]", "token=[<masked-token>, <masked-token>]"),
        (f"api_key: [{_VALUE}, {_VALUE}]", "api_key: [<masked-api-key>, <masked-api-key>]"),
        # A list of one item and a password that starts with a bracket keep their result.
        (f"password: [{_VALUE}], next", "password=<masked-password>, next"),
        (f"password=[{_VALUE} next", "password=<masked-password> next"),
    ],
)
def test_each_item_of_a_list_with_no_quote_marks_is_masked(text: str, masked: str) -> None:
    """The bracket stays, so the rule for a list finds the items after the first one (#11642)."""
    assert redact_text(text) == masked
    assert redact_text(masked) == masked


@pytest.mark.parametrize("outer", ["password", "token", "DB_PASSWORD", "api_key", "vault_token"])
@pytest.mark.parametrize("inner", ["db_password", "db.password", "dbPassword", "user-pw", "SECRET"])
@pytest.mark.parametrize(
    "form",
    ["{}: {}: {}", "{}: {{{}: {}}}", "{} = {} = {}", '{}: {}: "{}"', "{}: api_token: {}: {}"],
)
def test_the_value_of_a_name_after_another_name_is_masked(
    form: str, inner: str, outer: str
) -> None:
    """The first name took the second one as its value, and then no rule read the value (#11642)."""
    text = form.format(outer, inner, _VALUE)
    document = json.dumps({"log": text, "n": 1})

    assert _VALUE not in redact_text(text)
    assert _VALUE not in redact_text(document)
    assert json.loads(redact_text(document))["n"] == 1


@pytest.mark.parametrize(
    "text",
    [
        "password: api_key: [db_password: {}",
        "token=api_key: [db_password: {}",
        'my-secret: my-secret: "x password: [{}',
        "db_password: api_key: x/vault_token: {}",
        "password: api_key: x/vault_token : {}",
        "passwords=ada@example.com[api_key: {}",
        "pw=x/vault_token: {}",
        # The rule for a word and a space reads `password` here.
        "password: api_secret = password {}",
        # The second name has the third one as its value.
        "token=token=password: {}",
        "secret: b]my_token=password: {}",
        "token=token=my_secret: {}",
        "password: token: db_password: {}",
        # A log cut the closing mark, and a word and a space stand before the third value.
        "password: my_secret: 'login:Bearer {}",
        # A text in quote marks before a separator is a name.
        """password: my_secret: 'vault token': {}""",
        # The mark at the end has an escape, so it does not close the value.
        "token=db_password: 'password: {}\\'",
        # The second mark opens the value of the third name.
        "password: my_secret: 'Winter2024 cut, token='{}'",
        'password: my_secret: "Winter2024 cut, token: "{}"',
    ],
)
def test_a_mask_does_not_hide_the_name_of_a_third_credential(text: str) -> None:
    """The second value holds one more name. A mask of it would leave the third value as written."""
    assert _VALUE not in redact_text(text.format(_VALUE))


@pytest.mark.parametrize("name", ["api_key", "db_password", "vault_token"])
def test_a_masked_list_after_an_escape_of_a_line_break_stays_as_it_is(name: str) -> None:
    """The first item stands after the escape, and a second pass reads the mask and no value."""
    masked = redact_text(f"{name}: [\\n{_VALUE} and more")

    assert _VALUE not in masked
    assert redact_text(masked) == masked


@pytest.mark.parametrize("name", ["password", "DB_PASSWORD"])
@pytest.mark.parametrize("separator", ["=", ": "])
@pytest.mark.parametrize("value", ["my-secret", f"{_VALUE}token", "super_secret"])
@pytest.mark.parametrize("after", ["login failed again", "rotated-now", "x1", ""])
def test_a_password_that_reads_as_the_name_of_a_credential_stays_masked(
    after: str, value: str, separator: str, name: str
) -> None:
    """A message can stand after the password, so the text before the message is no name for sure."""
    assert value not in redact_text(f"{name}{separator}{value}: {after}")


@pytest.mark.parametrize("unit", ["_/", "-/", "a_/", "A_/", "a/", "a/A/"])
def test_a_long_path_in_a_list_of_keys_is_read_once(unit: str) -> None:
    """The time grows with the length of the path. With a faster growth, this test hangs."""
    text = json.dumps({"api_key": [unit * (20_000 // len(unit)) + "1"]}, indent=2)

    assert json.loads(redact_text(text)) == {"api_key": ["<masked-api-key>"]}


@pytest.mark.parametrize("end", ["Pw==", "Pw=", "Pw", "PW=", "/pw==", "+Pw="])
@pytest.mark.parametrize(
    "form",
    [
        "Authorization: Bearer {} sent",
        "token {} sent",
        "API_KEY={}",
        "client_secret={}",
        "password={} sent",
        '{{"password": "{}"}}',
        '{{"log": "password={}"}}',
        '{{"log": "Bearer {}"}}',
        "pw: {} sent",
        "passwords: [{}, 5]",
    ],
)
def test_a_base64_value_that_ends_as_the_name_pw_is_masked_whole(form: str, end: str) -> None:
    """One of 445 Base64 values with `==` ends in `Pw==` after a small letter or a digit (#11540)."""
    start, rest = "Zq7XkP2mN9vR4tB8wLhT/4wLc8Jd", "Y3sK5xW1dV7"

    masked = redact_text(form.format(f"{start}+{rest}{end}"))

    assert start not in masked
    assert rest not in masked


@pytest.mark.parametrize("name", ["password", "token", "db_password"])
@pytest.mark.parametrize("mark", ['"', "'", ",", ";"])
def test_a_url_after_two_names_keeps_the_mask_of_its_password(mark: str, name: str) -> None:
    """The rule for a URL reads the whole URL, and the rule for a name stops at the mark."""
    text = f"{name}: my_secret: https://ada:Hc4tY8uJ{mark}{_VALUE}@example.com/x"

    assert _VALUE not in redact_text(text)


@pytest.mark.parametrize("name", ["pw", "DB_PW", "passwords"])
@pytest.mark.parametrize(
    "text",
    [
        "{}: null/db_password: {}/token: x1",
        "{}=https://ada:my_secret: {}",
        "{}=':SECRET = {}",
        "{}: x/api_key: [{}=/password: x",
        "{}=ada@example.com/Bearer = {}",
        '{}: "x`db_password: {} and token: x1',
        # A log cut the first value, so the next mark opens the value of `token`.
        "{}='Winter2024 cut, my_secret='{}'",
        '{}: "Winter2024 cut, signing_key: "{}"',
        "{}: ['Winter2024 cut, my_secret='{}'",
        "{}: ['hunter2hunter2', 'Winter2024 cut, my_secret='{}'",
    ],
)
def test_a_value_after_passwords_and_pw_ends_before_the_next_name(text: str, name: str) -> None:
    """A value that runs over the name of the next credential shows that credential (#11540)."""
    assert _VALUE not in redact_text(text.format(name, _VALUE))


@pytest.mark.parametrize("name", ["pw", "DB_PW", "passwords"])
def test_the_value_before_the_next_name_is_masked_too(name: str) -> None:
    """The `/` can be the last character of the first value, so the mask takes it."""
    masked = redact_text(f"{name}: hunter2hunter2/db_password: {_VALUE}")

    assert masked == f"{name}: <masked-password>db_password: <masked-password>"


@pytest.mark.parametrize(
    "text", ["password := my_secret := {}", "password => my_secret => {}", "token: adminPw: {}"]
)
def test_a_second_name_with_each_separator_and_in_camel_case_is_read(text: str) -> None:
    assert _VALUE not in redact_text(text.format(_VALUE))


@pytest.mark.parametrize(
    "text",
    [
        "password: my_secret: {} and token: x1",
        # A log cut the value, and the JSON string ends before the next key.
        """{{"q": "password: my_secret: '{}", "token": "it's short"}}""",
    ],
)
def test_a_name_after_the_second_value_does_not_stop_the_mask(text: str) -> None:
    assert _VALUE not in redact_text(text.format(_VALUE))


def test_a_url_before_two_names_does_not_stop_the_mask() -> None:
    """The names stand after the URL and white space, so they are no part of it."""
    text = f"GET https://example.com/x password: db_password: {_VALUE}"

    assert _VALUE not in redact_text(text)


def test_two_names_in_the_password_of_a_url_leave_the_url_masked() -> None:
    text = f'https://ada:"{_VALUE}token=my_password=@example.com/x'

    assert _VALUE not in redact_text(text)


@pytest.mark.parametrize("end", ["_token=", "+pw=", " password:", "/my_secret: "])
@pytest.mark.parametrize("indent", [None, 2])
@pytest.mark.parametrize("name", ["passwords", "db_password", "api_key"])
def test_an_item_that_ends_as_a_name_does_not_end_the_list(
    name: str, indent: int | None, end: str
) -> None:
    """The mark after `=` closes the item, because a comma, a bracket or a line break follows it."""
    document = json.dumps({name: [f"{_VALUE}{end}", _VALUE, f"{_VALUE}{end}"]}, indent=indent)
    nested = json.dumps({"log": document})

    assert _VALUE not in redact_text(document)
    assert len(json.loads(redact_text(document))[name]) == 3
    assert _VALUE not in redact_text(nested)
    assert len(json.loads(json.loads(redact_text(nested))["log"])[name]) == 3


@pytest.mark.parametrize("escape", ["\\n", "\\t", "\\n  "])
@pytest.mark.parametrize("mask", ["<masked-token>", "<masked-password>]", "<masked-jwt>, x"])
def test_a_mask_after_an_escape_in_a_list_is_no_value(mask: str, escape: str) -> None:
    text = f"api_key: [{escape}{mask}"

    assert redact_text(text) == text


def test_a_password_made_of_words_is_masked_in_a_list() -> None:
    """After the name of a password, an item needs no shape of a token."""
    masked = redact_text('{"db_password": ["hunter2hunter2", "correct-horse-battery"]}')

    assert masked == '{"db_password": ["<masked-password>", "<masked-password>"]}'


@pytest.mark.parametrize("separator", ["=", ": ", " = ", "=> ", " => ", ":= ", " := "])
@pytest.mark.parametrize(
    "text",
    [
        "https://example.com/?passwords  :  null&db_password{0}#!~@{1}/=^",
        '{{"id": 7, DB_PW: fwCgxmSjCZmW}}&db_password{0}["{1}",[]]',
        'pw=null&api_key{0}["{1}"]',
    ],
)
def test_the_value_of_passwords_ends_before_a_name_with_each_separator(
    text: str, separator: str
) -> None:
    """The value took the next name when a space stood after `=>` or `:=`."""
    assert _VALUE not in redact_text(text.format(separator, _VALUE))


@pytest.mark.parametrize(
    "token", ["H/EMcBJLBGjdyUZn/pw=", "piMX/nBOIdOiFh/K/Pw=", "x/pFwTsQEXFDI/pw="]
)
@pytest.mark.parametrize(
    "text", ["Authorization: Bearer {}", 'curl -H "Authorization: Bearer {}" x']
)
def test_the_end_of_a_bearer_token_is_not_the_name_pw(text: str, token: str) -> None:
    """The rule for a token read the end as a name, and the rest had no digit and stayed visible."""
    assert token[:12] not in redact_text(text.format(token))


def test_a_second_value_that_goes_on_after_its_mark_is_masked_whole() -> None:
    """A shell reads `'one'two` as one value. The mask of `'one'` alone shows the rest."""
    assert redact_text(f"pwd:token='hunter2h'{_VALUE}") == "pwd:<masked-password>"


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize(
    "text",
    [
        "'passwords' => ['db_password' => '{0}', 'api_key' => '{0}']",
        "pw : 'api_key' => '{0}'",
        "'passwords':'PGPASSWORD' = '{0}'",
        '"DB_PW": ["token": {0}, "x"]',
        "'passwords'=['password' => '{0}', \"hunter2hunter2\"]",
        "passwords: ['hunter2hunter2', 'my_secret' => '{0}']",
        "'passwords' => ['App\\Settings\\db_password' => '{0}']",
        "\"db_password\": api_key:'token': pw: '{0}'",
    ],
)
def test_a_text_in_quote_marks_before_a_separator_is_a_name(text: str, nested: bool) -> None:
    """In the array of a program, the first text after `passwords` is the name of the next value."""
    log = text.format(_VALUE)

    assert _VALUE not in redact_text(json.dumps({"log": log}) if nested else log)


@pytest.mark.parametrize(
    "text", ['db_password: "{}": login failed', "api_key='{}': invalid", "my_secret = '{}' := next"]
)
def test_a_value_in_quote_marks_before_a_colon_is_masked_after_other_names(text: str) -> None:
    """Only after `passwords` and `pw` is such a text a name. A log can write a colon after a value."""
    assert _VALUE not in redact_text(text.format(_VALUE))


@pytest.mark.parametrize(
    "text",
    [
        "'passwords' => ['db_password' => '<masked-password>', 'api_key' => '<masked-api-key>']",
        "passwords: ['<masked-password>', 'signing_key' => '<masked-api-key>']",
        "passwords: ['<masked-password>', 'administrator' => 'root']",
    ],
)
def test_the_names_in_an_array_after_passwords_stay(text: str) -> None:
    assert redact_text(re.sub(r"<masked-[a-z-]+>", _VALUE, text)) == text


@pytest.mark.parametrize(
    "text",
    [
        "The token: `docs/TESTING.md` tells how.",
        "x-token=/var/run/secrets/kubernetes.io/serviceaccount/token",
        "'x-vault-token=/var/run/...'",
        "token: `k8s/devops/2026-12-25-cronjob.yaml`: next",
        "token: src/app/README.md.",
        "token: docs/TESTING.md: next",
        "token: `src/app/main.py:809`",
        "vault_token: `docs/My-Notes_v2.md`",
        'token: "~/notes/token.md"',
        "auth_token=./.github/workflows/ci.yml",
        "auth_token=../src/app/main.py:12",
        "x-token=~/.config/app/token",
    ],
)
@pytest.mark.parametrize("syntax", ["data", "code"])
def test_a_path_of_words_after_the_word_token_stays(syntax: str, text: str) -> None:
    """A note about the document of a token lost its place in an archive (#11579)."""
    assert redact_text(text, syntax) == text


@pytest.mark.parametrize(
    "value",
    [
        "Zq7XkP2mN9/vR4tB8wL",
        "/Zq7XkP2mN9/vR4tB8wL",
        "docs/Zq7XkP2mN9vR4t.md",
        "zq7xkp2mn9/vr4tb8wl.md",
        "/var/run/Zq7XkP2mN9vR4t",
        "/var/run/zq7xkp2mn9vr4t",
        "/api/v1/tokens/qzwvxkpmnrtvbzqx",
        "/api/v1/tokens/QZWVXKPMNRTVBZQX",
        "/api/v1/tokens/qzwvxkpmnrtvb42x",
        "1//0gZq7XkP2mN9vR4tB8wL",
        "docs/TESTING.md&key=Zq7XkP2mN9vR4t",
        "docs/TESTING.md/Zq7XkP2mN9vR4t",
        "correct/horse/battery-staple",
        "docs/TESTING.md=",
        "docs/" + "a" * 32 + ".md",
        "hunter2hunter2.md",
        "Hunterhunter.md",
        "/Hunterhunter",
    ],
)
@pytest.mark.parametrize("form", ["token: {}", "token: `{}`", "x-token={}", 'token="{}"'])
def test_a_token_that_only_looks_like_a_path_is_masked(form: str, value: str) -> None:
    masked = redact_text(form.format(value))

    assert "<masked-token>" in masked
    assert value not in masked


def test_a_base64_token_with_a_slash_is_masked() -> None:
    """Of random tokens with 20 characters, 2 of 100 million are a path of words."""
    source = random.Random(11579)
    tokens = [base64.b64encode(source.randbytes(24)).decode() for _ in range(3_000)]

    for token in (f"/{token[1:9]}/{token[10:]}" for token in tokens):
        assert token not in redact_text(f"token: `{token}` and x-token={token}")


@pytest.mark.parametrize("name", ["password", "db_password", "passwords"])
def test_a_path_after_the_name_of_a_password_is_masked(name: str) -> None:
    """A person can choose such a password. No service issues such a token."""
    assert "docs/TESTING.md" not in redact_text(f"{name}=docs/TESTING.md")


@pytest.mark.parametrize("unit", ["a/", "/a", "a-", "A/", "Aa/", "a1/", ".a/", "a.", "1/", "~/a"])
@pytest.mark.parametrize("end", ["", ".md", "\x00"])
def test_a_long_path_after_the_word_token_is_read_once(end: str, unit: str) -> None:
    """The time grows with the length of the path. With a faster growth, this test hangs."""
    text = f"token: {unit * 50_000}{end} token=/{unit * 50_000}{end}"

    assert redact_text(text)
