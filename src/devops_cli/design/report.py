"""Shared HTML report stylesheet bundle and Jinja2 report rendering (#4754)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any, Final

from jinja2 import FileSystemLoader, StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from devops_cli.design import THEME_MODES, ThemeMode
from devops_cli.exceptions.validation import ValidationError

_TOKEN_CSS_FILES: Final[tuple[str, ...]] = (
    "tokens-base.css",
    "tokens-light.css",
    "tokens-dark.css",
    "tokens-dark-explicit.css",
)
_REPORT_CSS_PATH: Final[str] = "css/report.css"
_REPORT_TEMPLATE_NAME: Final[str] = "report.html.j2"
_TEMPLATES_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "templates"


def report_css() -> str:
    """Return the built token CSS layers in cascade order followed by `css/report.css`."""
    design_root = files("devops_cli.design")
    parts = [design_root.joinpath(name).read_text(encoding="utf-8") for name in _TOKEN_CSS_FILES]
    parts.append(design_root.joinpath(_REPORT_CSS_PATH).read_text(encoding="utf-8"))
    return "\n".join(parts)


def report_environment(template_dir: Path) -> SandboxedEnvironment:
    """Return a Jinja2 `SandboxedEnvironment` for `template_dir` with HTML autoescaping."""
    return SandboxedEnvironment(
        loader=FileSystemLoader(str(template_dir)),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def _report_environment() -> SandboxedEnvironment:
    """Return a Jinja2 `SandboxedEnvironment` configured with HTML autoescaping."""
    return report_environment(_TEMPLATES_DIR)


def _prepare_sections(sections: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize section mappings with defaults for optional keys."""
    prepared: list[dict[str, Any]] = []
    for index, section in enumerate(sections, start=1):
        copy = dict(section)
        copy.setdefault("number", index)
        copy.setdefault("paragraphs", ())
        copy.setdefault("margin_notes", ())
        copy.setdefault("tables", ())
        copy.setdefault("code_blocks", ())
        copy.setdefault("figures", ())
        prepared.append(copy)
    return prepared


def render_report(
    *,
    title: str,
    summary: Sequence[str] = (),
    sections: Sequence[Mapping[str, Any]] = (),
    appendix: str = "",
    period: str = "",
    version: str = "",
    commit: str = "",
    generated_utc: str = "",
    slo_tiles: Iterable[Mapping[str, Any]] = (),
    postmortem: Mapping[str, Any] | None = None,
    theme: ThemeMode | None = None,
) -> str:
    """Render the shared HTML report template with inline token CSS and Google Fonts."""
    if theme is not None and theme not in THEME_MODES:
        raise ValidationError(f"Unsupported report theme: {theme!r}")
    return (
        _report_environment()
        .get_template(_REPORT_TEMPLATE_NAME)
        .render(
            title=title,
            period=period,
            version=version,
            commit=commit,
            generated_utc=generated_utc,
            summary=tuple(summary),
            slo_tiles=tuple(slo_tiles),
            sections=_prepare_sections(sections),
            postmortem=dict(postmortem) if postmortem is not None else None,
            appendix=appendix,
            theme=theme,
            css=report_css(),
        )
    )
