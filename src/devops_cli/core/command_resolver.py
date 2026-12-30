"""Resolve `devops` command lines against the real command tree without running them.

`typer.main.get_command(main.app)` cannot see past the first segment: every top-level
command is a lazy proxy that accepts any arguments (`core/cli.py`). The walk therefore
starts where `main._delegate` does, at the module app `main._COMMAND_SPECS` names, and
descends it with `resolve_command`. Each node is parsed with `make_context`, which converts
values and runs parameter callbacks but never a command's own callback. An action option
-- eager, like `--help` and `--version`, or one whose value the command never sees, like
Typer's completion options -- runs its callback as it is parsed, to print, write a shell
profile or exit. A node given one, or a group given nothing, which prints its help, is
therefore not parsed: none of them names a missing command or option.

Typer vendors its own copy of Click, so nothing here imports a Click class: a group is
whatever has `resolve_command`, and an unknown option is the parse error that carries
`possibilities`. The resolver tests hold one defect at each depth as a negative control, so
a Typer upgrade that changes the walk fails them instead of resolving everything.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum, StrEnum
from functools import cache
from importlib import import_module
from types import UnionType
from typing import Any, Final, Literal, Union, get_args, get_origin

import typer
from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import CONST_CLI_ROOT_LEVEL_COMMANDS
from devops_cli.lang import MESSAGES

_ROOT = "devops"


class ArgvPlaceholder(BaseModel):
    """An argv token computed at runtime.

    By default it stands for any number of tokens, options included: a starred element, an
    extended runtime list, a documentation `[OPTIONS]`. `single_token` marks a value that is
    exactly one token, such as a computed list element, so one left over is reported.
    """

    model_config = ConfigDict(frozen=True)

    expression: str
    single_token: bool = False

    def __str__(self) -> str:
        return f"<{self.expression}>"


ArgvToken = str | ArgvPlaceholder


class CommandReferenceDefect(StrEnum):
    """The defects a command line is checked for."""

    UNKNOWN_COMMAND = "unknown_command"
    UNKNOWN_OPTION = "unknown_option"
    INVALID_CHOICE = "invalid_choice"
    UNEXPECTED_ARGUMENT = "unexpected_argument"
    MISSING_REQUIRED = "missing_required"


class CommandReferenceFinding(BaseModel):
    """The token a command line's parse rejected, and the command it was given to."""

    model_config = ConfigDict(frozen=True)

    defect: CommandReferenceDefect
    command_path: str
    token: str

    def describe(self) -> str:
        """Name the rejected token and the command it was given to."""
        template = {
            CommandReferenceDefect.UNKNOWN_COMMAND: MESSAGES.docs.argv_unknown_command,
            CommandReferenceDefect.UNKNOWN_OPTION: MESSAGES.docs.argv_unknown_option,
            CommandReferenceDefect.INVALID_CHOICE: MESSAGES.docs.argv_invalid_choice,
            CommandReferenceDefect.UNEXPECTED_ARGUMENT: MESSAGES.docs.argv_unexpected_argument,
            CommandReferenceDefect.MISSING_REQUIRED: MESSAGES.docs.argv_missing_required,
        }[self.defect]
        return template.format(token=self.token, command_path=self.command_path)


def resolve_devops_argv(tokens: Sequence[ArgvToken]) -> CommandReferenceFinding | None:
    """Return the first defect in the command line `devops <tokens>`, or None if it parses.

    A placeholder where a subcommand belongs ends the walk. A literal or a single-token
    placeholder left over where the command takes no more arguments is reported; a placeholder
    for any number of tokens is not, since it may hold the options the caller computes.
    """
    context, finding = _parse(_root_command(), _ROOT, _ROOT, tokens, parent=None)
    subcommand = _literal_subcommand(context, tokens) if finding is None else None
    return finding if subcommand is None else _walk_delegated(*subcommand)


def resolve_command_path(words: Sequence[str]) -> tuple[str, int]:
    """The command path of the command line `devops <words>`, and the number of its other words.

    The path holds the command names only, such as `devops config set`, as the `cli.command_path`
    of a command span does. The count is the number of words that are not command names. A span
    can hold both, and no argument value: an argument can be a credential (#2058). The walk
    starts where `main._delegate` does, at the module app that the first word names, and follows
    the subcommands with the walk of Typer's own shell completion. That walk parses resiliently,
    so no prompt and no command callback starts, and a help or completion option does nothing.
    A word that names no command ends the path at the group above it, and a first word that names
    no command, such as an option of `devops` itself, gives the path `devops`.
    """
    from typer._click.shell_completion import _resolve_context

    name = words[0] if words else ""
    command = _module_command(name)
    if command is None:
        return _ROOT, len(words)
    is_root_level = name in CONST_CLI_ROOT_LEVEL_COMMANDS
    prog_name = _ROOT if is_root_level else f"{_ROOT} {name}"
    args = list(words) if is_root_level else list(words[1:])
    # Each context of the chain took one command name from the words, except a root named
    # `devops` alone: the module app of a root-level command takes its name as a subcommand.
    with _resolve_context(command, {}, prog_name, args) as context:
        names = 0
        node: Any = context
        while node is not None:
            names += 0 if node.info_name == _ROOT else 1
            node = node.parent
        return context.command_path, len(words) - names


def cited_command_length(words: Sequence[str]) -> int:
    """The number of words at the start of `devops <words>` that a sentence cites as a command.

    A sentence marks no end of the command that it cites, so the command ends at the first word
    that the command tree does not take (#4956). The tree takes an option, the values of a known
    option, a subcommand name and the declared arguments of a command. A group that needs a
    subcommand keeps the next word as its subcommand, so `resolve_devops_argv` still reports an
    unknown one. A sentence puts no option after an English word, so a word before an option
    stays too: the resolver reports it as an unknown subcommand of a group that runs with no
    subcommand, such as `devops test`, or as an extra argument of a command. A variadic argument
    keeps one word, and more only before an option. A `--` is a dash in a sentence, not an
    option. The walk only looks up names: it parses no word, so no callback of a command starts.
    """
    root = _root_command()
    node: Any = root
    arguments = 0
    index = 0
    while index < len(words):
        word = words[index]
        if _is_option_word(word):
            index += 1 + _option_value_count(node, word)
            continue
        child = _top_command(word) if node is root else _named_child(node, word)
        before_option = index + 1 < len(words) and _is_option_word(words[index + 1])
        if child is not None:
            node, arguments = child, _argument_count(child)
        elif arguments > 0:
            arguments -= 1
        elif _is_group(node) and (before_option or not _runs_alone(node)):
            return index + 1
        elif not before_option:
            return index
        index += 1
    return min(index, len(words))


def _is_option_word(word: str) -> bool:
    """Whether `word` names an option: one or two dashes, then a letter."""
    dashes = len(word) - len(word.lstrip("-"))
    return dashes in {1, 2} and word[dashes : dashes + 1].isalpha()


def _option_value_count(command: Any, word: str) -> int:
    """The number of words after the option `word` that `command` takes as its values: none for
    a flag, an unknown option or a value given with `=`."""
    if "=" in word:
        return 0
    for param in getattr(command, "params", []):
        if param.param_type_name == "option" and word in (*param.opts, *param.secondary_opts):
            return 0 if param.is_flag or param.count else param.nargs
    return 0


def _argument_count(command: Any) -> int:
    """The number of words that the declared arguments of `command` take: one for a variadic
    argument, as a sentence cannot tell its last word from the next English word."""
    params = getattr(command, "params", [])
    return sum(max(param.nargs, 1) for param in params if param.param_type_name == "argument")


def _top_command(name: str) -> Any | None:
    """The command that a top-level command name gives, as `main._delegate` runs it."""
    command = _module_command(name)
    if command is None or name not in CONST_CLI_ROOT_LEVEL_COMMANDS:
        return command
    # The module app of a root-level command takes its name as a subcommand.
    return _named_child(command, name)


def _named_child(command: Any, name: str) -> Any | None:
    """The subcommand `name` of `command`, or None when `command` is no group or has no such
    subcommand. The context is parsed from no word, so only the defaults of `command` bind."""
    if not _is_group(command):
        return None
    context = command.make_context(command.name or _ROOT, [], resilient_parsing=True)
    return _child(command, context, name)


def _is_group(command: Any) -> bool:
    """Whether `command` is a group: it has subcommands to resolve."""
    return callable(getattr(command, "resolve_command", None))


def _runs_alone(command: Any) -> bool:
    """Whether `command` runs with no subcommand: a command with no subcommands, or a group with
    `invoke_without_command`."""
    return not _is_group(command) or bool(getattr(command, "invoke_without_command", False))


def _walk_delegated(command_name: str, args: Sequence[ArgvToken]) -> CommandReferenceFinding | None:
    """Walk a top-level command as `main._delegate` runs it: its module app, from the top."""
    command = _module_command(command_name)
    if command is None:
        return _found(CommandReferenceDefect.UNKNOWN_COMMAND, _ROOT, command_name)
    if command_name in CONST_CLI_ROOT_LEVEL_COMMANDS:
        return _walk(command, _ROOT, _ROOT, [command_name, *args], parent=None)
    return _walk(command, command_name, f"{_ROOT} {command_name}", args, parent=None)


def _walk(
    command: Any, name: str, path: str, tokens: Sequence[ArgvToken], parent: Any
) -> CommandReferenceFinding | None:
    """Parse `tokens` on `command` and, for a group, descend into the subcommand they name."""
    context, finding = _parse(command, name, path, tokens, parent)
    is_group = callable(getattr(command, "resolve_command", None))
    subcommand = _literal_subcommand(context, tokens) if finding is None and is_group else None
    if subcommand is None:
        return finding
    child_name, child_tokens = subcommand
    child = _child(command, context, child_name)
    if child is None:
        return _found(CommandReferenceDefect.UNKNOWN_COMMAND, path, child_name)
    return _walk(child, child_name, f"{path} {child_name}", child_tokens, context)


def _parse(
    command: Any, name: str, path: str, tokens: Sequence[ArgvToken], parent: Any
) -> tuple[Any | None, CommandReferenceFinding | None]:
    """Parse `tokens` as `command`'s arguments: its context, or the defect that stopped it.

    No context means the walk stops here with nothing to report. Of the errors a strict
    parse raises, one naming an option is final: an unknown option is the defect, and a
    known option missing its value stopped the parser before it bound the positionals, so
    its leftovers are not extra arguments. Click converts values before it looks for extra
    arguments, so a value that fails conversion -- usually a placeholder -- hides them, and
    a lenient parse recovers the leftovers instead. A conversion error hides a missing
    required parameter too, so the lenient path looks for one first. Click's parser consumes
    the list it is given, so each parse gets its own. An exit is a fallback for any other
    callback that ends the command.
    """
    args = [str(token) for token in tokens]
    if not args or _gives_action_option(command, name, args, parent):
        return None, None
    try:
        strict = command.make_context(name, list(args), parent=parent, resilient_parsing=False)
        return strict, None
    except typer.Exit, SystemExit:
        return None, None
    except typer.TyperException as error:
        if hasattr(error, "option_name"):
            return None, _unknown_option(error, path)
    invalid_choice = _invalid_choice(command, name, args, parent, path, tokens)
    if invalid_choice is not None:
        return None, invalid_choice
    missing = _missing_required(command, name, args, parent, path)
    context = command.make_context(name, args, parent=parent, resilient_parsing=True)
    return context, missing or _unexpected_argument(context, path, tokens)


def _choice_values(parameter: Any) -> set[str] | None:
    """Finite choice strings allowed by a Click Choice or Typer Enum/Literal annotation."""
    param_type = getattr(parameter, "type", None)
    if param_type is not None and hasattr(param_type, "choices"):
        return {str(c) for c in param_type.choices}
    ann = getattr(parameter, "annotation", None) or getattr(
        getattr(parameter, "type_descriptor", None), "annotation", None
    )
    if ann is None:
        return None
    origin = get_origin(ann)
    if origin in (Union, UnionType):
        parts = [a for a in get_args(ann) if a is not type(None)]
        ann = parts[0] if len(parts) == 1 else ann
        origin = get_origin(ann)
    if origin is Literal:
        return {str(a) for a in get_args(ann)}
    if isinstance(ann, type) and issubclass(ann, Enum):
        return {str(m.value) for m in ann}
    return None


def _invalid_choice(
    command: Any,
    name: str,
    args: list[str],
    parent: Any,
    path: str,
    tokens: Sequence[ArgvToken],
) -> CommandReferenceFinding | None:
    """Return an INVALID_CHOICE finding when a parsed literal option value violates choices."""
    placeholder_vals = {str(t) for t in tokens if isinstance(t, ArgvPlaceholder)}
    probe = command.make_context(name, [], parent=parent, resilient_parsing=True)
    opts, _, _ = command.make_parser(probe).parse_args(list(args))
    for parameter in command.get_params(probe):
        choices = _choice_values(parameter)
        if not choices or parameter.name not in opts:
            continue
        raw = opts[parameter.name]
        values = raw if isinstance(raw, (list, tuple)) else [raw]
        for val in values:
            if val is None:
                continue
            text = str(val)
            if text not in placeholder_vals and text not in choices:
                return _found(
                    CommandReferenceDefect.INVALID_CHOICE,
                    path,
                    f"{_parameter_token(parameter)} {text}",
                )
    return None


def _gives_action_option(command: Any, name: str, args: list[str], parent: Any) -> bool:
    """Whether `args` hands `command` one of its own action options, without parsing them.

    An action option is eager, or keeps its value from the command, so it exists for its
    callback. Only the option parser runs, on a context parsed from no arguments, so no
    callback sees these tokens. A group's parser stops at its subcommand, so
    `scan gitleaks --help` gives `--help` to `gitleaks`, not to `scan`, and the missing
    `gitleaks` is still found.
    """
    probe = command.make_context(name, [], parent=parent, resilient_parsing=True)
    _, _, given = command.make_parser(probe).parse_args(list(args))
    return any(parameter.is_eager or not parameter.expose_value for parameter in given)


def _missing_required(
    command: Any, name: str, args: list[str], parent: Any, path: str
) -> CommandReferenceFinding | None:
    """The first required parameter of `command` that `args` leaves empty, as Click finds it.

    Click raises `MissingParameter` only after it converts the values before that parameter,
    so a placeholder that fails conversion hides it. Here only the option parser runs, on a
    context parsed from no arguments, as in `_gives_action_option`. Each parameter then takes
    its value with Click's own `consume_value`, from a word, an environment variable or a
    default, and Click's `value_is_missing` decides. No value is converted. A placeholder is
    one word, so it fills the argument at its position and never an option (#4862).
    """
    probe = command.make_context(name, [], parent=parent, resilient_parsing=True)
    opts, _, _ = command.make_parser(probe).parse_args(list(args))
    for parameter in command.get_params(probe):
        value, _ = parameter.consume_value(probe, opts)
        if parameter.required and parameter.value_is_missing(value):
            token = _parameter_token(parameter)
            return _found(CommandReferenceDefect.MISSING_REQUIRED, path, token)
    return None


def _parameter_token(parameter: Any) -> str:
    """The name a document writes for `parameter`: the first long name of an option, else its
    first name, and the name of an argument."""
    if parameter.param_type_name != "option":
        return str(parameter.name)
    return str(next((opt for opt in parameter.opts if opt.startswith("--")), parameter.opts[0]))


def _unknown_option(error: Exception, path: str) -> CommandReferenceFinding | None:
    """The unknown option a parse rejected, duck-typed on vendored Click's `NoSuchOption`.

    `BadOptionUsage` carries `option_name` too, for a known option missing its value; only
    `NoSuchOption` carries `possibilities`.
    """
    if not hasattr(error, "possibilities"):
        return None
    option = str(getattr(error, "option_name", ""))
    return _found(CommandReferenceDefect.UNKNOWN_OPTION, path, option)


def _unexpected_argument(
    context: Any, path: str, tokens: Sequence[ArgvToken]
) -> CommandReferenceFinding | None:
    """Report the literal or single-token arguments a command that takes no extra arguments
    left over."""
    single = {str(token) for token in tokens if isinstance(token, str) or token.single_token}
    stray = [argument for argument in context.args if argument in single]
    if context.allow_extra_args or not stray:
        return None
    return _found(CommandReferenceDefect.UNEXPECTED_ARGUMENT, path, " ".join(stray))


def _literal_subcommand(
    context: Any | None, tokens: Sequence[ArgvToken]
) -> tuple[str, Sequence[ArgvToken]] | None:
    """The literal subcommand name a group's parse left over, and the tokens after it."""
    if context is None:
        return None
    # Vendored Click keeps the subcommand name in `_protected_args`, with no public
    # accessor. A group parses no positionals of its own, so what it leaves is a suffix of
    # its tokens. If Typer renames the attribute, the walk fails here, loudly.
    leftover = len(context._protected_args) + len(context.args)
    tail = tokens[len(tokens) - leftover :]
    head = tail[0] if tail else None
    if head is None or isinstance(head, ArgvPlaceholder):
        return None
    return head, tail[1:]


def _child(group: Any, context: Any, name: str) -> Any | None:
    """The subcommand `name` of `group`, or None when the group has no such command."""
    try:
        _, child, _ = group.resolve_command(context, [name])
    except typer.TyperException:
        return None
    return child


def _found(defect: CommandReferenceDefect, path: str, token: str) -> CommandReferenceFinding:
    return CommandReferenceFinding(defect=defect, command_path=path, token=token)


@cache
def _root_command() -> Any:
    """The `devops` group itself, whose own options precede the command name."""
    from devops_cli.main import app

    return typer.main.get_command(app)


def _module_command(command_name: str) -> Any | None:
    """The command `main._delegate` hands a top-level command's arguments to, if any."""
    from devops_cli.main import _COMMAND_SPECS

    spec = _COMMAND_SPECS.get(command_name)
    return None if spec is None else module_click_command(spec[0])


@cache
def module_click_command(module_path: str) -> Any | None:
    """The command Typer builds from a command module's `app`, built once per process.

    A build evaluates every parameter annotation in the module, most of a second across all
    of them, and documentation generation and the resolver share each build.
    """
    app = getattr(import_module(module_path), "app", None)
    return None if app is None else typer.main.get_command(app)


def reset_command_resolver_cache() -> None:
    """Clear the cached root and module Click commands."""
    _root_command.cache_clear()
    module_click_command.cache_clear()


def _command_declares_dry_run(cmd: Any) -> bool:
    """Whether a Click command declares a --dry-run option."""
    return any(
        param.name == "dry_run" or "--dry-run" in getattr(param, "opts", [])
        for param in getattr(cmd, "params", [])
    )


_MODE_FLAGS: Final[frozenset[str]] = frozenset({"--dry-run", "--plan", "--confirm"})


def _has_active_mode_flag(leaf_cmd: Any, leaf_ctx: Any) -> bool:
    """Whether parsed options already include `--dry-run`, `--plan`, or `--confirm`."""
    for param in getattr(leaf_cmd, "params", ()):
        opts = getattr(param, "opts", ())
        if any(opt in _MODE_FLAGS for opt in opts) and bool(leaf_ctx.params.get(param.name)):
            return True
    return False


def _build_forwarded_args(
    initial_tokens: list[str],
    consumed: int,
    is_root_level: bool,
    *,
    has_mode_flag: bool | None = None,
) -> list[str]:
    """Insert --dry-run after the command path unless a mode flag is already present (#8612)."""
    if has_mode_flag is None:
        tail = initial_tokens[consumed:]
        own_tail = tail[: tail.index("--")] if "--" in tail else tail
        has_mode_flag = any(token in _MODE_FLAGS for token in own_tail)
    if has_mode_flag:
        return initial_tokens[1:] if is_root_level else list(initial_tokens)
    inserted = [*initial_tokens[:consumed], "--dry-run", *initial_tokens[consumed:]]
    return inserted[1:] if is_root_level else inserted


def _descend_subcommand(
    curr_cmd: Any, curr_name: str, tokens: list[str], parent_ctx: Any
) -> tuple[Any, str, list[str], Any, int] | None:
    """Descend one group level if a subcommand is named in tokens."""
    if (
        not hasattr(curr_cmd, "resolve_command")
        or not callable(curr_cmd.resolve_command)
        or not tokens
    ):
        return None
    parse_tokens = list(tokens)
    ctx = curr_cmd.make_context(curr_name, parse_tokens, parent=parent_ctx, resilient_parsing=False)
    if not parse_tokens:
        return None
    sub_name, sub_cmd, remaining_args = curr_cmd.resolve_command(ctx, list(parse_tokens))
    if sub_name is None:
        return None
    consumed = len(tokens) - len(remaining_args)
    return sub_cmd, sub_name, remaining_args, ctx, consumed


def _walk_to_leaf(
    top_cmd: Any, initial_name: str, initial_tokens: list[str]
) -> tuple[Any, Any | None, int]:
    """Walk subcommands down to the leaf command and parse its arguments."""
    curr_cmd = top_cmd
    curr_name = initial_name
    tokens = list(initial_tokens)
    parent_ctx = None
    consumed = 0

    while True:
        step = _descend_subcommand(curr_cmd, curr_name, tokens, parent_ctx)
        if step is None:
            break
        curr_cmd, curr_name, tokens, parent_ctx, step_consumed = step
        consumed += step_consumed

    if not _command_declares_dry_run(curr_cmd):
        return curr_cmd, None, consumed

    leaf_ctx = curr_cmd.make_context(curr_name, tokens, parent=parent_ctx, resilient_parsing=False)
    return curr_cmd, leaf_ctx, consumed


def resolve_proxy_dry_run(
    mod_path: str, cmd_name: str, args: list[str]
) -> tuple[bool, list[str] | None]:
    """Resolve a delegated command under dry-run and prepare forwarded arguments.

    Returns (True, forwarded_args) if the leaf command declares --dry-run or has class
    'no-external-request', or (False, None) if it does not (so the caller prints the generic preview line).
    Raises ClickException if the command does not resolve or its arguments do not parse.
    """
    is_root_level = cmd_name in CONST_CLI_ROOT_LEVEL_COMMANDS
    initial_tokens = [cmd_name, *args] if is_root_level else list(args)
    top_cmd = module_click_command(mod_path)
    if top_cmd is None:
        return False, None

    prog_name = "devops" if is_root_level else cmd_name
    leaf_cmd, leaf_ctx, consumed = _walk_to_leaf(top_cmd, prog_name, initial_tokens)

    from devops_cli.dry_run.decorator import get_dry_run_class

    cmd_class = get_dry_run_class(leaf_cmd)
    declares_dry_run = _command_declares_dry_run(leaf_cmd)

    if cmd_class == "no-external-request" and not declares_dry_run:
        return True, list(args)

    if not declares_dry_run or leaf_ctx is None:
        return False, None

    if bool(leaf_ctx.params.get("dry_run", False)):
        return True, list(args)

    return True, _build_forwarded_args(
        initial_tokens,
        consumed,
        is_root_level,
        has_mode_flag=_has_active_mode_flag(leaf_cmd, leaf_ctx),
    )
