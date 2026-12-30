"""The CSS files and self-hosted fonts that another repository takes from the design base
(docs/DESIGN.md, "Use the CSS in another repository", #10917, #11004).

Style Dictionary builds the four token files into this package, `css/phosphor.css` holds the
components of the phosphor layer, and `fonts.css` plus `fonts/` hold the OFL-1.1 WOFF2 font set.
`devops design export` writes all of them to a directory, so no site copies a variable or fetches
fonts from an outside origin. With a hosted service, it writes the stylesheet of that service and no
other file (#12143).
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Final

from devops_cli.design.hosted import HOSTED_UIS, HostedService, hosted_css
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.output.file_writer import write_text_file

# The token CSS files in cascade order: a page loads them in this order.
TOKEN_CSS_FILES: Final[tuple[str, ...]] = (
    "tokens-base.css",
    "tokens-light.css",
    "tokens-dark.css",
    "tokens-dark-explicit.css",
)
PHOSPHOR_CSS_FILE: Final[str] = "phosphor.css"
# The page frame of a site of the Vue renderer. It is not a file of an export: only
# `docs_site_css` reads it.
DOCS_SITE_CSS_FILE: Final[str] = "docs-site.css"
# The five CSS files of the design base, in the order in which a page loads them.
EXPORT_FILES: Final[tuple[str, ...]] = (*TOKEN_CSS_FILES, PHOSPHOR_CSS_FILE)
FONT_CSS_FILE: Final[str] = "fonts.css"
FONT_DIR: Final[str] = "fonts"
FONT_LICENSE_FILE: Final[str] = "OFL.txt"
FONT_FILES: Final[tuple[str, ...]] = (
    "source-serif-4-latin-400-normal.woff2",
    "source-serif-4-latin-600-normal.woff2",
    "source-serif-4-latin-400-italic.woff2",
    "source-sans-3-latin-400-normal.woff2",
    "source-sans-3-latin-600-normal.woff2",
    "source-code-pro-latin-400-normal.woff2",
    "source-code-pro-latin-600-normal.woff2",
    FONT_LICENSE_FILE,
)
FONT_EXPORT_PATHS: Final[tuple[str, ...]] = (
    FONT_CSS_FILE,
    *(f"{FONT_DIR}/{name}" for name in FONT_FILES),
)
ALL_EXPORT_FILES: Final[tuple[str, ...]] = (*EXPORT_FILES, *FONT_EXPORT_PATHS)
# The service of each hosted stylesheet, by the name of its file.
_HOSTED_CSS_FILES: Final[dict[str, HostedService]] = {
    f"{service}.css": service for service in HOSTED_UIS
}
_HAND_WRITTEN_DIR: Final[str] = "css"


def export_files(service: HostedService | None = None) -> tuple[str, ...]:
    """The files of one export: the stylesheet of `service`, or `ALL_EXPORT_FILES` with no
    service."""
    return ALL_EXPORT_FILES if service is None else (f"{service}.css",)


def export_text(name: str) -> str:
    """The text of one CSS file of an export as the package holds it."""
    if name in _HOSTED_CSS_FILES:
        return hosted_css(_HOSTED_CSS_FILES[name])
    root = files("devops_cli.design")
    if name in TOKEN_CSS_FILES or name == FONT_CSS_FILE:
        source = root.joinpath(name)
    else:
        source = root / _HAND_WRITTEN_DIR / name
    return source.read_text(encoding="utf-8")


def export_bytes(rel_path: str) -> bytes:
    """The raw bytes of one file of `export_files`."""
    root = files("devops_cli.design")
    if rel_path.startswith(f"{FONT_DIR}/"):
        return root.joinpath(FONT_DIR, rel_path.removeprefix(f"{FONT_DIR}/")).read_bytes()
    return export_text(rel_path).encode("utf-8")


def phosphor_css() -> str:
    """The token CSS layers in cascade order, then the components of the phosphor layer."""
    return "\n".join(export_text(name) for name in EXPORT_FILES)


def docs_site_css() -> str:
    """The stylesheet of a site of the Vue renderer: the token layers and the components of the
    phosphor layer, then the page frame of `css/docs-site.css` (docs/DESIGN.md, "Rules for each
    target")."""
    frame = files("devops_cli.design") / _HAND_WRITTEN_DIR / DOCS_SITE_CSS_FILE
    return "\n".join((phosphor_css(), frame.read_text(encoding="utf-8")))


def export_paths(out_dir: Path, service: HostedService | None = None) -> list[Path]:
    """The path of each file of `export_files` in `out_dir`, refused when `out_dir` exists and is
    not a directory."""
    if out_dir.exists() and not out_dir.is_dir():
        raise ValidationError(MESSAGES.design.export_not_a_directory.format(path=out_dir))
    return [out_dir / rel for rel in export_files(service)]


def export_css(out_dir: Path, service: HostedService | None = None) -> list[Path]:
    """Write each file of `export_files` to `out_dir`."""
    written: list[Path] = []
    for rel, path in zip(export_files(service), export_paths(out_dir, service), strict=True):
        if rel.startswith(f"{FONT_DIR}/"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(export_bytes(rel))
        else:
            write_text_file(path, export_text(rel))
        written.append(path)
    return written


def changed_export_files(out_dir: Path, service: HostedService | None = None) -> list[str]:
    """The relative path of each file of `export_files` that `out_dir` lacks or holds with other
    bytes than the package."""
    export_paths(out_dir, service)
    return [
        rel
        for rel in export_files(service)
        if not (out_dir / rel).is_file() or (out_dir / rel).read_bytes() != export_bytes(rel)
    ]
