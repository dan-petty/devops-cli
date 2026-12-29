# Proposal

## Why

The `command_class` label of a roadmap `shell` call holds the first word of the command (#12103). A roadmap agent starts most commands with a change of folder, such as `cd <clone> && pytest -q tests/x.py`, so the class is `cd`, and a `uv run pytest` call has the class `uv`. The rule `RoadmapToolErrorsRise` leaves out the `exit_nonzero` errors of `command_class="pytest"`, so a failed pytest run after `cd` or `uv run` counts as a tool error.

## What Changes

- `command_class` in `src/devops_cli/roadmap/tool_metrics.py` parses the command with `tree-sitter-bash` and names the first simple command that is not `cd`.
- For a command `uv run <command>`, the class is the class of `<command>`. If the word after `uv run` is an option, the class stays `uv`.
- A command that holds only `cd` keeps the class `cd`. A command that the Bash parser cannot parse keeps the first-word rule, as now.
- `redact_text`, the base name of a path, the fixed list `SHELL_COMMAND_CLASSES` and the class `other` stay. The change records no argument.
- The requirements `Shell command class` and `Tool call counter labels` of `openspec/specs/roadmap-tool-errors/spec.md` state the new rule, and the description of `devops_cli_roadmap_shell_calls_total` in `src/devops_cli/telemetry/instruments.py` states it too. `docs/TELEMETRY.md` is generated again from that description.
- A new test in `tests/roadmap/test_roadmap_tool_error_classes.py` proves each case, and it fails on the old code.
- The rule `RoadmapToolErrorsRise` and its limits do not change.

The change carries a spec delta, because the `command_class` label of a metric of the roadmap stage job and of the roadmap implement job is observable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`: the requirement `Shell command class` states that the class names the first non-`cd` simple command and the command after `uv run`, and the requirement `Tool call counter labels` states the same rule for the `command_class` label of `devops_cli_roadmap_tool_calls_total`.

## Impact

- `src/devops_cli/roadmap/tool_metrics.py`: the body of `command_class`.
- `src/devops_cli/telemetry/instruments.py`: the description of `devops_cli_roadmap_shell_calls_total`.
- `docs/TELEMETRY.md`: generated again from the instruments.
- `openspec/specs/roadmap-tool-errors/spec.md`: two requirements, through the delta of this change.
- `tests/roadmap/test_roadmap_tool_error_classes.py`: the new test cases.
- No dependency change: `tree-sitter-bash==0.25.1` is in `pyproject.toml:57`.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `command_class` at `src/devops_cli/roadmap/tool_metrics.py:98-108` splits the command text on white space, removes leading `NAME=value` words and reads one word, so `cd /work/repo && pytest -q tests/x.py` gives `cd` and the class does not name the command that ran.
- `tree-sitter-bash==0.25.1` is a pinned dependency (`pyproject.toml:57`), and `src/devops_cli/ai/ast/engine.py:56-68` and `:590-593` load a `tree_sitter.Parser` with the grammar package `tree_sitter_bash`.
- The prompt of the issue reads from Prometheus. The plan makes no claim from Prometheus and reads none; the code at `src/devops_cli/roadmap/tool_metrics.py:98-108` and the parse trees in `design.md` show the fault and the fix offline.

## Existing Tool Considered

The alternatives check in the issue body records `tree-sitter-bash` with the verdict `in-use`, MIT, last activity 2025-12-02, and records that the tool is not maintained. The project already depends on it at `pyproject.toml:57` and loads its Bash grammar at `src/devops_cli/ai/ast/engine.py:68`, so the change adds no dependency. The block lists no lacks.

- Chosen: `tree-sitter-bash`. The grammar reads the command list, the separate simple commands of it, and compound and chained commands.
- Rejected: `shlex` of the standard library. It splits words but gives no commands of a list, so a split on operator words must handle `;`, `|`, newlines and quoting itself.
- Internal code the change deletes: the word-split body of `command_class` at `src/devops_cli/roadmap/tool_metrics.py:98-108` moves to a fallback helper, and the tree walk replaces it. The `command_class` signature and its callers at `tool_metrics.py:363-365` stay.
