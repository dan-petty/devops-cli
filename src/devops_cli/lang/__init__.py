"""Localization library for devops-cli.

The names load on first access, so a CLI start that reads the help catalog builds the English
help catalog alone (#3550, #11112).
"""

from __future__ import annotations

lazy from devops_cli.lang.en import (
    ERRORS,
    HELP,
    MESSAGES,
    ErrorCatalog,
    HelpCatalog,
    LanguageCatalog,
)

__all__ = [
    "ERRORS",
    "HELP",
    "MESSAGES",
    "ErrorCatalog",
    "HelpCatalog",
    "LanguageCatalog",
]
