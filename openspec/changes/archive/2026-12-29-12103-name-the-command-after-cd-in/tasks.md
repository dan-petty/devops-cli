# Tasks

## 1. behavior — `command_class` names the command after `cd` and `uv run`

Kind: behavior. Reads: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/ai/ast/engine.py`. Changes: `tests/roadmap/test_roadmap_tool_error_classes.py`, `src/devops_cli/roadmap/tool_metrics.py`.

- [x] 1.1 Add failing tests to `tests/roadmap/test_roadmap_tool_error_classes.py` whose names hold `command_class`, each beside the existing `test_shell_command_class_is_other_outside_the_list` (`:856`): `cd /work/repo && pytest -q tests/x.py` is `pytest`; `cd /work/repo; git status` is `git`; `cd /work/repo && uv run pytest -q` and `uv run pytest -q` are `pytest`; `uv run --no-sync pytest -q` is `uv`; `cd /work/repo` is `cd` and `uv sync` is `uv`; `cd /work/repo && ./tool tests/secret_path` is `other` and the result holds no `secret_path`; `uv run pytest -q "unterminated` is `uv` and raises no exception. Run the tests on the base tree and see the new cases fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k command_class`
- [x] 1.2 Replace the body of `command_class` at `src/devops_cli/roadmap/tool_metrics.py:98-108` with the tree-sitter-bash walk of `design.md`: build one `tree_sitter.Parser` lazily from `tree_sitter_bash.language()`, read the `name` field of each `command` node in source order, skip a command whose redacted base name is `cd`, unwrap one `uv run <command>` when the word after `run` is no option, and classify the word through `redact_text`, `os.path.basename` and `SHELL_COMMAND_CLASSES`, else `other`. Keep today's word-split logic in a fallback helper and return it when the root node has `has_error`, when the parser is `None`, or when the tree holds no `command` node. Keep `SHELL_COMMAND_CLASSES` and the signature of `command_class`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py`

## 2. documents — the counter description and the spec delta

Kind: documents. Reads: `docs/TELEMETRY.md`, `openspec/specs/roadmap-tool-errors/spec.md`. Changes: `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`.

- [x] 2.1 Change the description of `devops_cli_roadmap_shell_calls_total` in `src/devops_cli/telemetry/instruments.py` (`:587-590`) so the `command_class` sentence names the first simple command that is not `cd` and the command after `uv run`, and regenerate `docs/TELEMETRY.md` with `uv run devops docs generate`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run the OpenSpec validation of the change, so the spec delta of `roadmap-tool-errors` holds the modified requirements `Shell command class` and `Tool call counter labels` and the scenarios of the new rule.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k command_class` on the merged `main`, and post in one comment on #12103 that `command_class` names the first non-`cd` simple command and the command after `uv run`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
