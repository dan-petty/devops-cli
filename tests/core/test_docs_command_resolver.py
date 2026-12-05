"""Tests for resolving `devops` command lines against the real Typer command tree."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from devops_cli.core.command_resolver import (
    ArgvPlaceholder,
    ArgvToken,
    CommandReferenceDefect,
    CommandReferenceFinding,
    module_click_command,
    resolve_devops_argv,
)
from devops_cli.main import _COMMAND_SPECS


def _finding(defect: CommandReferenceDefect, path: str, token: str) -> CommandReferenceFinding:
    return CommandReferenceFinding(defect=defect, command_path=path, token=token)


TARGET = ArgvPlaceholder(expression="target")
NUMBER = ArgvPlaceholder(expression="str(max_complexity)")
STACK = ArgvPlaceholder(expression="stack", single_token=True)


# The negative controls below fail if a Typer upgrade changes how the walk descends: each
# defect sits at a different depth, so a walk that stops early, or a parse that stops
# raising, turns a finding into None.
@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (
            ["analyze", "architecture", TARGET],
            _finding(CommandReferenceDefect.UNKNOWN_COMMAND, "devops", "analyze"),
        ),
        (
            ["scan", "gitleaks", TARGET],
            _finding(CommandReferenceDefect.UNKNOWN_COMMAND, "devops scan", "gitleaks"),
        ),
        (
            ["scan", "complexity", TARGET, "--max-nesting-depth", NUMBER],
            _finding(
                CommandReferenceDefect.UNKNOWN_OPTION,
                "devops scan complexity",
                "--max-nesting-depth",
            ),
        ),
        (
            ["argo", "cd", "applications", "list", "--json"],
            _finding(
                CommandReferenceDefect.UNKNOWN_OPTION,
                "devops argo cd applications list",
                "--json",
            ),
        ),
        (
            ["k8s", "audit", "stray"],
            _finding(CommandReferenceDefect.UNEXPECTED_ARGUMENT, "devops k8s audit", "stray"),
        ),
        (
            ["benchmark", "--dry-run"],
            _finding(CommandReferenceDefect.UNKNOWN_COMMAND, "devops", "benchmark"),
        ),
        (
            ["ai", "benchmark", "--dry-run", "--experiment", "x"],
            _finding(CommandReferenceDefect.UNKNOWN_OPTION, "devops ai benchmark", "--experiment"),
        ),
        (
            ["docs", "check", "--nope"],
            _finding(CommandReferenceDefect.UNKNOWN_OPTION, "devops docs check", "--nope"),
        ),
        (
            ["scan", "gitleaks", "--help"],
            _finding(CommandReferenceDefect.UNKNOWN_COMMAND, "devops scan", "gitleaks"),
        ),
        (
            ["scan", "complexity", TARGET, "--max-indent", NUMBER],
            _finding(
                CommandReferenceDefect.UNKNOWN_OPTION, "devops scan complexity", "--max-indent"
            ),
        ),
        (
            ["scan", "complexity", "--max-nesting-depth", "--help"],
            _finding(
                CommandReferenceDefect.UNKNOWN_OPTION,
                "devops scan complexity",
                "--max-nesting-depth",
            ),
        ),
    ],
)
def test_a_defective_command_line_is_named_where_it_breaks(
    tokens: list[ArgvToken], expected: CommandReferenceFinding
) -> None:
    """Verify an unknown command, unknown option or extra argument is reported at its depth."""
    assert resolve_devops_argv(tokens) == expected


@pytest.mark.parametrize(
    "tokens",
    [
        ["argo", "cd", "applications", "list"],
        ["scan", "complexity", TARGET, "--max-complexity", NUMBER],
        ["ai", "benchmark", "--models", TARGET, "--dry-run"],
        ["ai", "benchmark", "--type", "embedding", "--samples", NUMBER],
        ["repos", "sync"],
        ["test"],
        ["docs", "check"],
        ["--dry-run", "repos", "list"],
        ["k8s", "chaos", TARGET, "--namespace", TARGET, "--dry-run"],
    ],
)
def test_a_real_command_line_resolves(tokens: list[ArgvToken]) -> None:
    """Verify command lines the CLI accepts, at every depth, report nothing."""
    assert resolve_devops_argv(tokens) is None


def test_a_placeholder_that_fails_conversion_does_not_hide_an_extra_argument() -> None:
    """Verify a placeholder an integer option rejects still lets the leftovers be checked.

    Click converts option values before it looks for extra arguments, so a strict parse
    stops at the placeholder; the lenient parse still finds the stray literal.
    """
    tokens: list[ArgvToken] = ["scan", "complexity", TARGET, "--max-complexity", NUMBER, "stray"]

    assert resolve_devops_argv(tokens) == _finding(
        CommandReferenceDefect.UNEXPECTED_ARGUMENT, "devops scan complexity", "stray"
    )


@pytest.mark.parametrize(
    "tokens",
    [
        ["ai", ArgvPlaceholder(expression="subcommand")],
        [ArgvPlaceholder(expression="group"), "list"],
        ["config", "output", ArgvPlaceholder(expression="flag")],
    ],
)
def test_a_placeholder_for_any_number_of_tokens_is_never_reported(
    tokens: list[ArgvToken],
) -> None:
    """Verify a runtime value where a command or an extra argument sits is inconclusive.

    A placeholder that is not marked single-token can stand for anything, `--json` included,
    as the Markdown collectors' `[OPTIONS]` and `<name>` do.
    """
    assert resolve_devops_argv(tokens) is None


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (
            ["k8s", "deploy-stack", STACK],
            _finding(
                CommandReferenceDefect.UNEXPECTED_ARGUMENT, "devops k8s deploy-stack", "<stack>"
            ),
        ),
        (
            ["config", "output", ArgvPlaceholder(expression="flag", single_token=True)],
            _finding(CommandReferenceDefect.UNEXPECTED_ARGUMENT, "devops config output", "<flag>"),
        ),
        (["k8s", "deploy-stack", "--stack", STACK], None),
        (["ai", ArgvPlaceholder(expression="subcommand", single_token=True)], None),
    ],
)
def test_a_single_token_placeholder_is_reported_only_when_left_over(
    tokens: list[ArgvToken], expected: CommandReferenceFinding | None
) -> None:
    """Verify a single computed token left over where the command takes no more arguments is
    an unexpected argument, and is not where it fills an option's value or names a subcommand.
    """
    assert resolve_devops_argv(tokens) == expected


def test_an_option_missing_its_value_is_not_an_extra_argument() -> None:
    """Verify a known option left without its value does not blame an earlier literal.

    Click's parser stops at the option, before it binds the positionals, so what that parse
    leaves over is not a set of extra arguments.
    """
    assert resolve_devops_argv(["scan", "sast", ".", "--config"]) is None


def test_invalid_choice_finding_and_placeholder_tolerance() -> None:
    """Resolver flags invalid literal choices and skips unresolved placeholders (#5226)."""
    finding = resolve_devops_argv(["gh", "issue", "close", "1", "--reason", "not-planned"])
    assert finding is not None
    assert finding.defect is CommandReferenceDefect.INVALID_CHOICE
    assert "--reason" in finding.token
    assert "not-planned" in finding.token
    assert "not-planned" in finding.describe()

    placeholder_num = resolve_devops_argv(
        ["gh", "issue", "close", ArgvPlaceholder(expression="number"), "--reason", "not-planned"]
    )
    assert placeholder_num is not None
    assert placeholder_num.defect is CommandReferenceDefect.INVALID_CHOICE

    assert resolve_devops_argv(["gh", "issue", "close", "1", "-r", "not planned"]) is None
    assert (
        resolve_devops_argv(
            ["gh", "issue", "close", "1", "-r", ArgvPlaceholder(expression="reason")]
        )
        is None
    )


@pytest.mark.parametrize(
    "tokens",
    [
        [],
        ["--help"],
        ["--version"],
        ["k8s"],
        ["scan", "--help"],
        ["scan", "sast", "--help"],
        ["scan", "sast", ".", "-h"],
        ["scan", "--show-completion", "bash"],
    ],
)
def test_an_eager_option_or_a_bare_group_resolves_silently(
    tokens: list[ArgvToken], capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify `--help`, `--version`, a completion option or a bare group prints nothing.

    An eager option's callback prints and exits as the option is parsed, and a group given
    nothing prints its help. None of them names a missing command or option, so the walk
    stops there instead of parsing them.
    """
    finding = resolve_devops_argv(tokens)

    assert (finding, capsys.readouterr().out) == (None, "")


def test_a_completion_option_never_installs_completion() -> None:
    """Verify `--install-completion` resolves without writing a completion script or profile."""
    with patch("typer.completion.install", side_effect=AssertionError("installed")) as install:
        finding = resolve_devops_argv(["scan", "--install-completion", "bash"])

    assert (finding, install.called) == (None, False)


def test_resolving_parses_without_invoking_or_spawning() -> None:
    """Verify a destructive command line resolves without its callback or a subprocess.

    Building a command's tree imports its module, and `devops docs check` imports every module
    to generate the docs anyway, so the module is built before the guard and only the resolving
    runs inside it.
    """
    module_click_command(_COMMAND_SPECS["k8s"][0])
    with (
        patch("devops_cli.k8s.chaos.execute_chaos_experiment") as experiment,
        patch("subprocess.Popen", side_effect=AssertionError("no subprocess")) as popen,
    ):
        finding = resolve_devops_argv(["k8s", "chaos", "pod-kill", "--namespace", "default"])

    assert (finding, experiment.called, popen.called) == (None, False, False)


def test_a_finding_describes_itself() -> None:
    """Verify each defect reads as the token and the command it was given to."""
    assert [
        _finding(defect, "devops scan", "x").describe() for defect in CommandReferenceDefect
    ] == [
        "unknown command 'x' under 'devops scan'",
        "unknown option 'x' for 'devops scan'",
        "invalid choice 'x' for 'devops scan'",
        "unexpected extra argument 'x' for 'devops scan'",
        "missing required parameter 'x' for 'devops scan'",
    ]


def test_a_placeholder_renders_as_its_expression() -> None:
    """Verify a placeholder token reads as the source expression it replaced."""
    assert str(ArgvPlaceholder(expression="str(limit)")) == "<str(limit)>"


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (["config", "set", "cloudflare.tunnel_token", "<value>"], ("devops config set", 2)),
        (["ai", "gateway", "tune", "--concurrency", "<value>"], ("devops ai gateway tune", 2)),
        (["config", "set", "--", "<key>", "<value>"], ("devops config set", 3)),
        (["config", "stray", "<value>"], ("devops config", 2)),
        (["test", "run", "--changed"], ("devops test run", 1)),
        (["scan", "sast", "--help"], ("devops scan sast", 1)),
        (["scan", "--show-completion", "bash"], ("devops scan", 2)),
        (["--version"], ("devops", 1)),
        (["--dry-run", "config", "show"], ("devops", 3)),
        ([], ("devops", 0)),
    ],
)
def test_a_command_path_names_only_the_commands_and_counts_the_other_words(
    words: list[str], expected: tuple[str, int], capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify the command path of `devops <words>` holds the command names at every depth and
    no other word, and the count is the number of the other words (#2058).

    A word that names no command ends the path at the group above it. The walk parses
    resiliently, so a help, version or completion option prints nothing.
    """
    from devops_cli.core.command_resolver import resolve_command_path

    assert (resolve_command_path(words), capsys.readouterr().out) == (expected, "")


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (["scan", "to", "confirm", "the", "gate"], 1),
        (["roadmap", "intake", "command", "with", "gh"], 2),
        (["roadmap", "bogus", "3076", "to", "see"], 2),
        (["roadmap", "follow", "3076", "to", "see"], 3),
        (["gh", "pages", "verify", "--root_dir", "docs", "to", "check"], 4),
        (["docs", "check", "--output-dir", "x", "to", "confirm"], 4),
        (["--dry-run", "config", "show", "the", "value"], 3),
        (["to", "start"], 1),
        ([], 0),
        (["ai", "ast-graph", "--help", "to", "see"], 2),
        (["scan", "again", "--", "it", "checks"], 1),
        (["test", "fail-to-pass", "--base", "origin/main", "to", "prove"], 4),
        (["config", "show", "--format", "json", "to", "confirm"], 4),
        (["pr", "monitor", "4982", "--bogus", "to", "watch"], 4),
        (["pr", "monitor", "4982", "until", "it", "passes"], 3),
        (["test", "run", "a.py", "b.py", "-x", "to", "confirm"], 5),
        (["test", "run", "a.py", "b.py", "to", "confirm"], 3),
    ],
)
def test_a_cited_command_ends_at_the_first_word_the_tree_does_not_take(
    words: list[str], expected: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify a command cited in a sentence ends at the first word that the command tree does
    not take, and a group that needs a subcommand keeps that word as one (#4956).

    `devops test` runs with no subcommand and `roadmap intake` has no subcommands, so the next word
    is prose. `devops roadmap` and `devops` need a subcommand, so the next word stays for the
    resolver to report. The tree takes an option, the value of a known option and a declared
    argument, such as the number of `pr monitor`. A sentence puts no option after an English word,
    so a word before an option stays: `ast-graph` before `--help`, and a second path of `test run`.
    A `--` is a dash in a sentence, not an option. The walk parses no word, so it prints nothing.
    """
    from devops_cli.core.command_resolver import cited_command_length

    assert (cited_command_length(words), capsys.readouterr().out) == (expected, "")


def test_resolver_reports_missing_required_option() -> None:
    """A command line omitting a required option reports missing_required (#4862)."""
    assert resolve_devops_argv(["pr", "describe", "1"]) == _finding(
        CommandReferenceDefect.MISSING_REQUIRED, "devops pr describe", "--summary"
    )


def test_resolver_reports_missing_required_argument() -> None:
    """A command line omitting a required argument reports missing_required (#4862)."""
    assert resolve_devops_argv(["pr", "describe", "--summary", "x"]) == _finding(
        CommandReferenceDefect.MISSING_REQUIRED, "devops pr describe", "issue"
    )


def test_resolver_skips_bare_command_mention() -> None:
    """A bare command mention with no token after the command path reports no defect (#4862)."""
    assert resolve_devops_argv(["pr", "describe"]) is None


def test_resolver_treats_placeholder_as_argument_not_option() -> None:
    """A placeholder fills an argument and does not fill a required option (#4862)."""
    issue_placeholder = ArgvPlaceholder(expression="issue")
    assert resolve_devops_argv(["pr", "describe", issue_placeholder]) == _finding(
        CommandReferenceDefect.MISSING_REQUIRED, "devops pr describe", "--summary"
    )
    assert resolve_devops_argv(["pr", "describe", issue_placeholder, "--summary", "x"]) is None


@pytest.mark.parametrize(
    "tokens",
    [
        ["pr", "describe", ArgvPlaceholder(expression="issue"), "-sx"],
        ["pr", "describe", ArgvPlaceholder(expression="issue"), "--summary=x"],
    ],
    ids=["short-option-with-attached-value", "long-option-with-equals-value"],
)
def test_a_required_option_is_given_as_click_parses_it(tokens: list[ArgvToken]) -> None:
    """A required option is given in each form that Click's parser takes, also when a
    placeholder fails conversion first (#4862)."""
    assert resolve_devops_argv(tokens) is None


def test_resolver_reports_a_missing_variadic_argument() -> None:
    """A required argument that takes any number of words is missing when no word fills it
    (#4862)."""
    assert resolve_devops_argv(["review", "benchmark", "--no-static-scan"]) == _finding(
        CommandReferenceDefect.MISSING_REQUIRED, "devops review benchmark", "targets"
    )
