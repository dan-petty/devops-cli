# Tasks

## 1. Count a private rule match with an empty secret group

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `.gitleaks.toml`. Changes: `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_gate.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/test_brain_gate.py`, beside `test_a_rule_file_with_keys_in_the_usual_case_keeps_its_result`. Use `tmp_path` and the `_settings(private_rules_path=...)` helper of that file, write each rule file with `encoding="utf-8"`, and assert on `load_private_rules`, on `CompiledGitleaksRule.matches` and on `gate_text`. The rule file of the issue holds `[[rules]]`, `id = 'r'`, `regex = '(?:(www)\\.)?example\\.test'` and `secretGroup = 1`. Add the four cases: `gate_text("see example.test now", ...)` gives `private_rules == ("private_rule:r",)` and `public_allowed is True`, and so does `gate_text("see www.example.test now", ...)`; the compiled rule of `load_private_rules` gives `matches("see example.test now") is True` and `matches("see www.example.test now") is True`; a file that also holds `[[rules.allowlists]]` with `regexes = ['^$']` gives `private_rule:r` for `see example.test now`; a file that also holds `[[rules.allowlists]]` with `regexes = ['www']` gives `private_rule:r` for `see example.test now` and no label for `see www.example.test now`. On the base, the tests of `see example.test now` fail: `matches` returns `False` (`src/devops_cli/roadmap/brain_gate.py:114-115`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py` (fails before 1.2, passes after)
- [ ] 1.2 In `CompiledGitleaksRule.matches` (`src/devops_cli/roadmap/brain_gate.py:106-118`), replace the empty-candidate skip (`:114-115`) with an early `return True`, so the match counts and no rule allowlist regex reads the empty candidate (design D1). Say in the docstring of `matches` that a match with an empty secret candidate is not tested against `allowlist_regexes`. Keep the fallback to `match.group(0)`, the allowlist test of a non-empty candidate (design D2) and the dataclass fields unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_evidence.py`, `src/devops_cli/roadmap/brain_review.py`. Changes: none.

- [ ] 2.1 Run the tests of the gate with the packaged public rules and the call sites of `gate_text`, and the static checks of the changed files (design D3).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py tests/roadmap/test_brain_memory.py tests/commands/test_brain_status_and_export.py tests/roadmap/test_brain_verdicts.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12014-stop-a-match-with-an-empty` after every task is ticked and the checks pass, so the delta writes both requirements into `openspec/specs/project-brain/gate/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pre-commit run openspec-validate --all-files` and `uv run pytest -n 4 tests/roadmap/test_brain_gate.py`, and post in one comment on #12014 that both commands exit 0, `tests/roadmap/test_brain_gate.py` passes, and `openspec/specs/project-brain/gate/spec.md` holds the requirement for a match with an empty `secretGroup` capture.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
