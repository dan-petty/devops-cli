# Tasks

## 1. Path claims use the shared anchored check

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/docs/path_collector.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. Changes: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`.

- [ ] 1.1 Write the failing path tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` and run them. `test_claims_path_claims_are_anchored_at_tracked_top_level_entries` creates `ansible/playbooks/site.yaml` and no top-level `template/`, writes `openspec/specs/demo/spec.md` with the spans `template/default.tmpl` and `ansible/playbooks/nope.yaml`, and asserts one `missing-path-claim` finding for `ansible/playbooks/nope.yaml` and none for `template/default.tmpl`. `test_claims_module_uses_the_public_path_function` imports `devops_cli.roadmap.steps.docs_audit_claims` as `claims_module` in the test body and asserts `claims_module.missing_path_for_span is path_collector.missing_path_for_span`, and that `claims_module` has no `_looks_like_path` and no `_path_exists`. Do not assert on `docs_audit_module`: in this test file it is `devops_cli.roadmap.steps.docs_audit`, which never imports `missing_path_for_span`, so the test would raise `AttributeError` before and after the change. Add `assert docs_audit_module is not None` to `test_claims_path_claims_are_anchored_at_tracked_top_level_entries` only. Run the command and confirm the new tests fail on the old code.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_path_claims_are_anchored or claims_module_uses_the_public_path"`

- [ ] 1.2 In `src/devops_cli/roadmap/steps/docs_audit_claims.py`, replace `_load_repo_index` with `_load_tracked_tree`, which collects the relative paths from `list_repo_files(clone_dir)` and passes them to `tracked_tree_from_files`. Import `TrackedTree`, `missing_path_for_span` and `tracked_tree_from_files` from `devops_cli.docs.path_collector`. Delete `_looks_like_path`, `_path_exists`, `_LINE_SUFFIX_RE` and `_FILE_EXT_RE`. Change `_audit_span` to take `tree: TrackedTree` and call `missing_path_for_span(tree, span, False)` in place of the private path branch. Keep the lazy tree build: `_doc_needs_repo_index` returns true when an unmarked non-command span holds `/`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_path_claims_are_anchored or claims_module_uses_the_public_path"`

- [ ] 1.3 Update `test_claims_readme_missing_path_gives_one_docs_group` to create a tracked `src/app.py`, so `src/missing.py` is under a tracked top-level entry. Rewrite `test_claims_directory_dotted_ident_and_edge_inputs` and `test_claims_skips_span_refused_by_urlsplit` for the anchored check: `no_such_dir/`, `a/b.customext`, a dotted name and a span with a colon give no finding; invalid ADRs and a huge asset do not crash. Delete the assertions for the old private path heuristic.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_readme_missing_path or claims_directory or claims_skips_span"`

- [ ] 1.4 The living requirement "Claims and path classifiers tolerate spans rejected by urlsplit" in `openspec/specs/roadmap-docs-audit/spec.md` names `docs_audit_claims._looks_like_path`, which task 1.2 deletes. Check that the delta `openspec/changes/9535-stop-false-findings-of-the-docs/specs/roadmap-docs-audit/spec.md` MODIFIES this requirement: it names the claims check and its call of `path_collector.missing_path_for_span` in place of `docs_audit_claims._looks_like_path`, and keeps the scenario `Docs-audit claims check handles a bracketed placeholder URL span`. Keep `test_claims_skips_span_refused_by_urlsplit` (task 1.3) as the test of the scenario `https://[name]:6443/healthz`: it must give no `ValueError` and no finding for that span.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k claims_skips_span` and `$ uv run devops openspec validate 9535-stop-false-findings-of-the-docs --strict`

## 2. Remove the identifier claim rule

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. Changes: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`.

- [ ] 2.1 Write the failing identifier tests in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` and run them. `test_claims_negation_in_accepted_adr_gives_no_group_and_skips_inactive_adrs` writes an accepted ADR with the line "The name `foo_bar` is gone" and a superseded ADR with `OLD_MISSING_CONST`, then asserts `collect_claim_groups` returns no group. Rewrite `test_claims_identifier_rule_set_resolves_source_symbols_and_skips_prose_only` to assert no group for a guide that names `MAX_WORKERS` and `MAX_RETRIES`, and keep its dry-run assertions that no request and no process call occurs. Run the command and confirm the tests fail on the old code.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_negation or claims_identifier_rule_set"`

- [ ] 2.2 In `src/devops_cli/roadmap/steps/docs_audit_claims.py`, delete `_looks_like_identifier`, `_identifier_found`, `_SCREAMING_IDENT_RE`, `_SNAKE_IDENT_RE`, `_DOTTED_IDENT_RE`, `_NON_IDENT_SUFFIXES`, `_MAX_SOURCE_BYTES`, the `CONST_BINARY_EXTENSIONS` import and the corpus branch of `_load_tracked_tree`. Remove the identifier branch from `_audit_span` and the `ident_cache` from `collect_claim_groups`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_negation or claims_identifier_rule_set"` and `$ ! git grep -n "_looks_like_identifier\|_identifier_found\|missing-identifier-claim" src/devops_cli/roadmap/steps/docs_audit_claims.py`

- [ ] 2.3 Delete or rewrite the tests that assert the old identifier rule: `test_claims_accepted_adr_missing_identifier_and_skips_inactive_adrs` and the identifier assertions of `test_claims_directory_dotted_ident_and_edge_inputs`. Keep the superseded and rejected ADR skip.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 3. Command claims skip a missing required parameter

Kind: behavior. Reads: `src/devops_cli/docs/source_argv_collector.py`, `src/devops_cli/core/command_resolver.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `tests/docs/test_docs_source_argv_collector.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. Changes: the two test files, `src/devops_cli/docs/source_argv_collector.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`.

- [ ] 3.1 Write the failing command tests and run them. In `tests/docs/test_docs_source_argv_collector.py`, `test_describe_unresolved_references_keeps_only_named_defects` builds one reference for `devops gh api --paginate` (a `MISSING_REQUIRED` defect) and one for `devops nosuchcommand` (an `UNKNOWN_COMMAND` defect), asserts that the default returns both, and asserts that a `defects` set with `UNKNOWN_COMMAND` returns only the unknown command. In `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `test_claims_command_claims_skip_missing_required_parameter` writes an accepted ADR with the spans `devops gh api --paginate` and `devops nosuchcommand`, and asserts, on `collect_claim_groups` with the default `check_commands`, no `missing-command-claim` finding for the page read and one for the unknown subcommand. Run the commands and confirm the claims test fails on the old code.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_source_argv_collector.py -k keeps_only_named_defects` and `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k claims_command_claims`

- [ ] 3.2 In `src/devops_cli/docs/source_argv_collector.py`, add the keyword-only parameter `defects: Collection[CommandReferenceDefect] | None = None` to `describe_unresolved_references`, pass it to `_first_unresolved`, and make `_first_unresolved` skip a finding whose defect is not in the set. Import `CommandReferenceDefect`. Keep the default `None`, so `check_source_argv` and `check_documented_argv` report every defect.
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_source_argv_collector.py`

- [ ] 3.3 In `src/devops_cli/roadmap/steps/docs_audit_claims.py`, define `_CLAIM_COMMAND_DEFECTS` with `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and pass it to `describe_unresolved_references` in the command branch. Keep `MISSING_REQUIRED` in `CommandReferenceDefect` for the resolver.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k claims_command_claims`

## 4. Neutral claims group title

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`. Changes: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `src/devops_cli/roadmap/steps/docs_audit_claims.py`.

- [ ] 4.1 Write the failing title test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` and run it. `test_claims_group_title_uses_neutral_verb` builds a spec with one rejected path claim under a tracked top-level entry and asserts `group.title == "fix missing claim in openspec/specs/demo/spec.md"`. Run the command and confirm the test fails on the old code, whose title starts with `implement`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k claims_group_title`

- [ ] 4.2 In `src/devops_cli/roadmap/steps/docs_audit_claims.py`, replace the `verb` choice at the group title with the literal `fix`. Keep `FindingKind.FEAT` as the group kind for specs and ADRs.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k claims_group_title`

## 5. Integration checks

Kind: behavior. Reads: `openspec/changes/9535-stop-false-findings-of-the-docs/specs/docs-audit-claims/spec.md`, `openspec/specs/docs-audit-claims/spec.md`. Changes: no file.

- [ ] 5.1 Confirm the delta in `openspec/changes/9535-stop-false-findings-of-the-docs/specs/docs-audit-claims/spec.md` REMOVES the two identifier requirements and ADDS the two replacements with new scenario titles, states the anchored path rule, the command defect filter and the neutral title, and keeps the `check_commands` clause of the living spec. Confirm that `specs/roadmap-docs-audit/spec.md` of this change holds the MODIFIED urlsplit requirement of task 1.4. Do not edit the living spec by hand before archive.
  - Verification: `$ uv run devops openspec validate 9535-stop-false-findings-of-the-docs --strict`

- [ ] 5.2 Run the full claims test file, the source argv test file and the lint target, and correct each finding.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/docs/test_docs_source_argv_collector.py` and `$ make lint`

- [ ] 5.3 Confirm that no identifier rule and no private path heuristic remain.
  - Verification: `$ ! git grep -n "_looks_like_path\|_path_exists\|_looks_like_identifier\|_identifier_found\|missing-identifier-claim" src/devops_cli/roadmap/steps/docs_audit_claims.py`

## Workflow follow-up

- Archive the change as the last commit of the pull request with `uv run devops openspec archive 9535-stop-false-findings-of-the-docs`. The archive must exit 0.
- After the archive, edit the Purpose of `openspec/specs/docs-audit-claims/spec.md` to drop `source identifiers`, in the same commit. `openspec archive` keeps the existing Purpose, so the archive pull request must make this edit. Verification: `$ ! grep -n -i "identifier" openspec/specs/docs-audit-claims/spec.md`
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py -k "claims_path_claims_are_anchored or claims_module_uses_the_public_path or claims_negation or claims_command_claims or claims_group_title"` on `main` and post in one comment on #9535 that the run exits 0 with no failed test.
- Pending an agent: after the implementation pull request merges, close #9522, which the removal of the identifier rule replaces, with `devops gh issue close 9522 -r "not planned" -c "No code calls the identifier lookup after #9535 removed the identifier rule."`. Verification: `devops gh issue view 9522 --json state,stateReason --jq '.state + " " + .stateReason'` prints `CLOSED NOT_PLANNED`. The pull request body carries no closing keyword for #9522.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
