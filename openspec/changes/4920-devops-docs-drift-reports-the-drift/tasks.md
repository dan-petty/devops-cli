# Tasks

## 1. Add the drift finding model and engine

Kind: behavior. Reads: `src/devops_cli/docs/path_collector.py`, `src/devops_cli/docs/stale_issue.py`, `src/devops_cli/docs/inventory.py`, `tests/docs/test_docs.py`, `tests/infra/test_drift.py`. Changes: `src/devops_cli/docs/drift.py` (new), `tests/docs/test_docs_drift.py` (new).
Adds: `DriftFinding`, `DriftRule`, `run_drift`, `render_findings_json`

- [ ] 1.1 In `tests/docs/test_docs_drift.py`, write failing tests: the JSON of a finding has the eight keys file, line, token, rule, class, area, evidence and proposed_fix; `run_drift` with a rule filter runs only the named rule; `--offline` skips the rules that need a network and the result names each skipped rule; a dry run calls no network rule; the wrapped docs check rule `docs-check` reports a missing path of `src/devops_cli/docs/path_collector.py`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift.py` fails on the base
- [ ] 1.2 Create `src/devops_cli/docs/drift.py`. Define the `DriftFinding` model with the eight keys, a `DriftRule` record (name, needs_network, function), the registry of rule names, `run_drift(root, rules, only, offline, dry_run)` that returns the findings and the skipped rule names, and `render_findings_json`. Wrap the four public checks of `src/devops_cli/docs/path_collector.py` (`check_documented_paths`, `check_documented_env_vars`, `check_documented_settings` and `check_documented_flags`) as the rule `docs-check`. Later groups register their rules in this registry
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift.py` passes

## 2. Add the identifier, bare file name and copied constant rules

Kind: behavior. Reads: `src/devops_cli/docs/drift.py`, `src/devops_cli/docs/path_collector.py`, `src/devops_cli/docs/inventory.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/drift_text_rules.py` (new), `tests/docs/test_docs_drift_text_rules.py` (new).
Adds: `build_code_index`, `identifier_findings`, `bare_file_findings`, `copied_constant_findings`

- [ ] 2.1 In `tests/docs/test_docs_drift_text_rules.py`, write failing tests with fixture documents from the census: the code span `FakeValkeyClient` that the fixture index lacks gives a finding with rule `identifier`; `valkey.md` with no repository path gives rule `bare-file-name`; `DEFAULT_SAMPLE_TIMEOUT_SECONDS = 3600.0` against `1200.0` gives rule `copied-constant`; `60` against `60.0` seconds gives no finding; the `docs/KNOWN_ISSUES.md` copied constant case gives a finding
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_text_rules.py` fails on the base
- [ ] 2.2 Create `src/devops_cli/docs/drift_text_rules.py`. `build_code_index` walks `src/` and `tests/` with `ast` and collects class, function and constant names and import names. `identifier_findings` checks the code spans. `bare_file_findings` reports a file name with an extension and no path. `copied_constant_findings` finds `CONST_` and `DEFAULT_` assignments in documents, reads the code value with `ast`, converts units, and compares. Register the three rules in the registry of `src/devops_cli/docs/drift.py`. Change no document for a finding: the command reports it
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_text_rules.py` passes

## 3. Add the setting docs.kb_review_max_age_days

Kind: behavior. Reads: `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/docs/generator.py`, `tests/config/test_settings.py`. Changes: `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `docs/CONFIGURATION.md`, `tests/config/test_docs_settings.py` (new).
Adds: `DEFAULT_DOCS_KB_REVIEW_MAX_AGE_DAYS`, `DocsConfig`

- [ ] 3.1 In `tests/config/test_docs_settings.py`, write a failing test: `setting_default("docs.kb_review_max_age_days")` returns 180, and `Settings(docs={"kb_review_max_age_days": 30})` keeps 30
  - Verification: `$ uv run devops ci test tests/config/test_docs_settings.py` fails on the base
- [ ] 3.2 Add the constant `DEFAULT_DOCS_KB_REVIEW_MAX_AGE_DAYS` (180) to `src/devops_cli/config/defaults.py`. Add the nested config class `DocsConfig` with the field `kb_review_max_age_days` and add `docs: DocsConfig = DocsConfig()` to `Settings` in `src/devops_cli/config/settings.py`, as the other areas do. Search `src/devops_cli/config/settings.py` for the symbols first and read only the ranges that you change. Then run `uv run devops docs generate` to regenerate `docs/CONFIGURATION.md`: the generator writes it from `src/devops_cli/config/settings.py`, so never edit it by hand
  - Verification: `$ uv run devops ci test tests/config/test_docs_settings.py` passes
- [ ] 3.3 Regenerate `docs/CONFIGURATION.md` with `uv run devops docs generate` so that it lists the key `docs.kb_review_max_age_days` and its default 180
  - Verification: `$ uv run devops ci docs` passes

## 4. Add the ADR stale reference and knowledge base review age rules

Kind: behavior. Reads: `src/devops_cli/docs/drift.py`, `src/devops_cli/docs/stale_issue.py`, `src/devops_cli/ai/kb.py`, `src/devops_cli/docs/path_collector.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/drift_adr_rules.py` (new), `tests/docs/test_docs_drift_adr_rules.py` (new).
Adds: `adr_stale_reference_findings`, `kb_review_age_findings`

- [ ] 4.1 In `tests/docs/test_docs_drift_adr_rules.py`, write failing tests: a fixture ADR with status accepted that names a removed command gives rule `adr-stale-reference` and a fix that names a superseding ADR or a status change; the same text in an ADR with status superseded gives one count and no finding; a fixture knowledge base document reviewed 200 days ago gives rule `kb-review-age` with the age in days, and the age limit comes from `docs.kb_review_max_age_days`; a document that the DriftManual list names carries its reason as evidence
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_adr_rules.py` fails on the base
- [ ] 4.2 Create `src/devops_cli/docs/drift_adr_rules.py`. `adr_stale_reference_findings` reuses the ADR status read of `_adr_paths_in_force` in `src/devops_cli/docs/stale_issue.py`, finds spans that name a path absent from `git ls-files` or a devops command absent from the command index, and counts a superseded ADR. `kb_review_age_findings` reads the reviewed date with `parse_manual_front_matter` in `src/devops_cli/ai/kb.py`, takes the limit from the setting, and takes the list of `DriftManual` values as an argument. Register both rules. Change no ADR for a finding: the command reports it with its proposed fix
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_adr_rules.py` passes

## 5. Add the closed item rule and the lychee JSON reader

Kind: behavior. Reads: `src/devops_cli/docs/drift.py`, `src/devops_cli/roadmap/stores/listing_snapshot.py`, `src/devops_cli/roadmap/steps/pages_health.py`, `src/devops_cli/roadmap/stores/github_store.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/drift_remote_rules.py` (new), `tests/docs/test_docs_drift_remote_rules.py` (new).
Adds: `ItemStateReader`, `closed_item_findings`, `lychee_findings`

- [ ] 5.1 In `tests/docs/test_docs_drift_remote_rules.py`, write failing tests: a fixture document that names issue 550 as open and a snapshot that marks it closed gives rule `closed-item-open` with 0 REST requests; with no snapshot, a stub `ItemStateReader` that marks 550 closed gives the finding and records one paced request; with `offline` set and no snapshot, the stub records 0 requests; lychee JSON with one error for `https://example.invalid/dead` gives one finding with rule `external-url`; non-JSON lychee text gives no finding
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_remote_rules.py` fails on the base
- [ ] 5.2 Create `src/devops_cli/docs/drift_remote_rules.py`. Define the protocol `ItemStateReader`. `closed_item_findings` reads each `#N` or issue number that a living document names near an open cue (reuse the cues of `src/devops_cli/docs/stale_issue.py` where they fit), takes the state from the snapshot first, then from the reader when it is allowed. `lychee_findings` parses `fail_map` and `error_map` as `_extract_lychee_404_urls` does and returns a finding for each dead URL. The real reader of paced REST wraps the call of `GitHubRoadmapStore` that the implementer finds. Register both rules; mark the REST fallback as a network use
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_remote_rules.py` passes

## 6. Add the duplicated rule check over Qdrant vectors

Kind: behavior. Reads: `src/devops_cli/docs/drift.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `tests/docs/test_docs.py`. Changes: `src/devops_cli/docs/drift_duplicates.py` (new), `tests/docs/test_docs_drift_duplicates.py` (new).
Adds: `duplicated_rule_findings`, `DUPLICATE_SIMILARITY_THRESHOLD`

- [ ] 6.1 In `tests/docs/test_docs_drift_duplicates.py`, write failing tests with a Qdrant stub that returns two chunks of `CONTRIBUTING.md` and `docs/TESTING.md` with near equal vectors: the rule gives a finding with rule `duplicated-rule`, both files in the evidence and no model call; two chunks of the same file give no finding; unrelated vectors give no finding; with `offline` set the stub gets 0 requests
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_duplicates.py` fails on the base
- [ ] 6.2 Create `src/devops_cli/docs/drift_duplicates.py`. `duplicated_rule_findings` takes a Qdrant client and the docs collection name from `rag_collection_names`, scrolls the chunks of the standards documents with `scroll_points` and `with_vectors=True`, computes cosine similarity in Python, and reports each cross-document pair above a threshold constant. Read `_build_chunk_point` in `src/devops_cli/ai/rag/indexer.py` first to find the payload key of the source file. Register the rule as a network rule so `--offline` skips it
  - Verification: `$ uv run devops ci test tests/docs/test_docs_drift_duplicates.py` passes

## 7. Add the drift command to the docs group

Kind: behavior. Reads: `src/devops_cli/commands/docs.py`, `src/devops_cli/docs/drift.py`, `src/devops_cli/dry_run/requests.py`, `docs/commands/docs.md`, `tests/commands/test_config_workspace_docs_dry_run.py`, `tests/docs/test_docs.py`, `tests/invariants/test_architectural_invariants.py`, `tests/commands/test_gh_cmd.py`, `tests/docs/test_docs_knowledge_base_argv.py`, `tests/docs/test_docs_source_argv_collector.py`, `tests/lang/test_language_catalogs.py`, `tests/roadmap/implement/test_roadmap_implement_amend.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`, `tests/roadmap/stage/test_roadmap_stage_module_test_order.py`, `tests/roadmap/stage/test_roadmap_stage_paths.py`, `tests/roadmap/stage/test_roadmap_stage_trace_subject.py`. Changes: `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_docs_drift_command.py` (new), `docs/commands/docs.md`.
Adds: `drift`, `DriftFormat`

- [ ] 7.1 In `tests/commands/test_docs_drift_command.py`, write failing tests with a fixture repository from the census, one planted defect for each of the 8 rules: the drift command reports a finding for each; `--rule bare-file-name` reports only that rule; `--format json` gives the eight keys; `--offline` prints the skipped rule `duplicated-rule` and a Qdrant stub gets 0 requests; `--dry-run` leaves a request counter on the REST and Qdrant clients at 0 and prints the planned requests of both; `--lychee-json` reads a report file
  - Verification: `$ uv run devops ci test tests/commands/test_docs_drift_command.py` fails on the base
- [ ] 7.2 In `src/devops_cli/commands/docs.py`, add `@app.command(name="drift")` with the decorator `@dry_run_class("request-plan")`, because the command reads GitHub and Qdrant, and the options `--rule`, `--offline`, `--format` (text or json), `--dry-run` and `--lychee-json`. The decorator sets only the class, so declare the option `--dry-run` in the command. In a dry run, send no request and print the requests that a real run would send with `render_request_plan` of `src/devops_cli/dry_run/requests.py`; with `--offline` the plan holds no request. Build the rule list, call `run_drift`, print each finding with `write_stdout`, print a warning that names each skipped rule, and exit 1 when a finding exists. Add the help texts to `DocsCommandHelp` in `src/devops_cli/lang/en/help.py` and the messages to `src/devops_cli/lang/en/messages.py`. Regenerate `docs/commands/docs.md` with `uv run devops docs generate`
  - Verification: `$ uv run devops ci test tests/commands/test_docs_drift_command.py` passes
- [ ] 7.3 Regenerate `docs/commands/docs.md` with `uv run devops docs generate` so that it lists the drift command, and run `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs` passes

## 8. Add the content census routine

Kind: other. Reads: `docs/ROUTINE_TASKS.md`. Changes: `docs/ROUTINE_TASKS.md`.

- [ ] 8.1 Add a section Content census to `docs/ROUTINE_TASKS.md`. It tells agents to run the drift command of the docs group with the options --offline and --format json, to add --lychee-json with a report of lychee JSON output when lychee is installed, and to run the command without --offline on a workstation with the Qdrant service. It lists each rule, the class of each finding and the action: fix the document, or ask for a superseding ADR for an ADR in force. Add a row for the routine in the master matrix of the document, and run this check by hand: Search `docs/ROUTINE_TASKS.md` for the heading Content census and confirm that the section names the drift command of the docs group and that the master matrix holds its row.
- [ ] 8.2 Edit `docs/ROUTINE_TASKS.md` to add the content census routine
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 7: Tests use the census findings as fixtures, and each of the 8 rules finds its planted defect.
- Group 7: `--dry-run` sends 0 requests (a test).
- Pending person: On `main`, `--offline` finishes in under 60 s on the devcontainer., A person times the command on the devcontainer after the merge, because a runner Job is no devcontainer and `main` has no such command before the merge.
- Group 6: The duplicated-rule rule finds the coverage-rule pair of `CONTRIBUTING.md` and `docs/TESTING.md` in a fixture.
- Group 8: `docs/ROUTINE_TASKS.md` has the routine.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
