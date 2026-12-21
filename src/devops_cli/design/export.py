"""The CSS files that another repository takes from the design base (docs/DESIGN.md, "Use the
CSS in another repository", #10917).

Style Dictionary builds the four token files into this package, and `css/phosphor.css` holds the
components of the phosphor layer. `devops design export` writes the five files to a directory, so
no site copies a variable by hand.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Final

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
# The files of an export, in the order in which a page loads them.
EXPORT_FILES: Final[tuple[str, ...]] = (*TOKEN_CSS_FILES, PHOSPHOR_CSS_FILE)
_HAND_WRITTEN_DIR: Final[str] = "css"


def export_text(name: str) -> str:
    """The text of one file of `EXPORT_FILES` as the package holds it."""
    root = files("devops_cli.design")
    source = root.joinpath(name) if name in TOKEN_CSS_FILES else root / _HAND_WRITTEN_DIR / name
    return source.read_text(encoding="utf-8")


def phosphor_css() -> str:
    """The token CSS layers in cascade order, then the components of the phosphor layer."""
    return "\n".join(export_text(name) for name in EXPORT_FILES)


def _directory(out_dir: Path) -> Path:
    """`out_dir`, refused when the path exists and is not a directory."""
    if out_dir.exists() and not out_dir.is_dir():
        raise ValidationError(MESSAGES.design.export_not_a_directory.format(path=out_dir))
    return out_dir


def export_css(out_dir: Path) -> list[Path]:
    """Write each file of `EXPORT_FILES` to `out_dir` and return the paths."""
    target = _directory(out_dir)
    return [write_text_file(target / name, export_text(name)) for name in EXPORT_FILES]


def changed_export_files(out_dir: Path) -> list[str]:
    """The name of each file of `EXPORT_FILES` that `out_dir` lacks or holds with another text
    than the package."""
    target = _directory(out_dir)
    return [
        name
        for name in EXPORT_FILES
        if not (target / name).is_file()
        or (target / name).read_text(encoding="utf-8") != export_text(name)
    ]
