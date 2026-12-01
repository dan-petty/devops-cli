# Proposal

## Why

Some documentation drift has no pull request cause, so no check finds it today: closed items named as open, unknown identifiers, bare file names, stale copied constants, stale ADR references, old knowledge base reviews, dead URLs and duplicated rules (#4920). The census script is not in the repository. A command that runs these rules lets agents and maintainers find the drift on a schedule.

## What Changes

- Add `src/devops_cli/docs/drift.py` with the finding model, the rule registry, the rule filter and the JSON writer.
- Add `src/devops_cli/docs/drift_text_rules.py` with the identifier, bare file name and copied constant rules.
- Add the setting `docs.kb_review_max_age_days` (default 180) to the settings model and the defaults, and regenerate the generated `docs/CONFIGURATION.md` with `uv run devops docs generate`.
- Add `src/devops_cli/docs/drift_adr_rules.py` with the ADR stale reference rule and the knowledge base review age rule.
- Add `src/devops_cli/docs/drift_remote_rules.py` with the closed item rule (listing snapshot first, paced REST second) and the reader of lychee JSON.
- Add `src/devops_cli/docs/drift_duplicates.py` with the duplicated rule check over Qdrant vectors, with 0 model calls.
- Add the drift command to the docs group, with the options --rule, --offline, --format and --dry-run, and the option --lychee-json. It has the dry-run class `request-plan`.
- Add a content census routine to `docs/ROUTINE_TASKS.md`.
- The change adds a command and a setting, so it carries a spec delta for the new capability `docs-drift`.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `docs-drift`: Drift command runs the rule set, Closed item named as open, Identifier checked against code index, Bare file name, Copied constant compared after unit conversion, ADR in force names a removed reference, Knowledge base review age, Lychee JSON reader, Duplicated rules, Offline mode sends no network request, Dry run sends no request, JSON finding schema, Rule filter, Content census routine, Offline run time

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/docs/drift.py`, `src/devops_cli/docs/drift_text_rules.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/docs/drift_adr_rules.py`, `src/devops_cli/docs/drift_remote_rules.py`, `src/devops_cli/docs/drift_duplicates.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`
- Documents: `docs/CONFIGURATION.md`, `docs/commands/docs.md`, `docs/ROUTINE_TASKS.md`
- Tests: `tests/docs/test_docs_drift.py`, `tests/docs/test_docs_drift_text_rules.py`, `tests/config/test_docs_settings.py`, `tests/docs/test_docs_drift_adr_rules.py`, `tests/docs/test_docs_drift_remote_rules.py`, `tests/docs/test_docs_drift_duplicates.py`, `tests/commands/test_docs_drift_command.py`

## Feasibility

- Premise confirmed with the tools of this run. `src/devops_cli/commands/docs.py:67:`@app.command(name="generate")`` and `src/devops_cli/commands/docs.py:def check` exist (file_symbols of `src/devops_cli/commands/docs.py` lists `generate`, `check` and `site_build`, and no `drift`). The new command does not exist at the staged commit: the issue asks to create it, so this is no false premise. It joins the same Typer app.
- Probe lines quoted word for word: `The path `docs/KNOWN_ISSUES.md` is a file of the staging commit.` and `The path `k8s/README.md` is a file of the staging commit.` and `The path `docs/TESTING.md` is a file of the staging commit.` These documents exist, so they can be fixture sources.
- Probe line: `The path `valkey.md` is no file at the root of the staging commit. These files of the commit are candidates: `docs/commands/valkey.md`, `src/devops_cli/ai/knowledge_base/it_domains/tools/valkey.md`. No commit in the history deleted or renamed it.` This confirms the bare file name drift: the name has no repository path.
- Probe line: `The path `docs.kb_review_max_age_days` is no file of the staging commit. No commit in the history deleted or renamed it.` The setting does not exist yet, and the issue asks to create it. The group that adds it follows `src/devops_cli/config/settings.py:class Settings`, which holds one nested config for each area.
- search_code of `CONFIGURATION.md` in `src/devops_cli/docs` showed `src/devops_cli/docs/generator.py:67:`"CONFIGURATION.md": "src/devops_cli/config/settings.py",``. So `docs/CONFIGURATION.md` is a generated document, and the group of the setting regenerates it with `uv run devops docs generate` and never edits it by hand. This answers the review finding.
- The listing snapshot of #4552 exists: `src/devops_cli/roadmap/stores/listing_snapshot.py:class SnapshotStore`, `src/devops_cli/roadmap/stores/listing_snapshot.py:class FileSnapshotStore` and `src/devops_cli/roadmap/stores/listing_snapshot.py:def snapshot_root`. The snapshot holds `src/devops_cli/roadmap/stores/store.py:class IssueRecord` with `state` and `number`. Precondition: a state directory of the roadmap on disk. The closed-item rule reads the snapshot only when it is present.
- The paced REST fallback needs a client of a service (GitHub) and a network. The implementation reads `src/devops_cli/roadmap/stores/github_store.py:class GitHubRoadmapStore` to pick the paced request call. Which call the adapter uses is not checked. The command reaches it only through a protocol `ItemStateReader`, so tests use a stub and send no request.
- Qdrant: `src/devops_cli/ai/rag/qdrant.py:class QdrantProtocol` has `scroll_points` with `with_vectors`, and `src/devops_cli/ai/rag/indexer.py:def rag_collection_names` gives the docs collection name. The rule scrolls stored vectors and compares them with cosine similarity in Python, so it makes 0 model calls. Precondition: a client of a service (Qdrant) and a network. The payload key that names the source file of a chunk is not checked. The implementation reads `_build_chunk_point` in `src/devops_cli/ai/rag/indexer.py` first.
- ADR status: `src/devops_cli/docs/stale_issue.py:def _adr_paths_in_force` uses the ADR reader `src/devops_cli/roadmap/adr.py:212:`def adr_of(path: str, text: str) -> Adr | None:`` and its property `src/devops_cli/roadmap/adr.py:def in_force`. The ADR rule reuses that status read and adds the superseded count. Precondition: a checkout of the repository.
- Knowledge base: `src/devops_cli/ai/kb.py:class DriftManual` holds `path` and `reason`, and `src/devops_cli/ai/kb.py:def parse_manual_front_matter` reads the reviewed date. Where the command gets the list of DriftManual values at run time is not checked. The rule takes the list as an argument.
- lychee: `src/devops_cli/roadmap/steps/pages_health.py:def _extract_lychee_404_urls` already reads `fail_map` and `error_map` of lychee JSON. The new reader uses the same shape. The program `lychee` is NOT_IN_RUNNER (the runner tool list does not name it), so the command never starts lychee. It reads a JSON file that the option `--lychee-json` names. The pod setting `readOnlyRootFilesystem: true` does not matter, because the command writes no file.
- The docs check rules of #4904 and #4910 are in `src/devops_cli/docs/path_collector.py:249:`def check_documented_paths(root_dir: Path | None = None) -> list[str]:``, with `src/devops_cli/docs/path_collector.py:def check_documented_env_vars`, `src/devops_cli/docs/path_collector.py:def check_documented_settings` and `src/devops_cli/docs/path_collector.py:def check_documented_flags`. The first group wraps these public checks as the rule `docs-check`. The issue states that both issues are dependencies; their state on GitHub is not checked in this run.
- Counts: the census numbers of the issue (11 bare file names, 48 ADR findings) are those of the study of 2026-11-11. The repository holds no list of their members, and #4894 (closed) fixed the stale statements of that census. So no task fixes a census member or compares a count. The tests build their fixtures from the examples that the issue names, and the command reports the findings of the live documents.
- First checks that the implementation runs against the real system: `uv run devops ci test tests/docs/test_docs_drift.py` and `uv run devops ci docs`. The new command does not exist at the staged commit, so no check of it runs before group 7.
- Failure classes and runner capability: the new tests need no program outside the image. `uv`, `python` and `git` are in the runner tool list. `lychee` is NOT_IN_RUNNER and no test starts it. Tests double Qdrant, REST and the snapshot at their seams.

## Existing Tool Considered

lycheeverse/lychee (Apache-2.0, maintained) covers the dead external URL rule only. The command reads its JSON output and never starts it. The other seven rules are project-specific, so the change builds them with `ast`, git, the listing snapshot and Qdrant. The cost of the own code is about 300 lines plus tests, about 250k tokens and 5 hours. No internal code is deleted.

## Dependencies

- #4904: the rule module of the docs check comes first; `src/devops_cli/docs/path_collector.py` holds its rules.
- #4910: the settings, variable and flag rules of the docs check come first.
- #7979: the open pull request changes `k8s/README.md`, which the issue cites for the closed item #550. This plan does not change that file. Fixtures hold their own copy of the text.
