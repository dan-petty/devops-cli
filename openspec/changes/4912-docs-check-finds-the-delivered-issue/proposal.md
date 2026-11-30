# Proposal

## Why

A living document or an ADR in force can still name a delivered issue as open after the pull request of that issue merges, and no check stops that. This breaks AGENTS.md rule 8, which says that a pull request repairs a document that its change makes wrong. #4912 adds the rule that fails the docs row on such a line.

## What Changes

- Rename `_folders` to `folders_by_issue` in `src/devops_cli/roadmap/planned.py`, so one public function reads the issue number of a change folder.
- Add `src/devops_cli/docs/stale_issue.py` with `STALE_ISSUE_PENDING_CUES`, `added_change_folder_paths` and `check_stale_issue_cues`.
- Read the delivered issue numbers from one local `git diff --name-only --diff-filter=AR` of the branch against `origin/main`, limited to the change folders, so the rule sends no request to GitHub.
- Read each added path with `CONST_OPENSPEC_CHANGE_FOLDER_RE` and `CONST_OPENSPEC_ARCHIVED_FOLDER_RE`, so the year of an archive date is never read as the issue.
- Scan the hand-written and generated documents of the documentation inventory and the ADRs in force, and skip the records, the prompts and the tool-generated documents.
- Report `path:line` for a line that names a delivered issue next to a pending cue, and raise the error of `src/devops_cli/exceptions/git.py:22:class GitOperationError(DevOpsCLIError, ValueError):` with the reason of git when the diff fails, with no fetch.
- Call the rule from the `check_docs` method of `src/devops_cli/docs/generator.py` inside the `should_check_paths` branch, so the docs row of `devops ci` runs it.
- Pass `check_paths=False` in the three `check_docs` tests that turn the path checks on but check only argv or introspection, because the rule now runs a git diff there.
- Add `tests/docs/test_docs_stale_issue.py` with one case for each scenario of the spec delta, one case that proves the cue list on the census cue lines and on ordinary prose, and one case that the docs row runs the check; each canned added path is a file of the staged commit.
- State the rule in the pull request life cycle list of `CONTRIBUTING.md` and in the row sentence of `docs/TESTING.md`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-reference-checks`: Delivered issue named as open, An archived change folder counts, No added change folder reports nothing, One local git diff and no GitHub request, Scans living documents and the ADRs in force, The docs row runs the check

## Impact

- Code: `src/devops_cli/roadmap/planned.py`, `src/devops_cli/docs/stale_issue.py`, `src/devops_cli/docs/generator.py`
- Documents: `CONTRIBUTING.md`, `docs/TESTING.md`
- Tests: `tests/docs/test_docs_stale_issue.py`, `tests/docs/test_docs.py`, `tests/docs/test_docs_knowledge_base_argv.py`, `tests/docs/test_docs_source_argv_collector.py`

## Feasibility

- Probe: "The path `docs/TESTING.md` is a file of the staging commit." and "The path `CONTRIBUTING.md` is a file of the staging commit." confirm the two documents that group 4 edits.
- Probe: "The path `docs/adr/0002-roadmap-jobs-act-as-a-machine-account.md` is a file of the staging commit." confirms the superseded ADR that the skip case of group 1 gives the rule.
- `list_files` of `openspec/changes/archive/2026-10-23-1847-openspec-change-folders` lists `proposal.md`, `design.md`, `tasks.md` and `.openspec.yaml`, so group 1 gives its skip case the record `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/tasks.md`, a file of the staged commit, and its archived case the path `openspec/changes/archive/2026-10-23-1847-openspec-change-folders/proposal.md` for issue 1847.
- `list_files` of `openspec/changes` lists 23 change folders at the staged commit, so group 1 has a canned added path of a real change folder and creates no folder of its own.
- The error class exists at the staged commit and the plan uses it without a change: `src/devops_cli/exceptions/git.py:22:class GitOperationError(DevOpsCLIError, ValueError):`. A read of that module shows the class at line 22, and a search of the class name under `src/devops_cli/docs` returns no match, so no group edits that file.
- A real defect: `src/devops_cli/docs/generator.py:1748:should_check_paths = (docs is None) if check_paths is None else check_paths` turns the path checks on for a call with no `docs`, and three tests then assert the exact error list: `tests/docs/test_docs_knowledge_base_argv.py:95:ok, errors = DocGenerator().check_docs(tmp_path)`, `tests/docs/test_docs_source_argv_collector.py:291:ok, errors = DocGenerator().check_docs(tmp_path)` and `tests/docs/test_docs.py:373:generator.check_docs(tmp_path, check_argv=False)`. Group 3 passes `check_paths=False` in each of them.
- The path-check test keeps its checks: `tests/docs/test_docs_path_collector.py:174:tmp_path, docs={}, check_argv=False, check_paths=True`, and its process fake answers the new diff with the default answer, `tests/support/fakes/process.py:264:return ProcessAnswer()`, which holds returncode 0 and empty stdout, so the rule reads no added path and the finding list stays at one.
- A real defect: on the main branch the diff adds no change folder, so a scan of the tree proves nothing about the cue list. Group 2 gives the cue list the census cue lines of ADRs in force, `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md:199:once #1562 is reverted` and `docs/adr/0011-releases-come-from-trunk-towncrier-uv-and-semver-tags-instead-of-a-bespoke-cut.md:25:until #1721 and #1723 scoped them`, with prose lines that hold `open`, `until` or `Not yet` and no delivered number, and asserts the exact finding list.
- The census lines of the issue moved at the staged commit: a search for `#2174` returns only records, such as `src/devops_cli/roadmap/intake_duplicate_cases.json:154:"source": "intake judged #2178 a duplicate of #2174`, so the plan does not scan the tree for the census numbers, and group 2 copies the cue text as literals.
- The constants hold these staged values: `src/devops_cli/config/constants.py:6144:CONST_OPENSPEC_CHANGES_DIR: Final[str] = "openspec/changes"`, `src/devops_cli/config/constants.py:6156:CONST_OPENSPEC_CHANGE_FOLDER_RE: Final[str] = rf"{CONST_OPENSPEC_CHANGE_DIR_RE}/.+"`, `src/devops_cli/config/constants.py:6164:CONST_OPENSPEC_ARCHIVED_FOLDER_RE: Final[str] = rf"{CONST_OPENSPEC_ARCHIVED_DIR_RE}/.+"`, `src/devops_cli/config/constants.py:1570:CONST_GIT_MAIN_BRANCH = "main"` and `src/devops_cli/config/constants.py:3992:CONST_ROADMAP_ADR_DIRECTORY: Final[str] = "docs/adr"`.
- The two folder patterns fullmatch a file path, so they read the issue of a diff path: `src/devops_cli/roadmap/planned.py:71:match = pattern.fullmatch(path)` and `src/devops_cli/roadmap/planned.py:73:found.setdefault(int(match["issue"]), path.rpartition("/")[2])`.
- The archive needs its own grammar, as the staged tree records: `src/devops_cli/config/constants.py:6159:# own, because the active grammar would read the year of the date as the issue.`
- The promoted function reads the issue of each path: `src/devops_cli/roadmap/planned.py:66:def _folders(listing: str, pattern: re.Pattern[str]) -> dict[int, str]:`, and `file_symbols` of that module shows its two uses on one line, `src/devops_cli/roadmap/planned.py:90:return PlannedChanges(default, _folders(listing, _ACTIVE), _folders(listing, _ARCHIVED))`, so the rename stays in that module.
- The scan uses `src/devops_cli/docs/inventory.py:62:def hand_written_documents(root: Path) -> list[Path]:`, `src/devops_cli/docs/inventory.py:53:def documents_of_class(root: Path, name: str) -> list[Path]:`, `src/devops_cli/config/constants.py:497:CONST_DOCS_CLASS_GENERATED: Final[str] = "generated"`, `src/devops_cli/docs/adr_records.py:50:def read_record_texts(directory: Path) -> dict[str, str]:`, `src/devops_cli/roadmap/adr.py:212:def adr_of(path: str, text: str) -> Adr | None:` and `src/devops_cli/roadmap/adr.py:139:def in_force(self) -> bool:`.
- The docs row runs the command: `src/devops_cli/commands/ci.py:977:cmd=["uv", "run", "devops", "docs", "check"],`, and `src/devops_cli/docs/generator.py:1754:if should_check_paths:` is the branch that group 3 extends.
- The Static Analysis job holds the full history: `.github/workflows/ci.yml:65:fetch-depth: 0`, so `origin/main` is present for the one diff.
- The existing git seam is `src/devops_cli/docs/path_collector.py:91:[CONST_GIT_CLI, "-C", str(root), "ls-files", "-z"],`, which group 1 copies for the diff, and the process runner takes the local-read flag: `src/devops_cli/core/process.py:1106:local_read: bool = False,`.
- Precondition of `added_change_folder_paths`: a checkout of the repository with the ref `origin/main`, because it runs one git diff in the repository root and reaches no client and no network.
- Precondition of `run_subprocess`: a checkout of the repository, because git reads the objects of the root and the call reaches no client and no network.
- Precondition of `check_stale_issue_cues`, `hand_written_documents`, `documents_of_class` and `read_record_texts`: a checkout of the repository, because each reads the tracked files of the root.
- Precondition of `folders_by_issue`, `adr_of` and `in_force`: no checkout, no client and no network, because each reads text that the caller gives it.
- Precondition of the `check_docs` method of `src/devops_cli/docs/generator.py:class DocGenerator`: a checkout of the repository with the ref `origin/main`, because it calls the rule and the path checks on the root. The command `devops docs check` calls it with no `docs` and no `check_paths` at `src/devops_cli/commands/docs.py:124` and `:163`, so every such run needs the ref. The static job of `.github/workflows/ci.yml:65` runs `devops ci --check` with `fetch-depth: 0`, so CI has the ref.
- The plan introduces no new program: each verify starts `uv run devops ci`, which needs `uv`, `python`, `git`, `pytest` and `rumdl` of the runner image, and no program of the `NOT_IN_RUNNER` list.
- The failure class of a failed group test and of a failed docs row is `test`. The check writes no file, so `readOnlyRootFilesystem: true` and `runAsNonRoot: true` stay valid.
- The cue list holds 7 patterns, one for each cue that the issue names, and group 1 asserts that length, so a list that differs fails the step.
- The scanned set is the inventory's computed set of documents, so the plan states no fixed count of documents; group 1's small tree gives it one hand-written document, one generated document and one ADR.
- First checks against the real system: `git rev-parse --verify origin/main` in the checkout, then `git diff --name-only --diff-filter=AR origin/main...HEAD -- openspec/changes`, then `uv run devops ci --check --only docs` on a branch that adds a change folder and a cue line.
- Group 1 creates 100 lines in `src/devops_cli/docs/stale_issue.py` and 150 in `tests/docs/test_docs_stale_issue.py`, which is 8,000 tokens of the 64,000 of its step.

## Existing Tool Considered

The open tool `presmihaylov/todocheck` (MIT, last activity 2026-11-04) fails with file:line when an annotated TODO comment names a closed issue, but it reads source comments, asks the tracker over the network and has no pending-cue list. The project builds the rule in the docs row for about 80k tokens and 2 hours.

## Dependencies

None.
