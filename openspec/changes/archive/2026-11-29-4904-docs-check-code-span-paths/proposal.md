# Proposal: #4904

## Why

The content census found broken and stale file paths across hand-written documentation, skills, and the bundled AI knowledge base, while `test_the_test_rules_name_only_test_files_that_exist` checked only backticked `tests/` paths in `docs/TESTING.md`. `devops docs check` needs a repository-wide code-span path rule so moved or removed paths fail before merge with exact `file:line` locations and probable replacement paths.

## What Changes

- Classify `docs/HOMELAB_REPO_SWITCH.md` under `CONST_DOCS_CLASS_RECORD` in `src/devops_cli/config/constants.py`.
- Add `src/devops_cli/docs/path_collector.py` with `check_documented_paths` to scan inline code spans (outside fenced blocks) across `CONST_DOCS_CLASS_HAND_WRITTEN` documents using one `git ls-files -z` call per run.
- Wire `check_documented_paths` into `DocGenerator.check_docs` (`src/devops_cli/docs/generator.py`) so `devops docs check` and the `docs` gate row enforce it.
- Fix existing stale or external code-span paths across hand-written documents and the bundled knowledge base so the tree produces 0 findings without an allow list.
- Remove the superseded `docs/TESTING.md`-only path check (`test_the_test_rules_name_only_test_files_that_exist`) from `tests/invariants/test_agents_md.py`.
- Update `CONTRIBUTING.md` and `docs/ROUTINE_TASKS.md` to document the code-span path rule.

## Capabilities

### New Capabilities

- `docs-code-span-paths`: Validate inline code-span file and directory paths in hand-written documents against `git ls-files -z`.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/docs/path_collector.py`
- `src/devops_cli/docs/generator.py`
- `tests/invariants/test_agents_md.py`
- Hand-written docs and bundled AI knowledge base pages with stale or external paths
- `CONTRIBUTING.md`, `docs/ROUTINE_TASKS.md`

## Feasibility

Verified directly on `origin/main`: `hand_written_documents(REPO_ROOT)` yields 137 Markdown documents including `CONTRIBUTING.md`, `k8s/`, skills, and `src/devops_cli/ai/knowledge_base/`, `DocGenerator.check_docs()` backs both `devops docs check` and the `docs` gate row, and a prototype scan over `origin/main` isolates ~13 stale/external path spans cleanly once `docs/HOMELAB_REPO_SWITCH.md` moves to `record`.

## Existing Tool Considered

The alternatives check for #4904 evaluated `lycheeverse/lychee` (`partly`): `lychee` checks Markdown link targets offline against the working tree, but ignores inline code spans, does not resolve globs against `git ls-files`, does not support `(target)` planned-path marks, and does not suggest probable tracked replacement paths. Building `path_collector.py` over `git ls-files -z` reuses `run_subprocess` and `hand_written_documents` (~150 lines plus tests; ~100k tokens and ~2.5 hours).
