# Proposal: #8471

## Why

`openspec/changes/` on the default branch holds active change folders of issues that closed as not planned (#8471).
`openspec list` shows each folder as a change in progress, and an agent that reads the checkout can take it as a plan to work.
The refine section of #7058 cites `openspec/changes/3916-the-review-loop-reads-manuals-from/specs/review-manual-index/spec.md` and its `tasks.md` as sources, and #3916 closed as not planned.
No step reports or removes such a folder: #7354 deleted 7 of them by hand on 2026-11-27, and the issues of 15 more folders closed in the next 7 days.

## What Changes

- The active change folders of three issues go: `openspec/changes/3445-derive-stage-golden-set-case-counts`, `openspec/changes/3916-the-review-loop-reads-manuals-from` and `openspec/changes/4812-consolidate-shortlists-find-bot-families-by`.
  The folder of #4920 is gone from the default branch already, and the change touches no other folder under `openspec/changes/`.
- `devops roadmap inbox` gains the class `stale_change`: one line for each folder directly under `openspec/changes/` of the default branch whose name is `<issue>-<slug>` and whose issue is not an open item of the repository.
  The line names the folder and the issue, and it has no age.
- The line names both clearing steps and the read that chooses between them: `devops gh issue view` of the issue, `devops openspec archive` of the folder when the issue closed as completed, and the delete of the folder in a pull request for any other issue that is not open.
- The store gains one read, `repository_directories`, which lists the folders directly under a directory of the default branch from one contents request.
  The inbox sends at most one request for each repository for the new line, calls no model and writes nothing.
- The read holds no line for a repository without `openspec/changes/`, such as a repository that does not use OpenSpec.
- `docs/ROADMAP_WORKFLOW.md` states that an item that closes as not planned loses its active change folder, and `docs/roadmap/inbox.md` names the new class and its request.
- The class `stale_change` is not a counted kind: the gauge `devops_cli_roadmap_inbox_items` keeps its 8 kinds for each repository, and its panel does not change.

This change carries a spec delta because `devops roadmap inbox` gains a class and a request, which a consumer observes.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-inbox`: three requirements are added: the class `stale_change` and the folders it names, the two clearing steps of its line with the read of the issue, and its one request for each repository.

## Impact

- `src/devops_cli/roadmap/stores/store.py`: the protocol read `repository_directories`, beside `repository_files` at line 1694.
- `src/devops_cli/roadmap/stores/github_store.py`: the read after `repository_files` at line 1693-1699, which reuses `_contents` and `_DIRECTORY` and filters the entries of the type `dir` that `_FILE_ENTRY` at line 670 leaves out today.
- `src/devops_cli/roadmap/planned.py`: one public function `active_folders`, which reads the folder names with the one grammar `CONST_OPENSPEC_CHANGE_DIR_RE` and the one reader `folders_by_issue` at line 66.
- `src/devops_cli/roadmap/inbox_kind.py`: the member `STALE_CHANGE`, after `QUEUE` and before `DIGEST`. It is not added to `COUNTED_KINDS`.
- `src/devops_cli/roadmap/inbox.py`: one function `_stale_change_lines`, called from the list of `read_inbox` at line 576 after `_queue_lines`, and the docstring of the module and of `read_inbox`.
- `src/devops_cli/lang/en/messages.py`: the heading, the subject and the clear of the class in `inbox_headings`, `inbox_subjects` and `inbox_clears`, and the target `directories` in `plan_targets`.
- `src/devops_cli/roadmap/request_plan.py`: `StoreRequests.directories` and one read in `inbox_requests` at line 1346, so `--dry-run` lists the request and makes none.
- `tests/support/fakes/roadmap_store.py`: `repository_directories` for the in-memory store, which derives the folder names from the seeded paths as `repository_files` at line 949 derives the file names.
- `tests/roadmap/test_roadmap_inbox.py`, `tests/roadmap/test_roadmap_inbox_requests.py`, `tests/roadmap/stores/test_roadmap_github_store_files.py`: the failing tests first, and the plan test at line 80 whose list of reads gains one entry.
- `docs/roadmap/inbox.md`, `docs/ROADMAP_WORKFLOW.md`, and `docs/commands/roadmap.md` from `uv run devops docs generate`, because the class list of `--kind` changes.
- The row `metrics` of the Service calls `read_inbox` at `src/devops_cli/roadmap/run.py:1163` at each round, so each repository of `service.repos` gets one more request at each round of that row. At `roadmap.metrics.interval_minutes` 15 that is 96 requests a day for each repository.
- No setting, record key, manifest, dependency, model prompt or gauge series changes.

## Feasibility

- `git ls-tree origin/main openspec/changes/` at the plan run lists 10 change folders and `archive`. Three of the 10 belong to issues that the issue names: 3445, 3916 and 4812. The folder of 4920 is not there.
- The 11 stage folders of the issue's list of 15, and the folder of 4920, are gone from the default branch already, so this change deletes 3 folders and not 15.
  #8039, whose task 6.2 deleted the 11 stage folders, is closed as completed, so this change waits on nothing and no open pull request changes the same files.
- The read-only snapshot of the open items and open pull requests of 2026-12-06 holds 323 open items and 71 open pull requests.
  Of the 10 active change folders, 6 belong to an issue of that snapshot (2162, 4563, 7497, 7921, 8452 and 8472) and 4 do not: 3445, 3916, 4812 and 4687.
  This change deletes the first three, which the issue names, and it leaves 4687, which the issue does not name. The new line reports it after the merge.
- `npm exec --offline -- openspec validate --all --strict` with OpenSpec 2.3.0 at the plan run gives `Totals: 482 passed, 0 failed (482 items)`, which includes this change. The three folders that this change deletes validate today, and no living spec of `openspec/specs/` holds the delta of 3916 (`review-manual-index` is not there) or reads the delta of 4812 (`roadmap-consolidate-shortlist` stays as it is).
- `src/devops_cli/roadmap/inbox.py:561` reads `store.open_items()`, which `src/devops_cli/roadmap/stores/github_store.py:1184-1187` builds from `_read_issues("state=open")` through `select_items`.
  `src/devops_cli/roadmap/stores/store.py:1457-1460` keeps the issues that hold a Priority, so the read compares a folder with the open items and sends no second listing.
- `src/devops_cli/roadmap/stores/github_store.py:401-405` gives an entry of a contents answer the fields `path` and `type` only, and `repository_files` at line 1693-1699 keeps the type `file`.
  So one read of the directory `openspec/changes` gives the folder names and no issue state, and one request is enough for the read that this change adds.
- **The issue cannot be built as written in one point.** The acceptance criterion "The line says to archive the change for an issue that closed as completed, and to delete the folder for any other issue that is not open" needs the `state_reason` of each closed issue.
  The inbox reads no closed issue: `open_items` reads `state=open` and `select_items` keeps the open items (`src/devops_cli/roadmap/stores/github_store.py:1184-1187`, `src/devops_cli/roadmap/stores/store.py:1457-1460`), and a read of the `state_reason` of each closed folder takes at least a second request for each repository, which breaks the criterion "The read sends at most 1 GitHub request for each repository".
  The refine section of the issue of 2026-12-06 answers this: the line names both clearing steps and the read of the issue, and the agent that works the line picks the step. This change plans that answer and no compensating code.
- Not confirmed: the live state and close reason of #3445, #3916, #4812, #4687 and #4920, and the state of #4920's folder on a branch other than the default one. The snapshot holds the open items only, so a closed item is absent from it and its reason is not in it.

## Existing Tool Considered

The alternatives check in the body of the issue gives the verdict `in-use` for OpenSpec (https://github.com/Fission-AI/OpenSpec), MIT, with activity on 2026-12-05, and the check of 2026-12-06 keeps it.
`openspec --help` of version 2.3.0 lists `list`, `validate`, `archive` and `show`, and `openspec archive --help` holds `--skip-specs` and no command that drops a change that will not be built.
So OpenSpec covers the listing, the validation and the archive of a change folder, and no tool compares a folder with the state of its issue.
The change keeps OpenSpec for validation and archive and adds that comparison as one class of `devops roadmap inbox`.
The written cost of the own code is about 60 lines and 4 tests, about 40,000 tokens and about 2 hours to build, keep and fix until it matches the tool.
The change deletes no internal code: no command of this project lists the change folders of closed issues today, and `devops roadmap plan-recheck`, which reported one as `cleanup`, went with #8364.
