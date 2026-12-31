"""Documentation generation and validation CLI commands."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from devops_cli.config.constants import (
    CONST_DOCS_DIR_NAME,
    CONST_PYPROJECT_FILENAME,
)
from devops_cli.config.defaults import (
    DEFAULT_DOCS_DIR,
)
from devops_cli.core.cli import new_typer
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_warning,
    write_stdout,
    write_text_file,
)


class DocsFormat(StrEnum):
    """Supported output formats for `devops docs generate`."""

    MARKDOWN = "markdown"
    JSON = "json"


class DocsCheckFormat(StrEnum):
    """Supported output formats for `devops docs check`."""

    TEXT = "text"
    JSON = "json"


class DocsSiteRenderer(StrEnum):
    """Supported renderers for `devops docs site build`."""

    ZENSICAL = "zensical"
    VUE = "vue"


app = new_typer(
    help=HELP.docs.app,
    no_args_is_help=True,
)
site_app = new_typer(help=HELP.docs.site_app, no_args_is_help=True)
app.add_typer(site_app, name="site")


# =============================================================================
# Helper Utilities
# =============================================================================


def _get_default_docs_dir() -> Path:
    """Find repository docs/ directory."""
    cur = Path(__file__).resolve().parent
    while cur != cur.parent:
        if (cur / CONST_PYPROJECT_FILENAME).exists():
            return cur / CONST_DOCS_DIR_NAME
        cur = cur.parent
    return DEFAULT_DOCS_DIR


# =============================================================================
# Command: generate
# =============================================================================


@app.command(name="generate")
@dry_run_class("no-external-request")
def generate(
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            "-o",
            help=HELP.docs.output_dir,
        ),
    ] = None,
    format_type: Annotated[
        DocsFormat,
        typer.Option(
            "--format",
            "-f",
            help=HELP.options.format_type,
            case_sensitive=False,
        ),
    ] = DocsFormat.MARKDOWN,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help=HELP.docs.check,
        ),
    ] = False,
) -> None:
    """Generate comprehensive Markdown or JSON documentation for all CLI commands and tools."""
    target_dir = (output_dir or _get_default_docs_dir()).resolve()
    from devops_cli.docs.generator import DocGenerator

    generator = DocGenerator()

    if format_type.lower() == "json":
        json_data = generator.to_json_dict()
        out_json = json.dumps(json_data, indent=2)
        if output_dir is None:
            write_stdout(f"{out_json}\n")
            return
        json_file = target_dir / "cli_schema.json"
        if check:
            if not json_file.exists() or json_file.read_text(encoding="utf-8") != out_json:
                print_error(MESSAGES.docs.docs_outdated.format(path=json_file), prefix=False)
                raise typer.Exit(1)
            print_success(MESSAGES.docs.docs_up_to_date, prefix=False)
            return

        write_text_file(json_file, out_json)
        print_success(MESSAGES.docs.generated_file.format(path=json_file), prefix=False)
        return

    if format_type.lower() != "markdown":
        print_error(MESSAGES.docs.unsupported_format.format(format=format_type), prefix=False)
        raise typer.Exit(1)

    if check:
        ok, defects = generator.check_docs(target_dir)
        if not ok:
            for defect in defects:
                print_error(defect.message, prefix=False)
            print_error(MESSAGES.docs.check_failed, prefix=False)
            raise typer.Exit(1)
        print_success(MESSAGES.docs.docs_up_to_date, prefix=False)
        return

    print_info(
        MESSAGES.docs.generating_docs.format(output_dir=f"[accent]{target_dir}[/accent]"),
        prefix=False,
    )
    written = generator.write_all_docs(target_dir)
    for path in written:
        print_success(MESSAGES.docs.generated_file.format(path=path), prefix=False)


# =============================================================================
# Command: check
# =============================================================================


@app.command(name="check")
@dry_run_class("no-external-request")
def check(
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            "-o",
            help=HELP.docs.output_dir,
        ),
    ] = None,
    format_type: Annotated[
        DocsCheckFormat,
        typer.Option(
            "--format",
            "-f",
            help=HELP.docs.check_format,
            case_sensitive=False,
        ),
    ] = DocsCheckFormat.TEXT,
) -> None:
    """Check that the generated documentation is up to date with the codebase."""
    target_dir = (output_dir or _get_default_docs_dir()).resolve()
    from devops_cli.docs.defects import DOCS_CHECK_DOCUMENT_VERSION, DocsCheckDocument
    from devops_cli.docs.generator import DocGenerator

    generator = DocGenerator()
    ok, defects = generator.check_docs(target_dir)
    if format_type == DocsCheckFormat.JSON:
        document = DocsCheckDocument(version=DOCS_CHECK_DOCUMENT_VERSION, defects=defects)
        write_stdout(f"{document.model_dump_json(indent=2)}\n")
        if not ok:
            raise typer.Exit(1)
        return
    if not ok:
        for defect in defects:
            print_error(defect.message, prefix=False)
        print_error(MESSAGES.docs.check_failed, prefix=False)
        raise typer.Exit(1)
    print_success(MESSAGES.docs.docs_up_to_date, prefix=False)


# =============================================================================
# Command: site build
# =============================================================================


@site_app.command(name="build", help=HELP.docs.site_build)
@dry_run_class("request-plan")
def site_build(
    strict: Annotated[bool, typer.Option("--strict", help=HELP.docs.site_strict)] = False,
    serve: Annotated[bool, typer.Option("--serve", help=HELP.docs.site_serve)] = False,
    root: Annotated[Path, typer.Option("--root", "-r", help=HELP.docs.site_root)] = Path("."),
    project_review_url: Annotated[
        str | None, typer.Option("--project-review-url", help=HELP.docs.site_project_review_url)
    ] = None,
    renderer: Annotated[
        DocsSiteRenderer,
        typer.Option("--renderer", help=HELP.docs.site_renderer, case_sensitive=False),
    ] = DocsSiteRenderer.ZENSICAL,
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help=HELP.docs.site_output)
    ] = None,
    site_title: Annotated[
        str | None, typer.Option("--site-title", help=HELP.docs.site_title)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.docs.site_dry_run)] = False,
) -> None:
    """Build the docs site with Zensical or Vue/Hummingbird/OpenUI."""
    from datetime import UTC, datetime

    from devops_cli.dry_run import is_dry_run, render_dry_run_result

    if dry_run or is_dry_run():
        from devops_cli.docs.site import library_install

        install = library_install(root.resolve())
        render_dry_run_result(
            command="docs site build",
            action=f"stage and build the docs site with the {renderer.value} renderer",
            target=str(root.resolve()),
            details={"requests": [" ".join(install)] if install else []},
        )
        return

    if renderer == DocsSiteRenderer.VUE:
        from devops_cli.docs.vue_pages import build_vue_docs_site

        report = build_vue_docs_site(
            root.resolve(),
            output_dir=output,
            strict=strict,
            built_at=datetime.now(UTC),
            project_review_url=project_review_url,
            site_title=site_title,
        )
    else:
        from devops_cli.docs.site import build_site

        report = build_site(
            root.resolve(),
            strict=strict,
            serve=serve,
            built_at=datetime.now(UTC),
            project_review_url=project_review_url,
        )
    if report.defects is None:
        return
    for page in report.defects.outside_nav:
        print_warning(MESSAGES.docs.site_outside_nav.format(page=page), safe=True)
    for page in report.defects.without_build_commit:
        print_warning(MESSAGES.docs.site_without_build_commit.format(page=page), safe=True)
    for finding in report.defects.raw_html:
        print_warning(
            MESSAGES.docs.site_raw_html.format(
                page=finding.page, line=finding.line, tag=finding.tag
            ),
            safe=True,
        )
    for anchor in report.defects.missing_anchors:
        print_warning(
            MESSAGES.docs.site_missing_anchor.format(
                page=anchor.page, line=anchor.line, link=anchor.link
            ),
            safe=True,
        )
    for link in report.defects.malformed_links:
        print_warning(
            MESSAGES.docs.site_malformed_link.format(page=link.page, link=link.link), safe=True
        )
    print_success(
        MESSAGES.docs.site_built.format(
            pages=report.built_pages,
            site_dir=report.staged.site_dir,
            version=report.build.version,
            commit=report.build.short_commit,
            links=report.staged.rewritten_links,
        ),
        prefix=False,
    )
