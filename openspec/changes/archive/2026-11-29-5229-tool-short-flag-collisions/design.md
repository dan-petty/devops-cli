# Design

## Decisions

- **Versioned tool map in `src/devops_cli/core/tool_short_flags.py`:** Store `ToolShortFlagsSpec` entries for `trivy` (`0.76.2`), `pytest` (`9.2.0`), `k6` (`unpinned`), `stern` (`unpinned`), and `gh` (`2.106.0`), mapping each tool's short flags (such as `-t -> --template`, `-f -> --format`, `-c -> --config-file`, `-s -> --stage`, `-t -> --timestamps`, `-l -> --label`, `-L -> --limit`) to its canonical long option.
- **Wrapper contract entries (`WrapperToolSpec`):** Map each wrapped `devops` command path (`devops scan trivy`, `devops test run`, `devops test load`, `devops k8s stream-logs`, `devops gh metrics`) to its tool key, any devops-owned options that must never claim a conflicting tool short flag (such as `--format` and `--type` on `devops scan trivy`), and explicit long-name aliases where a forwarded short flag shares the tool's option with a devops long flag (such as `--fail-fast` aliasing `--exitfirst` for `pytest -x`).
- **Live command-tree walker:** Introspect each command via `module_click_command` and report a `ShortFlagCollision` whenever a wrapper declares a short flag whose mapped long option differs from the tool's long option or claims a devops-owned option whose short flag belongs to the wrapped tool. Accept aligned short flags whose long option matches the tool (such as `stern` `-n -> --namespace`).

## Rejected alternatives

- **Executing live external CLIs (`trivy`, `k6`, `stern`, `gh`) inside tests:** Rejected because `k6` and `stern` are not installed in the devcontainer and tests must stay hermetic without starting subprocesses for external tools.
- **Renaming `--format` on `scan trivy` or `--tail` on `k8s stream-logs`:** Rejected because keeping existing long option names preserves scripts and documentation while eliminating only ambiguous short flags.
