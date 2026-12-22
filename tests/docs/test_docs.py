"""Tests for automated documentation generation and validation engine."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import click
import pytest
import typer
from syrupy.assertion import SnapshotAssertion
from typer.core import TyperGroup
from typer.testing import CliRunner

from devops_cli.commands.docs import app as docs_app
from devops_cli.docs.generator import (
    CommandDoc,
    CommandGroupDoc,
    DocGenerator,
    MCPToolDoc,
    ParamDoc,
)
from devops_cli.telemetry.instruments import INSTRUMENTS
from devops_cli.telemetry.semconv import load_genai_snapshot
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.live("git")


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def generator() -> DocGenerator:
    return DocGenerator()


def test_doc_generator_introspect_type_formatting(generator: DocGenerator) -> None:
    import io

    opt_choice = click.Option(["--choice"], type=click.Choice(["x", "y"]))
    assert generator.introspect_param(opt_choice).type_name == "choice (x|y)"

    opt_int = click.Option(["--count"], type=click.INT)
    assert generator.introspect_param(opt_int).type_name == "integer"

    opt_float = click.Option(["--rate"], type=click.FLOAT)
    assert generator.introspect_param(opt_float).type_name == "float"

    opt_bool = click.Option(["--flag"], is_flag=True)
    assert generator.introspect_param(opt_bool).type_name == "boolean"

    app = typer.Typer()

    @app.command()
    def sample_cmd(
        p: Path,
        f: typer.FileText,
        s: str,
        i: int,
        fl: float,
        b: bool,
    ) -> None:
        pass

    cmd = typer.main.get_command(app)
    params = {p.name: p for p in cmd.params}
    assert generator.introspect_param(params["p"]).type_name == "path"
    assert generator.introspect_param(params["f"]).type_name == "filename"
    assert generator.introspect_param(params["s"]).type_name == "string"
    assert generator.introspect_param(params["i"]).type_name == "integer"
    assert generator.introspect_param(params["fl"]).type_name == "float"
    assert generator.introspect_param(params["b"]).type_name == "boolean"

    class MockParamNoAnn:
        name = "mock_no_ann"
        type_descriptor = None
        annotation = None

    assert generator.introspect_param(MockParamNoAnn()).type_name == "string"

    class MockParamIO:
        name = "mock_io"
        type_descriptor = None
        annotation = io.StringIO

    assert generator.introspect_param(MockParamIO()).type_name == "filename"

    class MockParamUnknown:
        name = "mock_dict"
        type_descriptor = None
        annotation = dict

    assert generator.introspect_param(MockParamUnknown()).type_name == "string"


def test_doc_generator_introspect_param(generator: DocGenerator) -> None:
    opt = click.Option(
        ["--test-opt", "-t"],
        type=click.STRING,
        default="hello",
        help="A test option.",
        envvar="DEVOPS_TEST_OPT",
    )
    param_doc = generator.introspect_param(opt)
    assert param_doc.name == "test_opt"
    assert param_doc.kind == "option"
    assert "--test-opt" in param_doc.flags
    assert "-t" in param_doc.flags
    assert param_doc.type_name == "string"
    assert param_doc.default == "hello"
    assert param_doc.description == "A test option."
    assert param_doc.envvar == "DEVOPS_TEST_OPT"

    arg = click.Argument(["target"], type=click.Path(), required=True)
    arg_doc = generator.introspect_param(arg)
    assert arg_doc.name == "target"
    assert arg_doc.kind == "argument"
    assert arg_doc.required is True
    assert arg_doc.type_name == "path"


def test_doc_generator_introspect_command(generator: DocGenerator) -> None:
    @click.command("sample", help="Sample command description.")
    @click.option("--count", type=click.INT, default=1, help="Count of items.")
    @click.argument("name", type=click.STRING)
    def sample_cmd(name: str, count: int) -> None:
        pass

    doc = generator.introspect_command(sample_cmd, parent_path="devops test")
    assert doc.name == "sample"
    assert doc.full_path == "devops test sample"
    assert "Sample command description." in doc.description
    assert len(doc.params) == 2
    assert doc.is_group is False
    assert "devops test sample [OPTIONS] <name>" in doc.usage


def test_doc_generator_introspect_all_groups(generator: DocGenerator) -> None:
    groups = generator.introspect_all_groups()
    assert len(groups) >= 15
    group_names = [g.name for g in groups]
    assert "repos" in group_names
    assert "ssh" in group_names
    assert "k8s" in group_names
    assert "config" in group_names
    assert "docs" in group_names
    assert "test" in group_names


def test_doc_generator_introspect_env_vars(generator: DocGenerator) -> None:
    specs = generator.introspect_env_vars()
    assert len(specs) >= 20
    var_names = [s.env_var for s in specs]
    assert "DEVOPS_CLI_CONFIG" in var_names
    assert "DEVOPS_CLI_GRAFANA_TOKEN" in var_names


def test_doc_generator_introspect_mcp_tools(generator: DocGenerator) -> None:
    tools = generator.introspect_mcp_tools()
    assert len(tools) >= 10
    tool_names = [t.name for t in tools]
    assert "repos_list" in tool_names
    assert "review_path" in tool_names


def test_fetch_mcp_tools_uses_no_thread_pool_executor(
    generator: DocGenerator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`DocGenerator._fetch_mcp_tools` uses `asyncio.run` without creating a `ThreadPoolExecutor` (#8512)."""
    import concurrent.futures

    class _ForbiddenPool:
        def __init__(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("ThreadPoolExecutor must not be constructed")

    with monkeypatch.context() as mp:
        mp.setattr(concurrent.futures, "ThreadPoolExecutor", _ForbiddenPool)
        tools = generator._fetch_mcp_tools()
    assert len(tools) >= 10


def _dummy_group() -> CommandGroupDoc:
    """A command group with one command that has one flag."""
    return CommandGroupDoc(
        name="dummy",
        module_path="dummy.path",
        summary="Dummy summary",
        description="Dummy long description",
        commands=[
            CommandDoc(
                name="run",
                full_path="devops dummy run",
                summary="Run dummy",
                description="Run dummy detail",
                usage="devops dummy run [OPTIONS]",
                params=[
                    ParamDoc(
                        name="flag",
                        kind="flag",
                        flags=["--flag"],
                        type_name="boolean",
                        description="A flag",
                        default=None,
                        required=False,
                    )
                ],
            )
        ],
    )


def test_render_markdown_and_json(generator: DocGenerator, snapshot: SnapshotAssertion) -> None:
    groups = [_dummy_group()]

    cli_md = generator.render_cli_reference_markdown(groups)
    assert "# DevOps CLI reference" in cli_md

    group_md = generator.render_command_group_markdown(groups[0])
    assert "# `devops dummy`" in group_md

    tools = [
        MCPToolDoc(
            name="test_tool",
            description="A test tool",
            parameters=[{"name": "arg", "type": "string", "required": True, "default": None}],
        )
    ]
    mcp_md = generator.render_mcp_tools_markdown(tools)
    assert "# FastMCP tool catalog" in mcp_md
    assert "### `test_tool`" in mcp_md

    assert {
        "cli_md": cli_md,
        "group_md": group_md,
        "mcp_md": mcp_md,
    } == snapshot

    json_dict = generator.to_json_dict()
    assert "groups" in json_dict
    assert "env_vars" in json_dict
    assert "mcp_tools" in json_dict


def test_the_cli_reference_is_an_index_of_the_group_pages(generator: DocGenerator) -> None:
    """The CLI reference holds one row for each command group, with its one-line help and a link
    to its page, and the command matrix with one row for each command. The full text of a
    command is only on the page of its group (#5163)."""
    page = generator.render_cli_reference_markdown([_dummy_group()])

    rows = [line for line in page.splitlines() if line.startswith("| [")]

    assert (rows, "```" in page, "Run dummy detail" in page, "--flag" in page) == (
        [
            "| [`devops dummy`](commands/dummy.md) | Dummy summary |",
            "| [**dummy**](commands/dummy.md) | `devops dummy run [OPTIONS]` | Run dummy |",
        ],
        False,
        False,
        False,
    )


def test_the_group_page_holds_the_description_of_the_group(generator: DocGenerator) -> None:
    """The page of a group holds the description of the group, which the CLI reference no
    longer holds (#5163)."""
    page = generator.render_command_group_markdown(_dummy_group())

    assert page.splitlines()[:6] == [
        "# `devops dummy`",
        "",
        "Dummy summary",
        "",
        "Dummy long description",
        "",
    ]


def test_devops_docs_has_no_readme_sync() -> None:
    """`devops docs` has no command and no option that writes or checks a block of README.md:
    the command matrix is in the CLI reference (#5163)."""
    group = typer.main.get_command(docs_app)
    assert isinstance(group, TyperGroup)

    names = sorted(
        name
        for command_name, command in group.commands.items()
        for name in (
            command_name,
            *(flag for param in command.params for flag in (*param.opts, *param.secondary_opts)),
        )
        if "readme" in name
    )

    assert names == []


def test_the_mcp_tool_catalog_links_each_tool_to_the_heading_id_that_github_writes(
    generator: DocGenerator,
) -> None:
    """GitHub keeps the underscores of the heading `ai_ask_jev` in its id, so the table links
    to `#ai_ask_jev`, and the link works on github.com and on the docs site (#5152)."""
    tools = [MCPToolDoc(name="ai_ask_jev", description="Ask Jev", parameters=[])]

    rows = generator.render_mcp_tools_markdown(tools).splitlines()

    assert [row for row in rows if row.startswith("| [")] == [
        "| [`ai_ask_jev`](#ai_ask_jev) | - | Ask Jev |"
    ]


def test_write_and_check_docs(generator: DocGenerator, tmp_path: Path) -> None:
    """Write and check docs using a two-entry fixture without introspection or argv checks."""
    fixture_docs = {
        "CLI_REFERENCE.md": "# DevOps CLI reference\n",
        "ENV_VARS.md": "# Configuration environment variables\n",
    }
    written = generator.write_all_docs(tmp_path, docs=fixture_docs)
    ok, errors = generator.check_docs(tmp_path, docs=fixture_docs)
    expected = ("CLI_REFERENCE.md", "ENV_VARS.md")
    assert (
        all((tmp_path / name).exists() for name in expected),
        len(written) == 2,
        ok,
        errors,
    ) == (True, True, True, [])

    # Stale file detection
    (tmp_path / "CLI_REFERENCE.md").write_text("Modified content", encoding="utf-8")
    ok_stale, errors_stale = generator.check_docs(tmp_path, docs=fixture_docs)
    assert ok_stale is False
    assert any("differs from generated content" in e.message for e in errors_stale)

    # Missing file detection
    (tmp_path / "ENV_VARS.md").unlink()
    ok_missing, errors_missing = generator.check_docs(tmp_path, docs=fixture_docs)
    assert ok_missing is False
    assert any("Missing documentation file" in e.message for e in errors_missing)


def test_docs_cli_generate_and_check(runner: CliRunner, tmp_path: Path) -> None:
    res = runner.invoke(docs_app, ["generate", "--output-dir", str(tmp_path)])
    assert res.exit_code == 0
    assert (tmp_path / "CLI_REFERENCE.md").exists()

    # Check command passes
    check_res = runner.invoke(docs_app, ["check", "--output-dir", str(tmp_path)])
    assert check_res.exit_code == 0

    # Generate --check flag
    gen_check_res = runner.invoke(docs_app, ["generate", "--check", "--output-dir", str(tmp_path)])
    assert gen_check_res.exit_code == 0

    # Invalid format error; test_docs_cli_dry_run_and_format_helpers writes the JSON export
    inv_res = runner.invoke(
        docs_app, ["generate", "--format", "xml", "--output-dir", str(tmp_path)]
    )
    assert inv_res.exit_code == 2


def test_docs_cli_generate_and_check_fails_with_message_on_stale(
    runner: CliRunner, tmp_path: Path
) -> None:
    """`devops docs generate --check` prints each defect message rather than `DocDefect(...)` (#9546)."""
    res = runner.invoke(docs_app, ["generate", "--output-dir", str(tmp_path)])
    assert res.exit_code == 0
    (tmp_path / "CLI_REFERENCE.md").write_text("Corrupt", encoding="utf-8")

    check_res = runner.invoke(docs_app, ["generate", "--check", "--output-dir", str(tmp_path)])
    assert check_res.exit_code == 1
    assert "Out-of-date documentation file:" in check_res.output
    assert "DocDefect(" not in check_res.output


def test_docs_cli_check_fails_on_stale(runner: CliRunner, tmp_path: Path) -> None:
    runner.invoke(docs_app, ["generate", "--output-dir", str(tmp_path)])
    (tmp_path / "CLI_REFERENCE.md").write_text("Corrupt", encoding="utf-8")

    res = runner.invoke(docs_app, ["check", "--output-dir", str(tmp_path)])
    assert res.exit_code == 1


def test_one_check_docs_call_introspects_once(generator: DocGenerator, tmp_path: Path) -> None:
    """Verify that a full check_docs call introspects command groups only once: the CLI
    reference, its command matrix and the group pages use the same groups."""
    with (
        patch.object(
            generator, "introspect_all_groups", wraps=generator.introspect_all_groups
        ) as mock_introspect,
        patch.object(generator, "introspect_env_vars", return_value=[]),
        patch.object(generator, "introspect_mcp_tools", return_value=[]),
    ):
        generator.check_docs(tmp_path, check_argv=False, check_paths=False)
        assert mock_introspect.call_count == 1


def test_docs_cli_dry_run_and_format_helpers(runner: CliRunner, tmp_path: Path) -> None:
    """Verify dry-run execution for docs commands and helper formatters."""
    from devops_cli.docs.generator import _clean_text, _format_type
    from devops_cli.dry_run import set_dry_run

    # Format type helper
    assert _format_type(click.FLOAT) == "float"
    assert _format_type(click.BOOL) == "boolean"
    assert _format_type(click.INT) == "integer"
    assert _format_type(click.Choice(["a", "b"])) == "choice (a|b)"
    assert _clean_text("[bold red]Warning[/bold red]") == "Warning"
    assert (
        _clean_text("Clone all repos from a GitHub org into repos/<org>/.")
        == "Clone all repos from a GitHub org into repos/\\<org\\>/."
    )
    assert _clean_text("`devops repos clone-org <org>`") == "`devops repos clone-org <org>`"
    assert (
        _clean_text("Details: <details><summary>Click</summary>text</details> with <placeholder>")
        == "Details: <details><summary>Click</summary>text</details> with \\<placeholder\\>"
    )

    # Dry-run execution runs commands normally as no-external-request
    set_dry_run(True)
    try:
        res_dry = runner.invoke(docs_app, ["generate", "--output-dir", str(tmp_path)])
        assert res_dry.exit_code == 0
        assert (tmp_path / "CLI_REFERENCE.md").exists()

        res_json_dry = runner.invoke(
            docs_app,
            ["generate", "--format", "json", "--output-dir", str(tmp_path)],
        )
        assert res_json_dry.exit_code == 0
        schema = json.loads((tmp_path / "cli_schema.json").read_text(encoding="utf-8"))
        assert "groups" in schema
    finally:
        set_dry_run(False)


def test_clean_text_escapes_a_placeholder_that_holds_a_space() -> None:
    """A placeholder with a space, such as `<data dir>`, becomes text and no raw HTML tag (#10979)."""
    from devops_cli.docs.generator import _clean_text

    assert (
        _clean_text("stay in <data dir>/infra/<owner>/.")
        == "stay in \\<data dir\\>/infra/\\<owner\\>/."
    )
    assert _clean_text("project-review/<window id> under") == "project-review/\\<window id\\> under"


@pytest.mark.parametrize(
    "option",
    [
        click.Option(["--api-key"], default="secret_live_api_key_12345", help="API secret token."),
        click.Option(["--auth"], default="ghp_token_xyz", envvar="DEVOPS_AUTH_TOKEN"),
        click.Option(["--api-token"], default="abc"),
        click.Option(["--password"], default="x"),
        click.Option(["--api-key"], default="sk-123"),
        click.Option(["--apikey"], default="sk-123"),
        click.Option(["--secret-id"], default="abc"),
        click.Option(["--endpoint"], default="abc", envvar="DEVOPS_CLI_CLIENT_SECRET"),
        click.Option(["--pin"], default="1234", hide_input=True),
        click.Option(["--pin"], type=click.INT, default=1234, hide_input=True),
    ],
    ids=[
        "api-key",
        "envvar-token",
        "api-token",
        "password",
        "api-key-short",
        "apikey",
        "secret-id",
        "envvar-secret",
        "hide-input",
        "hide-input-int",
    ],
)
def test_doc_generator_masks_sensitive_param_defaults(
    generator: DocGenerator, option: click.Option
) -> None:
    """A text default is masked when the option's name or envvar names a credential, word by word,
    or when the option hides its input, Click's own marker for a secret, whatever its type."""
    assert generator.introspect_param(option).default == "<masked>"


@pytest.mark.parametrize(
    ("option", "shown"),
    [
        (click.Option(["--port"], type=click.INT, default=8080), "8080"),
        (click.Option(["--max-tokens"], type=click.INT, default=200), "200"),
        (click.Option(["--valkey-port"], type=click.INT, default=6379), "6379"),
        (click.Option(["--key-size", "-k"], type=click.INT, default=4096), "4096"),
        (click.Option(["--max-tokens-increase"], type=click.FLOAT, default=0.2), "0.2"),
        (click.Option(["--secret-name"], default="homelab-tls"), "homelab-tls"),
        (
            click.Option(
                ["--token-file"],
                type=click.Path(path_type=Path),
                default=Path("/etc/devops-cli/token"),
            ),
            "/etc/devops-cli/token",
        ),
        (click.Option(["--show-password/--hide-password"], default=True), "True"),
    ],
    ids=[
        "port",
        "max-tokens",
        "valkey-port",
        "key-size",
        "max-tokens-increase",
        "secret-name",
        "token-path",
        "password-switch",
    ],
)
def test_doc_generator_shows_defaults_that_are_not_credentials(
    generator: DocGenerator, option: click.Option, shown: str
) -> None:
    """A number, a boolean or a path cannot be a credential, and a credential word inside another
    word (MAX_TOKENS, VALKEY_PORT, KEY_SIZE) or before NAME names no credential (#956)."""
    assert generator.introspect_param(option).default == shown


def test_doc_generator_renders_an_on_off_pair_as_two_switches(generator: DocGenerator) -> None:
    """`--rootless/--root` is one boolean with an off switch, not two aliases: `--root` turns the
    UID/GID mapping off. The table shows the pair apart from comma-joined aliases (#956)."""
    pair = generator.introspect_param(
        click.Option(["--rootless/--root"], default=True, help="Run as the host user.")
    )
    aliased = generator.introspect_param(click.Option(["--key-size", "-k"], default=2048))
    lines: list[str] = []
    generator._render_command_markdown(
        CommandDoc(
            name="run",
            full_path="devops docker run",
            summary="",
            description="",
            usage="devops docker run [OPTIONS]",
            params=[pair, aliased],
        ),
        lines,
    )
    rendered = "\n".join(lines)

    assert (
        pair.flags,
        pair.off_flags,
        aliased.off_flags,
        "| `--rootless` / `--root` | `boolean` | `True` |" in rendered,
        "`--rootless`, `--root`" in rendered,
        "| `--key-size`, `-k` |" in rendered,
    ) == (["--rootless"], ["--root"], [], True, False, True)


def test_doc_generator_introspect_single_group_untrusted_prefix_rejected(
    generator: DocGenerator,
) -> None:
    """_introspect_single_group must reject module paths outside devops_cli.commands."""
    untrusted_res = generator._introspect_single_group(
        name="malicious",
        module_path="os.system",
        summary="Untrusted module",
    )
    assert untrusted_res is None


def test_doc_generator_configuration_docs(generator: DocGenerator) -> None:
    """Verify programmatic generation of CONFIGURATION.md from Pydantic settings."""
    content = generator.generate_configuration_docs()
    assert "# DevOps CLI configuration reference" in content
    assert "SSH Configuration" in content or "ssh" in content.lower()
    assert "Telemetry Configuration" in content or "telemetry" in content.lower()
    assert "AI Configuration" in content or "ai" in content.lower()
    assert "DEVOPS_CLI_" in content
    assert "| Option | Type | Default | Environment Variable | Description |" in content


def test_the_generated_pages_name_each_accepted_reasoning_effort(
    generator: DocGenerator,
) -> None:
    """Verify `CONFIGURATION.md` and `ENV_VARS.md` name each level of
    `openai.types.shared.ReasoningEffort`, so a user reads the accepted values of a reasoning
    effort setting (#9465)."""
    from typing import get_args

    from openai.types.shared import ReasoningEffort

    from devops_cli.config.env import get_all_env_var_specs

    levels = get_args(get_args(ReasoningEffort)[0])
    configuration = generator.generate_configuration_docs()
    env_vars = generator.render_env_vars_markdown(get_all_env_var_specs())

    assert (
        all(level in configuration for level in levels),
        all(level in env_vars for level in levels),
    ) == (True, True)


def test_the_configuration_page_names_the_generate_command(generator: DocGenerator) -> None:
    """The configuration page names the command that makes a credential which no person chooses,
    and the command that writes the cluster Secrets that read it (#3998)."""
    content = generator.generate_configuration_docs()
    assert "`devops config set <key> --generate`" in content
    assert "`devops k8s push-secrets`" in content


def test_configuration_and_telemetry_docs_name_the_telemetry_variables_that_work(
    generator: DocGenerator,
) -> None:
    """The telemetry rows name the registered `DEVOPS_CLI_TELEMETRY_*` variables, and the tracing
    reference names no variable devops-cli stopped reading (#956)."""
    configuration = generator.generate_configuration_docs().splitlines()
    telemetry = generator.generate_telemetry_docs()
    rows = {
        row.split(" | ")[0]: row
        for row in configuration[configuration.index("## Telemetry & metrics (`telemetry`)") :]
        if row.startswith("| `")
    }

    assert (
        "`DEVOPS_CLI_TELEMETRY_ENABLED`" in rows["| `enabled`"],
        "`DEVOPS_CLI_TELEMETRY_ENDPOINT`" in rows["| `endpoint`"],
        "`DEVOPS_CLI_TELEMETRY_ENDPOINT`" in telemetry,
        "`OTEL_EXPORTER_OTLP_ENDPOINT`" in telemetry,
        "DEVOPS_CLI_OTEL_ENDPOINT" in telemetry,
    ) == (True, True, True, True, False)


def test_doc_generator_error_catalog_docs(generator: DocGenerator) -> None:
    """Verify programmatic generation of ERRORS.md from DevOpsCLIError hierarchy."""
    content = generator.generate_error_catalog_docs()
    assert "# DevOps CLI exit code & error catalog" in content
    assert "VALIDATION_ERROR" in content or "CONFIGURATION_ERROR" in content
    assert "| Error Code | Exit Code | Domain | Description |" in content
    assert "SSRF_BLOCKED" in content or "CONFIGURATION_ERROR" in content


def test_error_catalog_lists_every_exit_status_constant(generator: DocGenerator) -> None:
    """Standard Process Exit Codes table covers every CONST_EXIT_* constant (#8547)."""
    from devops_cli.config import constants

    expected_constants = {
        name: value
        for name, value in vars(constants).items()
        if name.startswith("CONST_EXIT_") and isinstance(value, int)
    }
    content = generator.generate_error_catalog_docs()
    section = content.split("## Standard process exit codes", 1)[1].split("\n---\n", 1)[0]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        if line.startswith("| `"):
            cells = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
            if len(cells) >= 3:
                rows[cells[1]] = line

    missing = sorted(name for name in expected_constants if name not in rows)
    assert not missing, f"Missing CONST_EXIT_* rows in Standard Process Exit Codes: {missing}"
    for name, value in expected_constants.items():
        assert f"| `{value}` | `{name}` |" in rows[name]
    assert "retry" in rows["CONST_EXIT_TEMPFAIL"].lower()


def test_doc_generator_telemetry_docs(generator: DocGenerator) -> None:
    """Verify programmatic generation of TELEMETRY.md from OpenTelemetry & metrics."""
    content = generator.generate_telemetry_docs()
    assert "# DevOps CLI telemetry & distributed tracing reference" in content
    assert "OpenTelemetry" in content
    assert "devops_cli_" in content
    assert "| Metric Name | Type | Unit | Description |" in content
    # The table lists the metrics devops-cli sends, and only those (#564).
    listed = {line.split("`")[1] for line in content.splitlines() if line.startswith("| `")}
    assert listed == {i.name for i in INSTRUMENTS}
    # The Service and a workstation send the traffic gauges, and the Service's token asks for
    # Administration read. The text says so once, not in each of the six rows (#2752, #4757).
    assert (
        content.count("`devops gh metrics --emit-telemetry`"),
        content.count("each installation token of the Service asks for it"),
        content.count("The roadmap Service sends none"),
    ) == (1, 1, 0)
    # The LLM span section names the GenAI conventions commit the snapshot pins (#588).
    pinned = load_genai_snapshot()["source"]["commit"]
    assert ("## LLM span attributes" in content, f"`{pinned}`" in content) == (True, True)


def test_telemetry_docs_name_the_linked_tracing_heading_without_an_ampersand(
    generator: DocGenerator,
) -> None:
    """The heading that docs/ROADMAP_WORKFLOW.md links is the same anchor on GitHub and on the
    docs site, so it has no ampersand: GitHub gives `--` for it and the site gives `-` (#9502)."""
    content = generator.generate_telemetry_docs()
    assert "\n## Distributed tracing and W3C context propagation\n" in content
    assert "Tracing & W3C" not in content


def test_telemetry_docs_keep_instance_id_rule_without_stale_job_list(
    generator: DocGenerator,
) -> None:
    """TELEMETRY.md states the instance-id concurrency rule without a stale CronJob list (#8442)."""
    content = generator.generate_telemetry_docs()

    assert (
        "need different `service.instance.id` values" in content,
        "OTEL_RESOURCE_ATTRIBUTES" in content,
        "k8s/devops/" in content,
        "Both CronJob templates" in content,
        "cronjob" in content.lower(),
        "devops-cli-job" in content,
    ) == (True, True, True, False, False, False)


def test_telemetry_docs_state_metric_series_budget_and_failures_labels(
    generator: DocGenerator,
) -> None:
    """TELEMETRY.md states the five measured series budget values, 2026-12-06 source date, and
    `class`/`repo` labels on `devops_cli_service_implement_failures_total` (#8023)."""
    content = generator.generate_telemetry_docs()
    assert "### Metric series budget" in content
    for token in (
        "2026-12-06",
        "100",
        "150",
        "300,000",
        "10",
        "8,000",
        "2,500",
        "The labels of\n`devops_cli_service_implement_failures_total` are `class` and `repo`.",
    ):
        assert token in content, f"Missing expected telemetry token: {token!r}"


def test_k8s_readme_alerting_table_lists_metric_series_over_budget() -> None:
    """The Alerting table of `k8s/README.md` holds one row for `DevopsCliMetricSeriesOverBudget`
    (#8023)."""
    readme = (Path(__file__).resolve().parents[2] / "k8s" / "README.md").read_text(encoding="utf-8")
    _, _, tail = readme.partition("## Alerting\n")
    alerting_section, _, _ = tail.partition("\n## ")
    matching_rows = [
        line
        for line in alerting_section.splitlines()
        if line.startswith("|") and "`DevopsCliMetricSeriesOverBudget`" in line
    ]
    assert len(matching_rows) == 1


def test_adr_0021_status_history_records_series_budget_and_instance_id() -> None:
    """Record 0021 Status History records the budget move to `docs/TELEMETRY.md` and per-pod
    `service.instance.id` while keeping its body hash unchanged (#8023)."""
    from devops_cli.docs.adr_records import active_change_issues, read_record_texts, record_problems

    repo_root = Path(__file__).resolve().parents[2]
    adr_dir = repo_root / "docs" / "adr"
    adr_0021 = (
        adr_dir
        / "0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md"
    ).read_text(encoding="utf-8")
    _, _, history = adr_0021.partition("## Status History")
    assert "Living detail moved to docs/TELEMETRY.md (#8023)." in history
    assert (
        "Fact out of date: OTLP series keep the service.instance.id of each pod; "
        "no pod label is dropped (#8023)."
    ) in history
    assert (
        record_problems(read_record_texts(adr_dir), active_issues=active_change_issues(repo_root))
        == []
    )


def test_doc_generator_knowledge_base_index(generator: DocGenerator) -> None:
    """Verify programmatic generation of KNOWLEDGE_BASE.md and KB article index."""
    import devops_cli

    content = generator.generate_knowledge_base_index()
    in_source_tree = "src/devops_cli/" in Path(devops_cli.__file__).resolve().as_posix()
    assert "# DevOps CLI knowledge base catalog" in content
    assert "Division 1: DevOps CLI information" in content
    assert "Division 2: information technology domain-specific" in content
    assert "| `tasks` |" in content
    assert "| `tools` |" in content
    if in_source_tree:
        assert "tasks/" in content
        assert "tools/" in content
    assert "valkey.md" in content
    assert "Valkey" in content


def test_parse_mcp_input_schema_parameters_with_anyof_array() -> None:
    """Verify that MCP schema parameter parsing preserves array item types and enum values (#854)."""
    from devops_cli.docs.generator import _parse_mcp_input_schema_parameters

    schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Vault path"},
            "keys": {
                "anyOf": [
                    {"type": "array", "items": {"type": "string"}},
                    {"type": "null"},
                ],
                "default": None,
                "description": "Optional secret keys",
            },
            "mode": {
                "type": "string",
                "enum": ["dry-run", "plan", "write"],
                "default": "plan",
                "description": "Execution mode",
            },
        },
        "required": ["path"],
    }
    params = _parse_mcp_input_schema_parameters(schema)
    by_name = {p["name"]: p for p in params}
    assert (
        len(params),
        by_name["path"]["type"],
        by_name["path"]["required"],
        by_name["keys"]["type"],
        by_name["keys"]["required"],
        by_name["mode"]["type"],
    ) == (3, "string", True, "array[string]", False, "string (dry-run, plan, write)")


def test_generate_all_docs_raises_on_group_import_failure(
    generator: DocGenerator, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A forced import failure makes generate_all_docs raise and names the module (#854)."""
    import devops_cli.docs.generator as gen_mod

    def _failing_loader(module_path: str) -> object:
        raise ImportError(f"No module named 'missing_optional_dep' while loading {module_path}")

    monkeypatch.setattr(gen_mod, "module_click_command", _failing_loader)
    with pytest.raises(
        RuntimeError, match="missing optional dependency now fails the docs stage, by design"
    ) as exc_info:
        generator.generate_all_docs(tmp_path)
    msg = str(exc_info.value)
    assert (
        "devops_cli.commands." in msg,
        "missing optional dependency now fails the docs stage, by design" in msg,
    ) == (True, True)


def test_introspect_mcp_tools_raises_on_listing_failure(
    generator: DocGenerator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A forced MCP listing failure makes MCP doc generation raise (#854)."""
    import builtins

    real_import = builtins.__import__

    def _failing_import(
        name: str,
        globals: dict[str, object] | None = None,
        locals: dict[str, object] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> object:
        if name == "devops_cli.ai.mcp.server":
            raise ImportError("FastMCP dependency missing")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _failing_import)
    with pytest.raises(
        RuntimeError, match="missing optional dependency now fails the docs stage, by design"
    ) as exc_info:
        generator.introspect_mcp_tools()
    assert "missing optional dependency now fails the docs stage, by design" in str(exc_info.value)


def test_configuration_and_error_catalog_docs_describe_real_surface(
    generator: DocGenerator,
) -> None:
    """CONFIGURATION.md lists all project config candidates and Settings fields; ERRORS.md lists
    all DevOpsCLIError subclasses with their real error_code and exit_code (#854)."""
    from devops_cli.config.constants import (
        CONST_EXIT_CANCELLED,
        CONST_EXIT_USAGE,
        CONST_PROJECT_CONFIG_CANDIDATES,
    )
    from devops_cli.config.settings import Settings

    config_md = generator.generate_configuration_docs()
    errors_md = generator.generate_error_catalog_docs()

    assert (
        CONST_EXIT_USAGE,
        CONST_EXIT_CANCELLED,
        all(f"`{candidate}`" in config_md for candidate in CONST_PROJECT_CONFIG_CANDIDATES),
        "Kubernetes context, ingress domain, and service addressing settings." in config_md,
        "OpenTelemetry export and Logfire settings." in config_md,
        all(
            f"(`{field}`)" in config_md or f"| `{field}` |" in config_md
            for field in Settings.model_fields
        ),
        "| `KeyringUnavailableError` | `KEYRING_UNAVAILABLE` | `3` |" in errors_md,
        "| `ToolDownloadError` | `TOOL_DOWNLOAD_ERROR` | `1` |" in errors_md,
        "| `SSHRegistrationError` | `GITHUB_OPERATION_FAILED` | `1` |" in errors_md,
        "prints one error line and exits with the exception's `exit_code`" in errors_md,
    ) == (2, 130, True, True, True, True, True, True, True, True)


def _unwrap_settings_model(annotation: object) -> type | None:
    import types
    from typing import get_args, get_origin

    from pydantic import BaseModel

    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    origin = get_origin(annotation)
    if origin is types.UnionType or str(origin).endswith("Union"):
        for arg in get_args(annotation):
            resolved = _unwrap_settings_model(arg)
            if resolved is not None:
                return resolved
    return None


def _field_names_and_aliases(field_name: str, info: object) -> list[str]:
    from pydantic import AliasChoices

    keys = [field_name]
    alias = getattr(info, "alias", None)
    if isinstance(alias, str):
        keys.append(alias)
    val_alias = getattr(info, "validation_alias", None)
    if isinstance(val_alias, str):
        keys.append(val_alias)
    elif isinstance(val_alias, AliasChoices):
        keys.extend(c for c in val_alias.choices if isinstance(c, str))
    return keys


def _model_field_lookup(model_cls: type) -> dict[str, object]:
    return {
        key: info
        for field_name, info in model_cls.model_fields.items()
        for key in _field_names_and_aliases(field_name, info)
    }


def _collect_unknown_settings_key_paths(
    payload: dict[str, object], model_cls: type, prefix: str = ""
) -> list[str]:
    lookup = _model_field_lookup(model_cls)
    unknown: list[str] = []
    for key, val in payload.items():
        path = f"{prefix}.{key}" if prefix else key
        info = lookup.get(key)
        if info is None:
            unknown.append(path)
            continue
        sub_model = _unwrap_settings_model(getattr(info, "annotation", None))
        if isinstance(val, dict) and sub_model is not None:
            unknown.extend(_collect_unknown_settings_key_paths(val, sub_model, path))
    return unknown


def test_config_example_yaml_maps_to_settings_fields_and_validates() -> None:
    """Every key path in config.example.yaml maps to a Settings field and validates; an unknown
    key in a copy fails the check and names the key path (#854)."""
    import copy

    import yaml

    from devops_cli.config.settings import Settings

    example_path = REPO_ROOT / "config.example.yaml"
    raw = yaml.safe_load(example_path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)

    unknown = _collect_unknown_settings_key_paths(raw, Settings)
    validated = Settings.model_validate(raw)

    mutated = copy.deepcopy(raw)
    mutated["ai"]["nonexistent_setting_key"] = True
    unknown_mutated = _collect_unknown_settings_key_paths(mutated, Settings)

    assert unknown == []
    assert isinstance(validated, Settings)
    assert unknown_mutated == ["ai.nonexistent_setting_key"]


def test_generated_pages_name_their_source_module_and_match_generated_from(tmp_path: Path) -> None:
    """Every page that `generate_all_docs` writes holds the generated-by line under its H1 with its
    `generated_from` source module under `src/`, and every entry in `generated_from` exists."""
    from devops_cli.docs import generator as docs_generator_module

    gen = DocGenerator(tmp_path)
    docs = gen.generate_all_docs(tmp_path)
    source_map = docs_generator_module.generated_from

    assert set(docs) <= set(source_map)
    for page, source_path in source_map.items():
        assert source_path.startswith("src/")
        assert (REPO_ROOT / source_path).is_file(), f"Missing source path {source_path} for {page}"

    for page, content in docs.items():
        lines = content.splitlines()
        assert lines[0].startswith("# ")
        expected_line = (
            f"Generated by `uv run devops docs generate` from `{source_map[page]}`. "
            "Do not edit this file."
        )
        assert lines[2] == expected_line, f"{page} missing expected source line"


def test_write_all_docs_deletes_orphaned_generated_command_pages_only(tmp_path: Path) -> None:
    """`write_all_docs` removes generated files under `commands/` absent from the command tree and
    keeps hand-written files that have no generated-by line."""
    commands_dir = tmp_path / "commands"
    commands_dir.mkdir(parents=True)
    orphan = commands_dir / "removed.md"
    orphan.write_text(
        "# `devops removed`\n\n"
        "Generated by `uv run devops docs generate` from `src/devops_cli/commands/removed.py`. "
        "Do not edit this file.\n",
        encoding="utf-8",
    )
    hand_written = commands_dir / "notes.md"
    hand_written.write_text("# Hand-written Notes\n", encoding="utf-8")

    gen = DocGenerator(tmp_path)
    gen.write_all_docs(tmp_path, docs={"commands/kept.md": "# `devops kept`\n"})

    assert not orphan.exists()
    assert hand_written.exists()
    assert (commands_dir / "kept.md").exists()


def test_index_block_links_all_pages_through_sync_marker_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`write_all_docs` syncs `index.md` once per run through `sync_marker_block`, links reference
    pages, `commands/`, and command pages, and `check_docs` fails when a required link is absent."""
    from devops_cli.docs import generator as docs_generator_module

    index_file = tmp_path / "index.md"
    index_file.write_text(
        "# Docs Index\n\n<!-- GENERATED_INDEX_START -->\nold\n<!-- GENERATED_INDEX_END -->\n",
        encoding="utf-8",
    )
    page_set = {
        "CLI_REFERENCE.md": "# CLI Reference\n",
        "NEW_REFERENCE.md": "# New Reference\n",
        "commands/sample.md": "# `devops sample`\n",
    }
    calls: list[str] = []
    real_sync = docs_generator_module.sync_marker_block

    def spy_sync(text: str, marker: str, body: str) -> str:
        calls.append(marker)
        return real_sync(text, marker, body)

    monkeypatch.setattr(docs_generator_module, "sync_marker_block", spy_sync)
    gen = DocGenerator(tmp_path)

    gen.write_all_docs(tmp_path, docs=page_set)
    first_bytes = index_file.read_bytes()
    gen.write_all_docs(tmp_path, docs=page_set)
    second_bytes = index_file.read_bytes()

    rendered = first_bytes.decode("utf-8")
    assert len(calls) == 2
    assert first_bytes == second_bytes
    assert "(NEW_REFERENCE.md)" in rendered
    assert "(commands/)" in rendered
    assert "(commands/sample.md)" in rendered

    index_file.write_text(rendered.replace("NEW_REFERENCE.md", "MISSING.md"), encoding="utf-8")
    ok, errors = gen.check_docs(tmp_path, docs=page_set, check_argv=False)
    assert ok is False
    assert errors


def test_docs_generate_json_writes_stdout_and_never_docs_dir(
    tmp_path: Path, runner: CliRunner
) -> None:
    """`devops docs generate --format json` writes JSON to stdout and leaves `docs/` untouched,
    and `--output-dir` writes `cli_schema.json` only into the given directory."""
    res_stdout = runner.invoke(docs_app, ["generate", "--format", "json"])
    assert res_stdout.exit_code == 0, res_stdout.output
    payload = json.loads(res_stdout.stdout)
    assert "groups" in payload
    assert not (REPO_ROOT / "docs" / "cli_schema.json").exists()

    res_dir = runner.invoke(
        docs_app,
        ["generate", "--format", "json", "--output-dir", str(tmp_path)],
    )
    assert res_dir.exit_code == 0, res_dir.output
    assert (tmp_path / "cli_schema.json").is_file()
    assert not (REPO_ROOT / "docs" / "cli_schema.json").exists()


def test_job_success_page_states_held_grade_rule_instead_of_80_rule() -> None:
    """`docs/roadmap/job-success.md` documents the held-grade rule in place of the 80% rule (#5173)."""
    text = (REPO_ROOT / "docs" / "roadmap" / "job-success.md").read_text(encoding="utf-8")
    lowered = text.casefold()
    assert "held-grade rule" in lowered
    assert "80% rule" not in lowered
    assert "#the-80-rule" not in text


def test_roadmap_pages_name_the_onboarding_marker_as_no_row_item() -> None:
    """`docs/roadmap/intake.md` and `docs/roadmap/inbox.md` name the onboarding marker as the body
    of an issue that no roadmap row takes (#8469)."""
    marker = "<!-- devops roadmap onboard -->"
    pages = ("intake.md", "inbox.md")
    texts = {
        page: (REPO_ROOT / "docs" / "roadmap" / page).read_text(encoding="utf-8") for page in pages
    }
    assert [page for page, text in texts.items() if marker not in text] == []


def test_intake_doc_shadow_mode_names_jev_passthrough() -> None:
    """`docs/roadmap/intake.md` names OpenRouter, `/v1/systemone`, local `ai.tasks.intake`, and
    the `data_collection` constraint in Mode `shadow` (#6362)."""
    text = (REPO_ROOT / "docs" / "roadmap" / "intake.md").read_text(encoding="utf-8")
    shadow_section = text.split("### Mode `shadow`", 1)[1].split("\n## ", 1)[0]
    assert "OpenRouter" in shadow_section
    assert "/v1/systemone" in shadow_section
    assert "ai.tasks.intake" in shadow_section
    assert "data_collection" in shadow_section
    assert "local" in shadow_section.casefold()
    assert "as in any model call of intake" not in shadow_section


def test_roadmap_pages_name_retitle_as_a_sweep_step() -> None:
    """`docs/roadmap/jobs.md`, `intake.md`, and `job-success.md` describe retitle as a sweep step
    with `fault`, `clear`, and `skipped` results and no 61-minute model-lane row (#5507)."""
    jobs = (REPO_ROOT / "docs" / "roadmap" / "jobs.md").read_text(encoding="utf-8")
    intake = (REPO_ROOT / "docs" / "roadmap" / "intake.md").read_text(encoding="utf-8")
    success = (REPO_ROOT / "docs" / "roadmap" / "job-success.md").read_text(encoding="utf-8")

    sweep_lines = [
        line for line in jobs.splitlines() if "retitle" in line and "Steps of the sweep" in line
    ]
    assert sweep_lines
    for text in (jobs, intake, success):
        assert "61 minute" not in text
        assert "MODEL_ROWS" not in text
    retitle_section = intake.split("## The retitle step", 1)[1].split("\n## ", 1)[0]
    assert "lane of its own" not in retitle_section
    retitle_success_line = next(
        line for line in success.splitlines() if line.startswith("| `retitle` |")
    )
    for token in ("fault", "clear", "skipped"):
        assert token in retitle_success_line
