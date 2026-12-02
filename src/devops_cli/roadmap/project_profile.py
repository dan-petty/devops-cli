"""The `.devops/roadmap.toml` file of a repository (#4635).

A repository can name the tag pattern of its project review:

```toml
[review]
tag_pattern = "v*"
```
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_STEPS_FILE,
    CONST_ROADMAP_REVIEW_TAG_PATTERN,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.lang import MESSAGES


class _Review(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tag_pattern: str = CONST_ROADMAP_REVIEW_TAG_PATTERN

    @field_validator("tag_pattern")
    @classmethod
    def _valid_tag_pattern(cls, value: str) -> str:
        if not value or value.startswith("-") or any(ch.isspace() for ch in value):
            raise ValueError("tag_pattern must be non-empty, without '-' prefix or whitespace")
        return value


class _Declaration(BaseModel):
    # A table that this version does not read, such as `[project]`, is left out.
    model_config = ConfigDict(extra="ignore", frozen=True)

    review: _Review = _Review()


def review_tag_pattern(checkout: Path) -> str:
    """Return `[review] tag_pattern` from `.devops/roadmap.toml` in `checkout`, or default `v*`.

    Raises `ConfigurationError` naming the file when the TOML or table schema is invalid.
    """
    name = CONST_ROADMAP_IMPLEMENT_STEPS_FILE
    path = checkout / name
    if not path.is_file():
        return CONST_ROADMAP_REVIEW_TAG_PATTERN
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        declaration = _Declaration.model_validate(raw)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
        raise ConfigurationError(
            MESSAGES.roadmap.roadmap_toml_invalid.format(file=name, reason=exc),
            key=name,
        ) from exc
    return declaration.review.tag_pattern


__all__ = ["review_tag_pattern"]
