"""The design tokens as the tests of `tests/design` read them (docs/DESIGN.md).

The W3C DTCG sources in `design/tokens/` hold the values and the contrast rules of the color
tokens. Style Dictionary builds them into the package (`src/devops_cli/design/`) and the docs site
(`docs/assets/css/`). This module reads the sources and the built CSS; the package reads its flat
JSON itself (`devops_cli.design.tokens`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Final, NamedTuple

from tests.support.paths import REPO_ROOT

TOKEN_SOURCE_DIR: Final[Path] = REPO_ROOT / "design" / "tokens"
PACKAGE_DESIGN_DIR: Final[Path] = REPO_ROOT / "src" / "devops_cli" / "design"
DOCS_TOKEN_CSS_DIR: Final[Path] = REPO_ROOT / "docs" / "assets" / "css"
DOCS_THEME_CSS_DIR: Final[Path] = DOCS_TOKEN_CSS_DIR / "site"
DESIGN_SPEC: Final[Path] = REPO_ROOT / "docs" / "DESIGN.md"
# The token source files, and the CSS files that the build writes from them.
SOURCE_FILES: Final[tuple[str, ...]] = ("base", "light", "dark")
CSS_FILES: Final[tuple[str, ...]] = ("base", "light", "dark", "dark-explicit")
# The panel and canvas backgrounds of the light and the dark theme of Grafana 13.2.4. Grafana
# draws a fixed hex series color on both themes, so a rule marked `grafana` also holds on these.
GRAFANA_BACKGROUNDS: Final[dict[str, str]] = {
    "grafana.light.panel": "#ffffff",
    "grafana.light.canvas": "#f4f5f5",
    "grafana.dark.panel": "#181b1f",
    "grafana.dark.canvas": "#111217",
}
_EXTENSION_KEY = "devops-cli"
MEDIA_RULE = re.compile(r"@media \(min-width: ([0-9.]+rem)\) \{\s*([^{}]+)\{([^{}]*)\}\s*\}")
_BLOCK = re.compile(r"([^{}]+)\{([^{}]*)\}")
_DECLARATION = re.compile(r"(-{0,2}[a-z][a-z0-9-]*):\s*([^;]+);")
_VAR_REFERENCE = re.compile(r"var\((--[a-z0-9-]+)\)")
_CSS_VARIABLE = re.compile(r"^\s*--([a-z0-9-]+):", re.MULTILINE)
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


class StyleRule(NamedTuple):
    """One rule of a hand-written stylesheet: the prelude of the `@media` rule that holds it (empty
    at the top level), its normalized selector list and its declarations in source order."""

    media: str
    selector: str
    declarations: tuple[tuple[str, str], ...]


class ContrastRule(NamedTuple):
    """One rule that a color token declares: its CSS name, the CSS name or Grafana background it
    sits on, and the lowest WCAG 2.x contrast ratio it needs."""

    token: str
    on: str
    minimum: float


def source_tokens(file: str) -> dict[str, dict[str, Any]]:
    """Each token of one DTCG source file by its dotted name, such as `color.status.ok`."""
    document = json.loads((TOKEN_SOURCE_DIR / f"{file}.tokens.json").read_text(encoding="utf-8"))
    found: dict[str, dict[str, Any]] = {}
    pending: list[tuple[tuple[str, ...], dict[str, Any]]] = [((), document)]
    while pending:
        path, node = pending.pop()
        if "$value" in node:
            found[".".join(path)] = node
            continue
        pending.extend(
            (path + (key,), child)
            for key, child in node.items()
            if not key.startswith("$") and isinstance(child, dict)
        )
    return found


def css_name(dotted: str) -> str:
    """The name that Style Dictionary gives a token in CSS and flat JSON: `color.fg` is
    `color-fg`."""
    return dotted.replace(".", "-")


def contrast_rules(theme: str) -> list[ContrastRule]:
    """The contrast rules that apply in `theme`: the rules of the base tokens and of the theme's
    own tokens. A rule marked `grafana` also names the four Grafana backgrounds."""
    rules: list[ContrastRule] = []
    for file in ("base", theme):
        for dotted, node in source_tokens(file).items():
            rule = node.get("$extensions", {}).get(_EXTENSION_KEY, {}).get("contrast")
            if rule is None:
                continue
            backgrounds = [css_name(on) for on in rule["on"]]
            if rule.get("grafana"):
                backgrounds.extend(GRAFANA_BACKGROUNDS)
            rules.extend(
                ContrastRule(css_name(dotted), on, float(rule["min"])) for on in backgrounds
            )
    return rules


def css_variables(directory: Path, file: str) -> list[str]:
    """The custom property names, without `--`, that a built token CSS file declares."""
    return _CSS_VARIABLE.findall((directory / f"tokens-{file}.css").read_text(encoding="utf-8"))


def docs_theme_css() -> str:
    """The text of `docs/assets/css/site/theme.css` with no comments."""
    text = (DOCS_THEME_CSS_DIR / "theme.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def docs_theme_rules() -> dict[str, dict[str, str]]:
    """Each rule of the theme CSS by its normalized selector list, with its declarations. The
    rules inside `@media` are not in the map: the cases read them with `MEDIA_RULE`."""
    text = re.sub(r'@import url\("[^"]*"\);', "", docs_theme_css())
    text = MEDIA_RULE.sub("", text)
    rules: dict[str, dict[str, str]] = {}
    for selector, body in _BLOCK.findall(text):
        key = " ".join(selector.split())
        rules.setdefault(key, {}).update(
            {name: " ".join(value.split()) for name, value in _DECLARATION.findall(body)}
        )
    return rules


def var_reference(value: str) -> str | None:
    """The custom property name, with `--`, of a value that is one `var()`, else None."""
    match = _VAR_REFERENCE.fullmatch(value)
    return match[1] if match else None


def package_css(name: str) -> str:
    """The text of `src/devops_cli/design/css/<name>.css` with no comments."""
    text = (PACKAGE_DESIGN_DIR / "css" / f"{name}.css").read_text(encoding="utf-8")
    return _CSS_COMMENT.sub("", text)


def _closing_brace(text: str, opening: int) -> int:
    """The index of the brace that closes the block that opens at `opening`."""
    depth = 0
    for index in range(opening, len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return index
    raise ValueError("a block of the stylesheet does not close")


def split_block(text: str, prelude: str) -> tuple[str, str]:
    """The first block of a stylesheet text whose prelude starts with `prelude`, and the text with
    that block taken out."""
    start = text.index(prelude)
    closing = _closing_brace(text, text.index("{", start))
    return text[start : closing + 1], text[:start] + text[closing + 1 :]


def style_rules(text: str, media: str = "") -> list[StyleRule]:
    """Each style rule of a stylesheet text with no comments. A rule inside an `@media` block
    holds the prelude of that block. An `@keyframes` block holds no style rule."""
    rules: list[StyleRule] = []
    position = 0
    while (opening := text.find("{", position)) != -1:
        prelude = " ".join(text[position:opening].split())
        closing = _closing_brace(text, opening)
        body = text[opening + 1 : closing]
        if prelude.startswith("@media"):
            rules.extend(style_rules(body, prelude))
        elif not prelude.startswith("@"):
            declarations = tuple(
                (name, " ".join(value.split())) for name, value in _DECLARATION.findall(body)
            )
            rules.append(StyleRule(media, prelude, declarations))
        position = closing + 1
    return rules
