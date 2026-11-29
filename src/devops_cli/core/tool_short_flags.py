"""Versioned tool short-flag records and CLI wrapper collision checks (#5229)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from devops_cli.core.command_resolver import module_click_command


@dataclass(frozen=True)
class ToolShortFlagsSpec:
    """Recorded upstream CLI version and short-flag mappings for one wrapped tool."""

    tool: str
    version: str
    short_flags: Mapping[str, str]


@dataclass(frozen=True)
class WrapperToolSpec:
    """Binds a `devops` CLI wrapper command path to the external tool it invokes."""

    command_path: str
    module_path: str
    subcommand: str
    tool: str
    devops_owned_options: frozenset[str] = frozenset()
    option_aliases: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ShortFlagCollision:
    """One short-flag collision between a `devops` wrapper option and its wrapped tool."""

    command_path: str
    tool: str
    param_name: str
    short_flag: str
    wrapper_long_option: str
    tool_long_option: str
    reason: str

    def format_message(self) -> str:
        """Render a concise diagnostic describing the collision."""
        return (
            f"{self.command_path} parameter '{self.param_name}' binds '{self.short_flag}' "
            f"to '{self.wrapper_long_option}' ({self.reason}), while {self.tool} "
            f"defines '{self.short_flag}' as '{self.tool_long_option}'"
        )


TOOL_SHORT_FLAGS: Final[dict[str, ToolShortFlagsSpec]] = {
    "trivy": ToolShortFlagsSpec(
        tool="trivy",
        version="0.76.2",
        short_flags={
            "-c": "--config",
            "-d": "--debug",
            "-f": "--format",
            "-o": "--output",
            "-q": "--quiet",
            "-s": "--severity",
            "-t": "--template",
            "-v": "--version",
        },
    ),
    "pytest": ToolShortFlagsSpec(
        tool="pytest",
        version="9.2.0",
        short_flags={
            "-c": "--config-file",
            "-d": "--dist=load",
            "-f": "--looponfail",
            "-h": "--help",
            "-k": "-k",
            "-l": "--showlocals",
            "-m": "-m",
            "-n": "--numprocesses",
            "-o": "--override-ini",
            "-p": "-p",
            "-q": "--quiet",
            "-r": "--report-chars",
            "-s": "--capture=no",
            "-v": "--verbose",
            "-V": "--version",
            "-W": "--pythonwarnings",
            "-x": "--exitfirst",
        },
    ),
    "k6": ToolShortFlagsSpec(
        tool="k6",
        version="unpinned",
        short_flags={
            "-a": "--address",
            "-d": "--duration",
            "-i": "--iterations",
            "-l": "--linger",
            "-o": "--out",
            "-q": "--quiet",
            "-s": "--stage",
            "-u": "--vus",
            "-v": "--verbose",
        },
    ),
    "stern": ToolShortFlagsSpec(
        tool="stern",
        version="unpinned",
        short_flags={
            "-A": "--all-namespaces",
            "-c": "--container",
            "-h": "--help",
            "-n": "--namespace",
            "-o": "--output",
            "-s": "--since",
            "-t": "--timestamps",
            "-v": "--version",
        },
    ),
    "gh": ToolShortFlagsSpec(
        tool="gh",
        version="2.106.0",
        short_flags={
            "-a": "--assignee",
            "-A": "--author",
            "-l": "--label",
            "-L": "--limit",
            "-m": "--milestone",
            "-O": "--order",
            "-q": "--jq",
            "-R": "--repo",
            "-s": "--state",
            "-S": "--search",
            "-t": "--template",
            "-w": "--web",
        },
    ),
}

WRAPPER_TOOL_SPECS: Final[tuple[WrapperToolSpec, ...]] = (
    WrapperToolSpec(
        command_path="devops scan trivy",
        module_path="devops_cli.commands.scan",
        subcommand="trivy",
        tool="trivy",
        devops_owned_options=frozenset({"--format", "--type"}),
    ),
    WrapperToolSpec(
        command_path="devops test run",
        module_path="devops_cli.commands.test_cmd",
        subcommand="run",
        tool="pytest",
        devops_owned_options=frozenset({"--changed", "--cov"}),
        option_aliases={"--fail-fast": "--exitfirst"},
    ),
    WrapperToolSpec(
        command_path="devops test load",
        module_path="devops_cli.commands.test_cmd",
        subcommand="load",
        tool="k6",
    ),
    WrapperToolSpec(
        command_path="devops k8s stream-logs",
        module_path="devops_cli.commands.k8s",
        subcommand="stream-logs",
        tool="stern",
    ),
    WrapperToolSpec(
        command_path="devops gh metrics",
        module_path="devops_cli.commands.gh",
        subcommand="metrics",
        tool="gh",
        devops_owned_options=frozenset({"--format", "--json", "--emit-telemetry"}),
    ),
)


def _is_short_flag(opt: str) -> bool:
    return len(opt) == 2 and opt.startswith("-") and not opt.startswith("--")


def check_command_short_flag_collisions(
    command: Any,
    wrapper: WrapperToolSpec,
    tool_spec: ToolShortFlagsSpec,
) -> tuple[ShortFlagCollision, ...]:
    """Return every short-flag collision declared on `command` against `tool_spec`."""
    collisions: list[ShortFlagCollision] = []
    for param in getattr(command, "params", ()):
        opts = tuple(str(opt) for opt in getattr(param, "opts", ()))
        short_flags = tuple(opt for opt in opts if _is_short_flag(opt))
        if not short_flags:
            continue
        long_opts = tuple(opt for opt in opts if opt.startswith("--"))
        param_name = str(getattr(param, "name", "") or "")
        for short_flag in short_flags:
            if short_flag not in tool_spec.short_flags:
                continue
            tool_long = tool_spec.short_flags[short_flag]
            wrapper_long = long_opts[0] if long_opts else short_flag
            if any(long_opt in wrapper.devops_owned_options for long_opt in long_opts):
                collisions.append(
                    ShortFlagCollision(
                        command_path=wrapper.command_path,
                        tool=wrapper.tool,
                        param_name=param_name,
                        short_flag=short_flag,
                        wrapper_long_option=wrapper_long,
                        tool_long_option=tool_long,
                        reason="devops-owned option conflicts with tool short flag",
                    )
                )
                continue
            canonical_long = wrapper.option_aliases.get(wrapper_long, wrapper_long)
            if canonical_long != tool_long:
                collisions.append(
                    ShortFlagCollision(
                        command_path=wrapper.command_path,
                        tool=wrapper.tool,
                        param_name=param_name,
                        short_flag=short_flag,
                        wrapper_long_option=wrapper_long,
                        tool_long_option=tool_long,
                        reason="mismatched long option",
                    )
                )
    return tuple(collisions)


def find_short_flag_collisions(
    wrappers: Sequence[WrapperToolSpec] = WRAPPER_TOOL_SPECS,
    tool_specs: Mapping[str, ToolShortFlagsSpec] = TOOL_SHORT_FLAGS,
) -> tuple[ShortFlagCollision, ...]:
    """Walk all configured `devops` wrapper commands and return any short-flag collisions."""
    collisions: list[ShortFlagCollision] = []
    for wrapper in wrappers:
        group = module_click_command(wrapper.module_path)
        if group is None:
            raise KeyError(f"Command module '{wrapper.module_path}' could not be loaded")
        commands = getattr(group, "commands", {})
        if wrapper.subcommand not in commands:
            raise KeyError(
                f"Subcommand '{wrapper.subcommand}' missing from '{wrapper.module_path}'"
            )
        tool_spec = tool_specs[wrapper.tool]
        collisions.extend(
            check_command_short_flag_collisions(
                commands[wrapper.subcommand],
                wrapper,
                tool_spec,
            )
        )
    return tuple(collisions)
