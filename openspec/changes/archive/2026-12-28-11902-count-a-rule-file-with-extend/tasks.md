# Tasks

## 1. Mark a private rule file with extend.path as partial

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `src/devops_cli/config/settings.py`. Changes: `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_gate.py`.

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_brain_gate.py`. Use `tmp_path` and `_settings(private_rules_path=...)`, as in `test_missing_and_empty_private_rules_file_block_public_promotion`. Add a test for a private rule file with `[extend]` and `path = 'far.toml'` plus one own rule: `load_private_rules` returns the own rule and `public_allowed=False`, `gate_text` sets `private_rule:<own-id>` on a text that matches the own rule, and it sets no label for a rule of `far.toml`. Add a test for a file with `[extend]` and `useDefault = true` plus one valid rule: `load_private_rules` returns the rule and `public_allowed=True`, and `gate_text` on a clean text has no private label and `public_allowed=True`. On the base, the `extend.path` test fails because `load_private_rules` returns `public_allowed=True`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py` (fails before 1.2, passes after)
- [x] 1.2 Change `load_private_rules` in `src/devops_cli/roadmap/brain_gate.py` to parse the private TOML once, compile its own `[[rules]]`, and inspect `[extend]`. When `extend` is a table with a string `path` that has non-whitespace text, return the own rules with `public_allowed=False`. Keep `extend.useDefault` allowed. Store `(rules, public_allowed)` in `_PRIVATE_RULES_CACHE` and return the stored pair on a cache hit. Do not read the file that `extend.path` names, and do not change the public rule loader or call sites.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/roadmap/brain_status.py`. Changes: none.

- [x] 2.1 Run the targeted tests and the static checks of the changed files.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py tests/roadmap/test_brain_memory.py tests/commands/test_brain_status_and_export.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11902-count-a-rule-file-with-extend` after every task is ticked and the checks pass, so the delta writes the requirements into `openspec/specs/project-brain/gate/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pre-commit run openspec-validate --all-files` and post in one comment on #11902 that the hook exits 0 and `openspec/specs/project-brain/gate/spec.md` names the `extend.path` case.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
