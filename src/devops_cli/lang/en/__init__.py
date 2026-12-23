"""English language pack for devops-cli.

The names load on first access, so a CLI start that reads the help catalog runs this package
without the message and error catalogs (#3550, #11112).
"""

from __future__ import annotations

lazy from devops_cli.lang.en.errors import ERRORS, ErrorCatalog
lazy from devops_cli.lang.en.help import HELP, HelpCatalog
lazy from devops_cli.lang.en.messages import MESSAGES, LanguageCatalog

__all__ = [
    "ERRORS",
    "HELP",
    "MESSAGES",
    "ErrorCatalog",
    "HelpCatalog",
    "LanguageCatalog",
]
