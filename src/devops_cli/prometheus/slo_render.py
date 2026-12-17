"""Render Prometheus SLO rule groups with `sloth generate` and splice into Helm values (#7504)."""

from __future__ import annotations

import argparse
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import yaml

from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import ConfigurationError
from devops_cli.output import write_stdout
from devops_cli.prometheus.slo_specs import SLO_WINDOW_DAYS, load_slo_specs

SLO_GROUPS_START_MARKER: Final = "# BEGIN slo-rules"
SLO_GROUPS_END_MARKER: Final = "# END slo-rules"
DEFAULT_SLO_SPECS_DIR: Final = Path("k8s/devops/monitoring/slos")
DEFAULT_SLO_VALUES_FILE: Final = Path("k8s/devops/monitoring/prometheus-rules-values.yaml")
DEVTOOLS_IMAGE_REF: Final = "ghcr.io/dan-petty/devtools"
_YAML_WIDTH: Final = 100
# Sloth records the error ratio of the period as the mean of the 5-minute ratios by default. A
# window with no event gives 0/0, and one such NaN makes the record NaN for the whole period. A
# window with little traffic also weighs as much as a busy one. With this option the record divides
# the events of the period (#10470).
_EVENT_PERIOD_PLUGIN: Final = (
    '{"id":"sloth.dev/core/sli_rules/v1","priority":0,"config":{"disableOptimized":true}}'
)


class _ValuesDumper(yaml.SafeDumper):
    """YAML dumper that keeps multi-line PromQL expressions in literal block style."""


def _represent_text(dumper: yaml.SafeDumper, text: str) -> yaml.ScalarNode:
    style = "|" if "\n" in text else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", text, style=style)


_ValuesDumper.add_representer(str, _represent_text)


def resolve_sloth_binary() -> str:
    """Resolve `sloth` on PATH or raise `ConfigurationError` naming `sloth` and devtools image."""
    binary = shutil.which("sloth")
    if binary is None:
        raise ConfigurationError(
            f"`sloth` binary not found on PATH; install it or run inside {DEVTOOLS_IMAGE_REF}."
        )
    return binary


def sloth_generate_command(
    spec_path: Path,
    output_path: Path,
    *,
    binary: str = "sloth",
) -> list[str]:
    """Build the `sloth generate` command for one spec: the 28-day period, computed from events."""
    return [
        binary,
        "generate",
        "--default-slo-period",
        f"{SLO_WINDOW_DAYS}d",
        "--slo-plugins",
        _EVENT_PERIOD_PLUGIN,
        "-i",
        str(spec_path),
        "-o",
        str(output_path),
    ]


def render_sloth_groups(specs_dir: Path = DEFAULT_SLO_SPECS_DIR) -> list[dict[str, Any]]:
    """Run `sloth generate` for every spec in `specs_dir` and return all generated rule groups."""
    binary = resolve_sloth_binary()
    specs = load_slo_specs(specs_dir)
    groups: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="sloth-render-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for spec in specs:
            out_path = tmp_root / f"{spec.path.stem}.rules.yaml"
            cmd = sloth_generate_command(spec.path, out_path, binary=binary)
            result = run_subprocess(cmd, capture_output=True, text=True, check=False)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "").strip()
                raise ConfigurationError(
                    f"sloth generate failed for {spec.path} (exit {result.returncode}): {detail}"
                )
            rendered = yaml.safe_load(out_path.read_text(encoding="utf-8"))
            if not isinstance(rendered, dict) or not isinstance(rendered.get("groups"), list):
                raise ConfigurationError(f"sloth generate produced no rule groups for {spec.path}.")
            groups.extend(rendered["groups"])
    return groups


def _marker_index(lines: Sequence[str], marker: str, path: Path, after: int = -1) -> int:
    for index, line in enumerate(lines):
        if index > after and line.strip() == marker:
            return index
    raise ConfigurationError(f"{path}: the file holds no `{marker}` line")


def _groups_text(groups: Sequence[dict[str, Any]], indent: str) -> list[str]:
    dumped = yaml.dump(list(groups), Dumper=_ValuesDumper, sort_keys=False, width=_YAML_WIDTH)
    return [f"{indent}{line}" if line else line for line in dumped.splitlines()]


def splice_slo_groups(path: Path, groups: Sequence[dict[str, Any]]) -> None:
    """Replace only the text between `# BEGIN slo-rules` and `# END slo-rules` in `path`."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = _marker_index(lines, SLO_GROUPS_START_MARKER, path)
    end = _marker_index(lines, SLO_GROUPS_END_MARKER, path, after=start)
    indent = lines[start][: len(lines[start]) - len(lines[start].lstrip())]
    body = _groups_text(groups, indent)
    path.write_text("\n".join([*lines[: start + 1], *body, *lines[end:]]) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> None:
    """Render Sloth SLO specs and either print YAML or splice into the Prometheus values file."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "specs",
        nargs="?",
        type=Path,
        default=DEFAULT_SLO_SPECS_DIR,
        help="the folder of the Sloth specs (default: k8s/devops/monitoring/slos)",
    )
    parser.add_argument(
        "rule_file",
        nargs="?",
        type=Path,
        default=DEFAULT_SLO_VALUES_FILE,
        help="the values file with marker comments",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="splice the generated groups between the markers in the values file",
    )
    arguments = parser.parse_args(argv)
    groups = render_sloth_groups(arguments.specs)
    if arguments.write:
        splice_slo_groups(arguments.rule_file, groups)
    else:
        write_stdout(yaml.dump(groups, Dumper=_ValuesDumper, sort_keys=False, width=_YAML_WIDTH))


if __name__ == "__main__":
    main()


__all__ = [
    "DEFAULT_SLO_SPECS_DIR",
    "DEFAULT_SLO_VALUES_FILE",
    "DEVTOOLS_IMAGE_REF",
    "SLO_GROUPS_END_MARKER",
    "SLO_GROUPS_START_MARKER",
    "main",
    "render_sloth_groups",
    "resolve_sloth_binary",
    "sloth_generate_command",
    "splice_slo_groups",
]
