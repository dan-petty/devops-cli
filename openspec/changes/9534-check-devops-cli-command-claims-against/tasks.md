# Tasks

## 1. Skip the command spans of the devops-cli clone

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/roadmap/steps/docs_audit.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. Changes: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/roadmap/steps/docs_audit.py`.

- [ ] 1.1 Write the three tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, beside the claims cases (`:818-1010`), and run them. `test_claims_skip_command_spans_of_a_clone_that_holds_the_cli` builds `tmp_path/openspec/specs/demo/spec.md` with a requirement that holds the inline span `devops k8s valkey-roadmap-check --not-a-real-option-xyz`, creates `tmp_path/src/devops_cli`, and asserts `docs_audit_module.collect_claim_groups(REPO, tmp_path, (), check_commands=False) == []`. `test_claims_resolve_command_spans_of_a_clone_with_no_cli_source` builds the same spec with no `src/devops_cli`, calls `docs_audit_module.collect_claim_groups(REPO, tmp_path, ())`, and asserts one group with check `claims`, one finding with rule `missing-command-claim`, and a text that holds `--not-a-real-option-xyz` and `unknown option`. `test_docs_audit_passes_the_command_flag_from_the_clone` monkeypatches `docs_audit_module.collect_claim_groups` with a recorder that appends its `kwargs` and returns `[]`, monkeypatches `docs_audit_module._check_stale_docs`, `docs_audit_module._check_code_with_no_doc` and `docs_audit_module._check_drift` to return `[]`, calls `docs_audit_module._collect_groups(REPO, clone, tmp_path)` for a clone with `src/devops_cli` and for one without, and asserts `calls == [{"check_commands": False}, {}]`. Add `assert docs_audit_module is not None` to each test. Run the command and confirm the first test fails with `TypeError` and the third fails on the recorded arguments; the second test passes before and after, because it guards the default.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_skip_command_spans or claims_resolve_command_spans or passes_the_command_flag"`

- [ ] 1.2 Add `check_commands: bool = True` as a keyword-only parameter of `collect_claim_groups` (`src/devops_cli/roadmap/steps/docs_audit_claims.py:341`) and `_audit_span` (`:276`), forward it from the loop at `:373`, and make `_audit_span` return `[]` for a `_DEVOPS_CMD_RE` span when the flag is false, right after the `if _DEVOPS_CMD_RE.match(span):` line at `:288`, before the `refs` list at `:289`. Keep the default `True`, so each existing caller keeps the runner resolver.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_skip_command_spans or claims_resolve_command_spans"`

- [ ] 1.3 In `_collect_groups` (`src/devops_cli/roadmap/steps/docs_audit.py:671`), compute `holds_cli = (clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()` once. Call `collect_claim_groups(repo, clone_dir, markdown_files, check_commands=False)` when `holds_cli` is true, and `collect_claim_groups(repo, clone_dir, markdown_files)` otherwise. Use `holds_cli` for the `if` at `:678` too, and keep the order of the groups.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "passes_the_command_flag"`

- [ ] 1.4 Run the test file and confirm every test passes.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 2. Run the repository checks

- [ ] 2.1 Validate the change with OpenSpec.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

- [ ] 2.2 Run the lint target and correct each finding.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9534-check-devops-cli-command-claims-against`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_skip_command_spans or claims_resolve_command_spans or passes_the_command_flag"` on the merged tree and post the passed count in one comment on #9534. The run must give 3 passed.
- Pending an agent: after the release that holds this fix, run `uv run devops roadmap step docs-audit --repo dan-petty/devops-cli` on a commit whose docs name an option that the runner release does not hold, and post in one comment on #9534 the number of `missing-command-claim` findings for `openspec/specs/roadmap-state/store/spec.md`. The plan must give 0.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
