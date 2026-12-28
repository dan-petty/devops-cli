# Tasks

## 1. Read the keys of a rule file in any letter case

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `.gitleaks.toml`. Changes: `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_gate.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/test_brain_gate.py`, beside `test_private_rule_file_with_extend_path_blocks_public_promotion`. Use `tmp_path` and the `_settings(private_rules_path=...)` helper of that file, write each rule file with `encoding="utf-8"`, and assert on `load_private_rules` and, where a label is named, on `gate_text`. Add the four files of the issue: rule `own` (`regex = 'zzz'`) plus rule `second` with `Regex = 'example[.]org'` (rules are `own` and `second`, and the pattern of `second` matches `x.example.org`); rule `own` plus a rule with `ID = 'second'` and `regex = 'example[.]org'` (`public_allowed` is True); rule `own` plus `[Extend]` with `path = 'far.toml'` (`public_allowed` is False and `own` stays); rule `own` plus `[extend]` with `Path = 'far.toml'` (`public_allowed` is False and `own` stays). Add a file with `[[Rules]]`, `id = 'own'` and `regex = 'zzz'` (returns `own`, `public_allowed=True`). Add a file with one rule that holds `id = 'own'`, `Regex = 'example[.]org'` and then `regex = 'zzz'` (returns one rule `own` and `public_allowed=False`, also on a second call). Add the usual-case regression file: `[extend]` `useDefault = true`, and `[[rules]]` with `id = 'own'`, `regex = 'zzz'`, `secretGroup = 1` and `regexTarget = 'secret'` (returns `own` with pattern `zzz` and `secret_group` 1, `public_allowed=True`, and `gate_text` on a clean text has no private label). On the base, the `Regex`, `ID`, `[[Rules]]`, `[Extend]` and `Path` tests fail with only `own` and `public_allowed=True`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py` (fails before 1.2, passes after)
- [ ] 1.2 Add a private helper `_lowercase_keys` in `src/devops_cli/roadmap/brain_gate.py` that returns a copy of a parsed TOML value with every mapping key lowered, recursing into mappings and into lists of mappings, and returning every other value as is. When a mapping names one key in two cases, `load_private_rules` returns `public_allowed=False` with the compiled rules, and the cache keeps that mark (D2). Apply it to the result of `tomllib.loads` in `_compile_gitleaks_toml` and in `load_private_rules`, so `_compile_gitleaks_data`, `_compile_rule_allowlists` and `_has_extend_path` receive a lowered table. Change the `secretGroup` lookup in `_compile_gitleaks_data` to `secretgroup`. Keep the other lookups, the cache, the public rule loader and the call sites unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_gate.py`, `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/roadmap/brain_evidence.py`. Changes: none.

- [ ] 2.1 Run the tests of the gate and of its call sites, and the static checks of the changed files.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_gate.py tests/roadmap/test_brain_memory.py tests/commands/test_brain_status_and_export.py tests/roadmap/test_brain_verdicts.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/brain_gate.py tests/roadmap/test_brain_gate.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/brain_gate.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11996-read-rule-file-keys-in-any` after every task is ticked and the checks pass, so the delta writes the requirements into `openspec/specs/project-brain/gate/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pre-commit run openspec-validate --all-files` and `uv run pytest -n 4 tests/roadmap/test_brain_gate.py`, and post in one comment on #11996 that the hook exits 0, the tests pass, and `openspec/specs/project-brain/gate/spec.md` names the any-letter-case reading of the rule file keys.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
