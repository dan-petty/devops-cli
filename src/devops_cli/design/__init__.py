"""The design tokens of devops-cli, as package data (docs/DESIGN.md).

Style Dictionary builds the files `tokens-<file>.json` and `tokens-<file>.css` of this package from
the W3C DTCG sources in `design/tokens/` (`make design-tokens`). They are generated: never edit
them by hand. `css/` holds the hand-written CSS of the package, which reads only token variables.

The dash pattern of a chart line has no DTCG token type, so this module holds it, and a test
compares it with the table "Line patterns" of docs/DESIGN.md.
"""

from __future__ import annotations

import configparser
import json
from importlib.resources import files
from typing import TYPE_CHECKING, Final, Literal

from devops_cli.design.hosted import HOSTED_UIS, HostedService, HostedThemeMode, hosted_css

if TYPE_CHECKING:
    from textual.theme import Theme as TextualTheme

type ThemeMode = Literal["light", "dark"]
type TokenValue = str | int | float

# The themes of the tokens. Each one holds the same names (docs/DESIGN.md, "Token pipeline").
THEME_MODES: Final[tuple[ThemeMode, ...]] = ("light", "dark")

# The dash array, in px, of series 1, 2 and 3 of a line chart: solid, `6 3` and `8 3 2 3`.
SERIES_DASHES: Final[tuple[tuple[int, ...], ...]] = ((), (6, 3), (8, 3, 2, 3))
# The dash array of a threshold, target or SLO line, which no series uses.
REFERENCE_DASH: Final[tuple[int, ...]] = (2, 2)

_BASE_FILE: Final[str] = "base"
_ROLES_FILE: Final[str] = "roles.ini"


def _flat_tokens(file: str) -> dict[str, TokenValue]:
    """The flat JSON that Style Dictionary built for one source file, by CSS variable name."""
    text = files(__name__).joinpath(f"tokens-{file}.json").read_text(encoding="utf-8")
    values: dict[str, TokenValue] = json.loads(text)
    return values


def tokens(mode: ThemeMode) -> dict[str, TokenValue]:
    """The tokens of one theme: the base tokens and the tokens of `mode`, by the CSS variable
    name without `--`, such as `color-bg` or `breakpoint-md`."""
    return {**_flat_tokens(_BASE_FILE), **_flat_tokens(mode)}


def roles_ini_text() -> str:
    """Return the contents of the packaged `roles.ini` file."""
    return files(__name__).joinpath(_ROLES_FILE).read_text(encoding="utf-8")


def _roles_config() -> configparser.ConfigParser:
    """Parse `roles.ini` using ConfigParser."""
    parser = configparser.ConfigParser()
    parser.read_string(roles_ini_text())
    return parser


def grafana_color(role: str) -> str:
    """Return the Grafana color name configured for `role` in `[grafana]` of `roles.ini`."""
    section = _roles_config()["grafana"]
    if role not in section:
        raise KeyError(f"Unknown Grafana status role: {role!r}")
    return str(section[role])


def textual_theme(mode: ThemeMode) -> TextualTheme:
    """Build the registered Textual `Theme` (`devops-light` or `devops-dark`) from tokens."""
    from textual.theme import Theme

    palette = tokens(mode)
    return Theme(
        name=f"devops-{mode}",
        primary=str(palette["color-accent"]),
        warning=str(palette["color-status-warn"]),
        error=str(palette["color-status-error"]),
        success=str(palette["color-status-ok"]),
        foreground=str(palette["color-fg"]),
        background=str(palette["color-bg"]),
        surface=str(palette["color-surface"]),
        panel=str(palette["color-surface"]),
        dark=(mode == "dark"),
    )


def report_css() -> str:
    """Return the built token CSS layers in cascade order followed by `css/report.css`."""
    from devops_cli.design.report import report_css as _report_css

    return _report_css()


def phosphor_css() -> str:
    """Return the built token CSS layers in cascade order followed by `css/phosphor.css`."""
    from devops_cli.design.export import phosphor_css as _phosphor_css

    return _phosphor_css()


def docs_site_css() -> str:
    """Return `phosphor_css()` followed by `css/docs-site.css`, the page frame of a docs site."""
    from devops_cli.design.export import docs_site_css as _docs_site_css

    return _docs_site_css()


__all__ = [
    "HOSTED_UIS",
    "REFERENCE_DASH",
    "SERIES_DASHES",
    "THEME_MODES",
    "HostedService",
    "HostedThemeMode",
    "ThemeMode",
    "TokenValue",
    "docs_site_css",
    "grafana_color",
    "hosted_css",
    "phosphor_css",
    "report_css",
    "roles_ini_text",
    "textual_theme",
    "tokens",
]
