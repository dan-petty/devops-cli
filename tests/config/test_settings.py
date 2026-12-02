"""Tests for settings parsing, dotted_set top-level validation, and list field coercion."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.constants import CONST_AI_GATEWAY_HOSTED_MODELS
from devops_cli.config.settings import (
    ServiceConfig,
    Settings,
    dotted_set,
)
from devops_cli.exceptions import ConfigurationError


@pytest.mark.parametrize(
    ("input_repos", "expected"),
    [
        pytest.param(
            '["org/repo1", "org/repo2"]', ["org/repo1", "org/repo2"], id="json-list-string"
        ),
        pytest.param(
            "org/repo1, org/repo2", ["org/repo1", "org/repo2"], id="comma-separated-string"
        ),
        pytest.param("", [], id="empty-string"),
        pytest.param(
            ['["org/repo1", "org/repo2"]'],
            ["org/repo1", "org/repo2"],
            id="one-item-list-json-string",
        ),
    ],
)
def test_parse_repos_handles_various_input_shapes(
    input_repos: str | list[str], expected: list[str]
) -> None:
    """Verify ServiceConfig._parse_repos correctly parses JSON, comma-separated, and list strings."""
    config = ServiceConfig(repos=input_repos)
    assert config.repos == expected


@pytest.mark.parametrize(
    "input_repos",
    [
        pytest.param(["Owner/Repo", "owner/repo"], id="two-spellings"),
        pytest.param(["owner/repo", "owner/repo"], id="same-entry-twice"),
        pytest.param(["[not-json]"], id="broken-json"),
        pytest.param(["[not-json"], id="unclosed-bracket"),
        pytest.param(["no-owner"], id="no-owner"),
        pytest.param(["owner/repo/extra"], id="three-parts"),
    ],
)
def test_service_repos_refuses_an_entry_that_is_no_new_repository(
    input_repos: list[str],
) -> None:
    """Each entry of `service.repos` is `owner/name`, and no two entries name one repository
    (#4533). The error names the setting."""
    with pytest.raises(ValidationError, match=r"service\.repos"):
        ServiceConfig(repos=input_repos)


def test_service_repos_keeps_the_github_spelling_of_each_entry() -> None:
    assert ServiceConfig(repos=["Owner/Repo", "owner/.github"]).repos == [
        "Owner/Repo",
        "owner/.github",
    ]


def test_dotted_set_rejects_top_level_section_assignment() -> None:
    """Calling dotted_set with a top-level section name directly raises ConfigurationError."""
    settings = Settings()
    with pytest.raises(ConfigurationError) as exc_info:
        dotted_set(settings, "ai", "invalid-value")
    assert "Cannot set top-level section 'ai' directly to a string" in str(exc_info.value)
    assert exc_info.value.key == "ai"


def test_dotted_set_rejects_unknown_top_level_key() -> None:
    """Calling dotted_set with an unknown top-level key raises ConfigurationError."""
    settings = Settings()
    with pytest.raises(ConfigurationError) as exc_info:
        dotted_set(settings, "nonexistent_top_key", "some-value")
    assert "Unknown configuration key 'nonexistent_top_key'" in str(exc_info.value)
    assert exc_info.value.key == "nonexistent_top_key"


def test_dotted_set_rejects_invalid_top_level_value() -> None:
    """Calling dotted_set on a top-level field with an invalid value raises ValueError."""
    settings = Settings()
    with pytest.raises(ValueError, match=r"domain: Input should be a valid string"):
        dotted_set(settings, "domain", object())


def test_dotted_set_coerces_json_list_string_for_list_field() -> None:
    """Calling dotted_set with a JSON list string on a list field coerces it into a list."""
    settings = Settings()
    dotted_set(settings, "service.repos", '["org/repo1", "org/repo2"]')
    assert settings.service.repos == ["org/repo1", "org/repo2"]


def test_ai_config_has_no_append_cache_shim() -> None:
    """AIConfig has no append_cache property or legacy migration shim."""
    settings = Settings()
    assert not hasattr(settings.ai, "append_cache")
    assert hasattr(settings.ai.cache, "append_cache")


def test_hosted_model_constant_includes_qwen_and_auto_code_trial_groups() -> None:
    """`CONST_AI_GATEWAY_HOSTED_MODELS` names the three trial groups and their routes (#5568)."""
    expected = {
        "qwen3.8-flash",
        "qwen3.8-max-0902",
        "auto-code",
        "openrouter/qwen/qwen3.8-flash",
        "openrouter/qwen/qwen3.8-max-0902",
        "openrouter/openrouter/auto-code",
    }
    assert expected <= set(CONST_AI_GATEWAY_HOSTED_MODELS)
