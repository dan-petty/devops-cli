# Design

## Context

- `devops openspec archive` wraps upstream `openspec archive`. `archive_commands` already builds `["archive", change, "--yes"]` (`src/devops_cli/openspec/archive.py:42`), and `plan_archive` prints that argv on a dry run, so the wrapper holds no prompt of its own.
- ADR 0037 (`docs/adr/0037-tool-commands-mirror-and-pass-through-options.md:30`) asks a command that runs a tool to take the command names and the options of the tool and pass its arguments through.
- `HELP.openspec.archive` (`src/devops_cli/lang/en/help.py:2723-2730`) is the text of the command. `devops docs generate` copies it into `docs/commands/openspec.md:169` and the command matrix of `docs/CLI_REFERENCE.md:97`.
- The hint resolver looks a usage error up as `(command_path, typed)` for an unknown command and as `(command_path, option_name)` for an unknown option, and falls back to the cross-group lookup of an existing command path (`src/devops_cli/core/usage_hints.py:173-189`). A hint may cite a `devops` command, and `test_hint_table_commands_resolve_with_command_resolver` resolves every backticked one against the live tree (`tests/core/test_usage_hints.py:216-223`).
- The implement prompt is project-neutral by #8040: the instructions of the run name no `devops` command, and they archive with `openspec archive <change> --yes` (`openspec/specs/roadmap-implement-job/agent/spec.md:20-25`).

## Goals / Non-Goals

**Goals:**

- The three observed forms succeed, or exit 2 with one hint line that names the right form.
- The help of `devops openspec archive` teaches no form that fails on the wrapper.
- The generated command pages and the command matrix match the new help.

**Non-Goals:**

- No change to the sequence or the argv of the upstream `openspec` calls.
- No new code in the hint resolver, and no third-party suggestion library.
- No change to `src/devops_cli/ai/tasks/roadmap_implement.md`, and no reversal of the neutral prompt of #8040.
- No MCP exposure: `devops openspec archive` is not in the exposure table.

## Decisions

- **`-y/--yes` is a declared no-op.** The option mirrors upstream `openspec archive` as ADR 0037 asks, and `archive_commands` keeps passing `--yes` itself, so no code path reads the parameter. Its help line says so, and a `# NOTE (Design Justification - ADR 0037)` comment above the declaration says why an option that changes nothing is there.
- **The help names the upstream call as "archive with upstream `openspec archive`, with no prompt".** The help describes the call that the command makes. It no longer prints `openspec archive <change> --yes`, because an agent copies that text onto the wrapper, which is the 19 `unknown_option` errors of the item.
- **The roadmap and Prometheus forms become table rows, not code.** The resolver already covers a deleted command (`by_design`, `ci`, #8578) and a renamed option (`other_name`, `--format` on `pr list`). Six rows carry the whole change.
- **The hint text names no deleted command as a backticked `devops` command.** The resolver test resolves every backticked `devops` command of a hint, so `devops roadmap plan-check` in a hint would fail the test. The rows write the removed names as plain text and cite only `devops openspec validate <change> --strict`.
- **The implement prompt keeps `openspec archive <change> --yes`.** The upstream form works in every repository that holds `openspec/changes/`, and the accepted `--yes` makes the mixed form work on the wrapper. A prompt that names `devops openspec archive <change>` would break the neutrality requirement and its scenario for every other repository.

## Rejected alternatives

- **Leave the wrapper without `-y/--yes`.** `uv run devops openspec archive 1900-widget-export --yes --dry-run` exits 2 with `Error: No such option: --yes (Possible options: --dry-run, --json, --no-validate, --skip-specs)`, and upstream `openspec archive --help` lists `-y, --yes`, so ADR 0037 asks for the option.
- **Keep the help form `openspec archive <change> --yes`.** `uv run devops openspec archive --help` prints that form today, and the item records 19 `unknown_option` errors of `openspec archive` in 7 days.
- **Change `src/devops_cli/ai/tasks/roadmap_implement.md:15` to `devops openspec archive <change>`.** `openspec/specs/roadmap-implement-job/agent/spec.md:20-25` requires the instructions of the run to name no command of devops-cli, and its scenario `A repository with another layout` fails on a prompt that names one. The item's own metric reaches 0 through the accepted option, so no prompt change is needed.
- **Map the typed forms with a Click plugin or a new resolver rule.** The alternatives check of 2026-12-09 found only click-didyoumean, which suggests a mistyped existing name by string distance. `_cross_group_hint` (`src/devops_cli/core/usage_hints.py:142-158`) matches existing command paths only, so neither maps a deleted command or a renamed option.
- **Backtick the removed command in the roadmap hint.** `test_hint_table_commands_resolve_with_command_resolver` (`tests/core/test_usage_hints.py:216-223`) resolves each backticked `devops` command and would fail on `devops roadmap plan-check`.

## Risks / Trade-offs

- A declared option that no code reads looks like dead code → the option help and the NOTE comment name ADR 0037, and a test proves that a run with the option records the same upstream call.
- A hint that cites a command which does not resolve fails the table test → the rows cite only `devops openspec validate <change> --strict`, `devops prometheus query` and `devops prometheus query-range`, which `resolve_devops_argv` accepts.
- A hint that repeats what Click's `difflib` already suggests fails `test_hint_table_does_not_duplicate_click_difflib_targets` → `difflib.get_close_matches` returns no match for `plan-check`, `plan-recheck`, `check-plan`, `-o` or `--output` against the names and options of their commands.
- The help change leaves a stale generated page → the group regenerates with `uv run devops docs generate` and proves it with `uv run devops docs check`.

## Open Questions

- Whether a later item names the devops archive form in the implement prompt is an owner decision that reverses #8040. It changes neither the specs of this change nor its tasks, and this change files no item for it.
