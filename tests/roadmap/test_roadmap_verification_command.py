"""The grammar of a verification command of a plan (#3263): the stage gate refuses a command that
is no fixed shape of an allowed program, and names it with no control character. A command comes
from a `tasks.md` or from a reply of a model."""

from __future__ import annotations

import unicodedata

import pytest

from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_VERIFY_CHARS
from devops_cli.roadmap.stage.stage_change import StageGroup
from devops_cli.roadmap.stage.stage_form import form_problems
from devops_cli.roadmap.verification_command import VERIFICATION_FIRST_WORDS, verification_problem
from tests.support.builders import make_stage_proposal

# The categories that a person or a terminal reads as a command and not as text: control and format
# characters (ESC, NEL, a bidi override), and the line and paragraph separators.
HOSTILE = frozenset({"Cc", "Cf", "Zl", "Zp"})
LIMIT = CONST_ROADMAP_IMPLEMENT_VERIFY_CHARS
START = "it does not start with `! git grep`"
OPTIONS = "(the options are -n -I -F -i -w -l -c -q)"


NUL_REASON = "a word holds a NUL byte or a character that cannot be encoded"


def _literal(word: str) -> str:
    return f"the text `{word}` is not a literal of letters, digits, spaces and the signs _ . : / = @ + , # % ~ -"


def _path(word: str) -> str:
    return f"the word `{word}` is not a path of the checkout"


def _hostile(text: str) -> list[str]:
    return [c for c in text if unicodedata.category(c) in HOSTILE]


def _group(verify: str) -> StageGroup:
    base = make_stage_proposal().groups[0].model_dump()
    return StageGroup.model_validate({**base, "kind": "other", "test": None, "verify": verify})


@pytest.mark.parametrize(
    ("command", "reason"),
    [
        ("! rm -rf src/", START),
        ("! git log", START),
        ("! git -c core.pager=x grep -n name src/", START),
        ("! uv run devops ci", START),
        ("!", START),
        ("! git grep -n name src/ | cat", _path("|")),
        ("! git grep -n name src/ ; rm -rf tests/", _path(";")),
        ("! git grep -n name src/ && ls", _path("&&")),
        ("! git grep -n name src/ > out.txt", _path(">")),
        ("! git grep -n name src/; ls", _path("src/;")),
        ("! git grep -n name '(src/)'", _path("(src/)")),
        ("! git grep -n name $HOME", _path("$HOME")),
        ("! git grep -n 'a;b' src/", _literal("a;b")),
        ("! git grep -n '$(id)' src/", _literal("$(id)")),
        ("! git grep -n 'a|b' src/", _literal("a|b")),
        ("! git grep -n 'a>b' src/", _literal("a>b")),
        ("! git grep -n '`id`' src/", _literal("`id`")),
        ("! git grep -n 'a*' src/", _literal("a*")),
        ("! git grep -n '' src/", _literal("")),
        ("! git grep -n \uff46oo src/", _literal("\\uff46oo")),
        ("! git grep -n caf\u00e9 src/", _literal("caf\\xe9")),
        ("! git grep -n foo \uff53rc/", _path("\\uff53rc/")),
        ("! git grep -n foo src\u00e9/", _path("src\\xe9/")),
        ("! git grep -n 'a\x00b' src/", NUL_REASON),
        ("! git grep -n 'a\tb' src/", _literal("a\\tb")),
        ("! git grep -n foo 'a\x00b'", NUL_REASON),
        ("! git grep -n foo 'src/\\x'", _path("src/\\\\x")),
        ("! git grep -O name src/", f"the option `-O` is not allowed {OPTIONS}"),
        (
            "! git grep --open-files-in-pager=cat name src/",
            f"the option `--open-files-in-pager=cat` is not allowed {OPTIONS}",
        ),
        ("! git grep --no-index -n name src/", f"the option `--no-index` is not allowed {OPTIONS}"),
        ("! git grep -f patterns.txt src/", f"the option `-f` is not allowed {OPTIONS}"),
        ("! git grep --ext-grep name src/", f"the option `--ext-grep` is not allowed {OPTIONS}"),
        ("! git grep -nP name src/", f"the option `-nP` is not allowed {OPTIONS}"),
        ("! git grep -n -- name src/", f"the option `--` is not allowed {OPTIONS}"),
        ("! git grep -n", "it gives no text to search"),
        ("! git grep -n name", "it gives no path"),
        ("! git grep -n name --", "it gives no path"),
        ("! git grep -n name /etc", _path("/etc")),
        ("! git grep -n name ../other", _path("../other")),
        ("! git grep -n name src/../../x", _path("src/../../x")),
        ("! git grep -n name :(top)src", _path(":(top)src")),
        ("! git grep -n name src/ -O", _path("-O")),
        ("! git grep -n name -- src/ -- tests/", _path("--")),
    ],
)
def test_a_negative_search_outside_the_fixed_shape_is_refused(command: str, reason: str) -> None:
    assert verification_problem(command) == reason


@pytest.mark.parametrize(
    ("command", "reason"),
    [
        ("curl http://example.com", "`curl` is not one of: " + ", ".join(VERIFICATION_FIRST_WORDS)),
        ("cu\x1brl x", "`cu\\x1brl` is not one of: " + ", ".join(VERIFICATION_FIRST_WORDS)),
        ("uv run 'devops", "it is not a valid command line"),
        ("", "it is not a valid command line"),
        ("grep a\x00b src/", NUL_REASON),
        ("git grep \ud800 -- src", NUL_REASON),
        ("! git grep -\x1b[31m name src/", "the option `-\\x1b[31m` is not allowed " + OPTIONS),
    ],
)
def test_a_command_outside_the_grammar_is_refused_and_its_words_are_shown_escaped(
    command: str, reason: str
) -> None:
    assert verification_problem(command) == reason


def test_git_runs_only_as_a_negative_search() -> None:
    assert verification_problem("git status") is not None
    assert verification_problem("! git grep -n absent_name src/ tests/") is None


@pytest.mark.parametrize(
    "command",
    ["grep -n zz " + "a" * 300000 + " src/", "! git grep -n " + "a" * 300000 + " src/"],
    ids=["grep", "negative-search"],
)
def test_the_words_of_a_command_hold_at_most_the_limit(command: str) -> None:
    refused = f"it is longer than {LIMIT} characters"
    at = "grep " + "a" * (LIMIT - len("grep"))

    assert verification_problem(command) == refused
    assert (verification_problem(at), verification_problem(at + "a")) == (None, refused)


@pytest.mark.parametrize(
    "verify",
    [
        "curl \x1b[31mRED",
        "! git grep -n 'a\x00b' src/",
        "! git grep -n x src/ \u202e",
        "uv run devops ci `x\x1b[31m" + "a" * 3000,
        "curl " + "a" * 300000,
    ],
    ids=["escape", "nul", "bidi", "backtick", "long"],
)
def test_the_gate_names_a_refused_command_escaped_and_cut(verify: str) -> None:
    problems = form_problems([_group(verify)])

    assert problems != []
    assert _hostile("".join(problems)) == []
    assert max(len(problem) for problem in problems) < LIMIT + 400
