"""`devops design export` writes the built CSS of the design base from package data, and its
option `--check` names each file of an export that differs from the package data (#10917)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.design.export import (
    ALL_EXPORT_FILES,
    EXPORT_FILES,
    FONT_CSS_FILE,
    FONT_DIR,
    FONT_FILES,
    changed_export_files,
    export_bytes,
    export_css,
)
from devops_cli.design.hosted import HOSTED_UIS
from devops_cli.exceptions.validation import ValidationError
from tests.support.design_tokens import PACKAGE_DESIGN_DIR


def _package_text(name: str) -> str:
    folder = PACKAGE_DESIGN_DIR / "css" if name == "phosphor.css" else PACKAGE_DESIGN_DIR
    return (folder / name).read_text(encoding="utf-8")


def test_export_writes_the_four_token_files_and_the_component_stylesheet(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    out = tmp_path / "design-css"

    result = cli("design", "export", "--out", str(out))

    assert (result.exit_code, sorted(path.name for path in out.iterdir())) == (
        0,
        [
            "fonts",
            "fonts.css",
            "phosphor.css",
            "tokens-base.css",
            "tokens-dark-explicit.css",
            "tokens-dark.css",
            "tokens-light.css",
        ],
    )
    assert {name: (out / name).read_text(encoding="utf-8") for name in EXPORT_FILES} == {
        name: _package_text(name) for name in EXPORT_FILES
    }
    assert sorted(path.name for path in (out / FONT_DIR).iterdir()) == sorted(FONT_FILES)
    assert (out / FONT_CSS_FILE).read_text(encoding="utf-8") == (
        PACKAGE_DESIGN_DIR / FONT_CSS_FILE
    ).read_text(encoding="utf-8")
    assert {f"{FONT_DIR}/{name}": (out / FONT_DIR / name).read_bytes() for name in FONT_FILES} == {
        f"{FONT_DIR}/{name}": export_bytes(f"{FONT_DIR}/{name}") for name in FONT_FILES
    }
    assert [line for line in result.output.splitlines() if "phosphor.css" in line] != []


def test_check_detects_changed_woff2_and_local_font_urls(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """Flipping one byte of an exported WOFF2 fails `--check`, and `fonts.css` stays local."""
    import re

    out = tmp_path / "design-css"
    export_css(out)
    fonts_css = (out / FONT_CSS_FILE).read_text(encoding="utf-8")
    urls = re.findall(r'url\("([^"]+)"\)', fonts_css)
    assert len(urls) == 7
    for url in urls:
        assert not url.startswith(("http://", "https://"))
        assert (out / url).is_file()
    for family in ("Source Serif 4", "Source Sans 3", "Source Code Pro"):
        assert f'font-family: "{family}"' in fonts_css
    assert "font-style: italic;" in fonts_css

    target = out / FONT_DIR / FONT_FILES[0]
    raw = bytearray(target.read_bytes())
    raw[0] ^= 0xFF
    target.write_bytes(bytes(raw))

    result = cli("design", "export", "--check", "--out", str(out))

    assert result.exit_code == 1
    assert FONT_FILES[0] in result.output
    assert f"{FONT_DIR}/{FONT_FILES[0]}" in ALL_EXPORT_FILES


def test_a_dry_run_names_each_file_and_writes_none(cli: Callable[..., Any], tmp_path: Path) -> None:
    out = tmp_path / "design-css"

    result = cli("--dry-run", "design", "export", "--out", str(out))

    assert (result.exit_code, out.exists()) == (0, False)
    assert [name for name in EXPORT_FILES if name not in result.output] == []


def test_check_passes_on_a_current_export_and_writes_no_file(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    out = tmp_path / "design-css"
    export_css(out)
    written = {path.name: path.stat().st_mtime_ns for path in out.iterdir()}

    result = cli("design", "export", "--check", "--out", str(out))

    assert (result.exit_code, {path.name: path.stat().st_mtime_ns for path in out.iterdir()}) == (
        0,
        written,
    )


def test_check_fails_and_names_each_file_that_differs(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """A changed file and a missing file each differ from the package data. The check does not
    repair them."""
    out = tmp_path / "design-css"
    export_css(out)
    (out / "tokens-light.css").write_text(":root {}\n", encoding="utf-8")
    (out / "phosphor.css").unlink()

    result = cli("design", "export", "--check", "--out", str(out))

    assert (result.exit_code, changed_export_files(out)) == (
        1,
        ["tokens-light.css", "phosphor.css"],
    )
    assert "tokens-light.css" in result.output
    assert "phosphor.css" in result.output
    assert "tokens-base.css" not in result.output
    assert (out / "tokens-light.css").read_text(encoding="utf-8") == ":root {}\n"


def test_check_names_a_file_that_holds_no_text(cli: Callable[..., Any], tmp_path: Path) -> None:
    """A file that is not UTF-8 text differs from the package data, as each other changed file."""
    out = tmp_path / "design-css"
    export_css(out)
    (out / "phosphor.css").write_bytes(b"\xff\xfe\x00")

    result = cli("design", "export", "--check", "--out", str(out))

    assert (result.exit_code, changed_export_files(out)) == (1, ["phosphor.css"])
    assert str(out / "phosphor.css") in result.output.replace("\n", "")


def test_export_refuses_a_target_that_is_a_file(tmp_path: Path) -> None:
    target = tmp_path / "design-css"
    target.write_text("", encoding="utf-8")

    with pytest.raises(ValidationError) as refused:
        export_css(target)

    assert (refused.value.error_code, refused.value.exit_code, refused.value.message) == (
        "VALIDATION_ERROR",
        1,
        f"{target} is not a directory. Give --out a directory.",
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(("design", "export"), id="export"),
        pytest.param(("design", "export", "--check"), id="check"),
        pytest.param(("--dry-run", "design", "export"), id="dry-run"),
    ],
)
def test_each_form_of_the_command_refuses_a_target_that_is_a_file(
    cli: Callable[..., Any], tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    target = tmp_path / "design-css"
    target.write_text("kept", encoding="utf-8")

    result = cli(*arguments, "--out", str(target))

    assert (result.exit_code, target.read_text(encoding="utf-8")) == (1, "kept")
    assert "is not a directory" in result.output.replace("\n", " ")
    assert "Would write" not in result.output


@pytest.mark.parametrize("service", HOSTED_UIS)
def test_a_service_export_writes_only_its_stylesheet_and_passes_the_check(
    cli: Callable[..., Any], tmp_path: Path, service: str
) -> None:
    out = tmp_path / "hosted-css"
    arguments = ("design", "export", "--service", service, "--out", str(out))

    written = cli(*arguments)
    checked = cli(*arguments, "--check")

    assert (written.exit_code, checked.exit_code) == (0, 0), checked.output
    assert {path.name: path.read_bytes() for path in out.iterdir()} == {
        f"{service}.css": (PACKAGE_DESIGN_DIR / "hosted" / f"{service}.css").read_bytes()
    }


@pytest.mark.parametrize("service", HOSTED_UIS)
def test_a_service_check_names_a_stylesheet_with_one_other_byte(
    cli: Callable[..., Any], tmp_path: Path, service: str
) -> None:
    """The check does not repair the file. Its output gives the command that does."""
    target = tmp_path / f"{service}.css"
    arguments = ("design", "export", "--service", service, "--out", str(tmp_path))
    cli(*arguments)
    changed = bytearray(target.read_bytes())
    changed[-1] ^= 0x01
    target.write_bytes(changed)

    result = cli(*arguments, "--check")

    output = " ".join(result.output.split())
    assert (result.exit_code, target.read_bytes()) == (1, bytes(changed))
    assert target.name in output
    assert f"devops design export --service {service} --out <dir>" in output


def test_a_dry_run_of_a_service_export_names_its_stylesheet_and_no_other_file(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    out = tmp_path / "hosted-css"

    result = cli("--dry-run", "design", "export", "--service", "argocd", "--out", str(out))

    assert (result.exit_code, out.exists()) == (0, False)
    assert result.output.count("Would write") == 1
    assert "argocd.css" in result.output


def test_export_refuses_a_service_with_no_stylesheet(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """The message names the services that have one, and no file is written."""
    out = tmp_path / "hosted-css"

    result = cli("design", "export", "--service", "grafana", "--out", str(out))

    assert (result.exit_code, out.exists()) == (2, False)
    assert [service for service in HOSTED_UIS if f"'{service}'" not in result.output] == []
