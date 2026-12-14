"""Structured defect records and JSON document for `devops docs check` (#9546)."""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

DOCS_CHECK_DOCUMENT_VERSION: Final[Literal[1]] = 1

RULE_CODE_SPAN_PATH: Final[str] = "code-span-path"
RULE_UNKNOWN_ENV_VAR: Final[str] = "unknown-env-var"
RULE_UNKNOWN_SETTING_KEY: Final[str] = "unknown-setting-key"
RULE_UNKNOWN_OPTION: Final[str] = "unknown-option"
RULE_STALE_ISSUE_CUE: Final[str] = "stale-issue-cue"
RULE_UNRESOLVED_ARGV: Final[str] = "unresolved-argv"
RULE_SCHEDULE_ROW: Final[str] = "schedule-row"
RULE_STALE_GENERATED_DOC: Final[str] = "stale-generated-doc"
RULE_MISSING_GENERATED_DOC: Final[str] = "missing-generated-doc"
RULE_MISSING_INDEX_LINK: Final[str] = "missing-index-link"

GENERATED_DOC_RULES: Final[frozenset[str]] = frozenset(
    {
        RULE_STALE_GENERATED_DOC,
        RULE_MISSING_GENERATED_DOC,
        RULE_MISSING_INDEX_LINK,
    }
)


class DocDefect(BaseModel):
    """One defect reported by `devops docs check`, with its path from the repository root."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    path: str
    line: int | None = None
    rule: str
    message: str


class DocsCheckDocument(BaseModel):
    """Versioned JSON output of `devops docs check --format json`."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: Literal[1] = DOCS_CHECK_DOCUMENT_VERSION
    defects: list[DocDefect]


__all__ = [
    "DOCS_CHECK_DOCUMENT_VERSION",
    "GENERATED_DOC_RULES",
    "RULE_CODE_SPAN_PATH",
    "RULE_MISSING_GENERATED_DOC",
    "RULE_MISSING_INDEX_LINK",
    "RULE_SCHEDULE_ROW",
    "RULE_STALE_GENERATED_DOC",
    "RULE_STALE_ISSUE_CUE",
    "RULE_UNKNOWN_ENV_VAR",
    "RULE_UNKNOWN_OPTION",
    "RULE_UNKNOWN_SETTING_KEY",
    "RULE_UNRESOLVED_ARGV",
    "DocDefect",
    "DocsCheckDocument",
]
