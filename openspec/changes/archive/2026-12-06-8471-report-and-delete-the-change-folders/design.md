# Design

## Context

See `proposal.md` — Why. The inbox reads GitHub only, and it has no checkout:

- `src/devops_cli/roadmap/inbox.py:544-583` `read_inbox` reads `store.open_items()`, `store.open_pulls()`, the labels of the repository, `.github/labels.yml` and, only when the labels differ, the newest commit of that file. It builds one list of `InboxLine` and sorts it by the order of `InboxKind` (`src/devops_cli/roadmap/inbox.py:538-541` and `579`).
- `src/devops_cli/roadmap/stores/store.py:1457-1460` `select_items` keeps the open issues that hold a Priority, so `open_items()` gives the open items and no Candidate.
- `src/devops_cli/roadmap/stores/github_store.py:1686-1699` `repository_file` and `repository_files` read one directory through the contents API. `_DirectoryEntryPayload` at line 401-405 holds `path` and `type` only, and `_FILE_ENTRY` at line 670 keeps the type `file`, so a folder of a directory is dropped today.
- `src/devops_cli/roadmap/planned.py:36-37` and `66-74` hold the one grammar of a change folder (`CONST_OPENSPEC_CHANGE_DIR_RE`, `CONST_OPENSPEC_ARCHIVED_DIR_RE`) and the one reader `folders_by_issue`, which maps the folder of each issue number from a listing of paths.
- `src/devops_cli/roadmap/request_plan.py:1346-1363` `inbox_requests` lists the reads of `devops roadmap inbox` for `--dry-run`, and `StoreRequests` at line 124 gives the request of each store read.
- `src/devops_cli/roadmap/steps/cleanup.py:274-275` reads the change folders and every item, but deletes branches only, and `src/devops_cli/roadmap/adr.py:231-240` answers a directory that is not there with no record.

## Goals / Non-Goals

**Goals:**

- One class line of `devops roadmap inbox` for each active change folder whose issue is not an open item, with one request for each repository.
- One store read that lists the folders of a directory, which reuses the contents request and the grammar that the repository has.
- The three folders of the issue's list that are still on the default branch go, and no other folder changes.

**Non-Goals:**

- No read of a closed issue, and no read of `state_reason`: the line names both clearing steps and the agent picks one after it reads the issue.
- No new command, no new setting, no new record key, no new gauge series and no new dependency.
- No backfill of the folders of the other closed issues that the issue does not name: the new line reports them, and an agent works each one.
- No change to the `cleanup` step, which deletes branches and reads the change folders for its own plan.

## Decisions

- **One store read `repository_directories(directory, *, ref=None)`.** It sends the contents request that `_contents` sends at `src/devops_cli/roadmap/stores/github_store.py:1701-1724`, validates it with `_DIRECTORY`, and keeps the entries of the type `dir`, which is the counterpart of `_FILE_ENTRY` at line 670. It returns the sorted paths, as `repository_files` does, so the grammar of `planned.py` reads them unchanged. It raises `GitHubFileNotFoundError` for a directory that is not there, as `repository_files` does.
- **The inbox compares a folder with the open items that it already read.** `read_inbox` passes `items` to the new function, so the read sends one request for each repository and no second listing. The line says `not an open item` for that reason, and it names the read of the issue, so an agent confirms the state before it deletes a folder.
- **One new public function `active_folders` in `src/devops_cli/roadmap/planned.py`.** It joins the paths of `repository_directories` and reads them with `folders_by_issue` and the compiled `CONST_OPENSPEC_CHANGE_DIR_RE`, so the inbox holds no second grammar of a change folder.
- **The class `stale_change` comes after `queue` and before `digest`.** Both are repository-level lines that wait on no item: `labels` and `queue` hold the state of the repository, `stale_change` holds the state of its change folders, and `digest` holds the state of the cluster, so it stays last among the jobs' lines.
- **The class is not counted.** `COUNTED_KINDS` (`src/devops_cli/roadmap/inbox_kind.py:33-42`) stays at 8 kinds, so `openspec/specs/metric-instruments/spec.md:267-276` and the panel "Inbox Items by Kind" of `k8s/devops/dashboards/project-metrics.json` keep their series and change in no line.
- **The line names both clearing steps and the read of the issue.** The contents answer of a directory holds no `state_reason` (`_DirectoryEntryPayload`, `src/devops_cli/roadmap/stores/github_store.py:401-405`), and a read of the reason of each closed folder takes at least one more request for each repository, so the line names `devops gh issue view`, `devops openspec archive` and the delete in a pull request. This is the answer that the refine section of the issue records for its key question of the close reason.
- **The line has no age and it holds the follow command.** The inbox reads no closed issue, so it holds no update time of the issue, and the age shows `-` as the line of the class `queue` does. The line is about an item, so `item` holds the issue number and the follow command prints, as `openspec/specs/roadmap-inbox/spec.md:188-197` asks.
- **A repository without `openspec/changes/` gives no line.** `service.repos` holds repositories that do not use OpenSpec, and `read_adrs` at `src/devops_cli/roadmap/adr.py:231-240` answers a missing directory the same way. Any other failed read raises, so a read that could not complete is never taken as a repository with no stale folder.
- **The three requirements of the class are ADDED, and no requirement is MODIFIED.** The two requirements that the read touches, "The inbox reads a bounded number of requests and writes none" and "A listing takes one request for each 100 rows", hold descriptions of more than 500 characters, and `openspec validate --strict` refuses a MODIFIED copy of each (`⚠ [WARNING] roadmap-inbox/spec.md: MODIFIED "The inbox reads a bounded number of requests and writes none": Requirement text is very long (>500 characters)`). A change made for that purpose trims them; this change keeps them and states the read and its one request in its own requirement.
- **The three folders go in the pull request that delivers this change.** `openspec/changes/3445-derive-stage-golden-set-case-counts` holds no spec delta, and the deltas of 3916 and 4812 (`review-manual-index` and `roadmap-consolidate-shortlist`) were never archived, so no living spec of `openspec/specs/` changes.

## Rejected alternatives

- **A result line of the `cleanup` step.** The step holds the folders and every item (`src/devops_cli/roadmap/steps/cleanup.py:274-275`), but an agent works the lines of the inbox (`docs/ROADMAP_WORKFLOW.md:39`), and no agent works the result lines of `cleanup`, which deletes branches.
- **Read the `state_reason` of each closed issue in the inbox.** `open_items` reads `state=open` only (`src/devops_cli/roadmap/stores/github_store.py:1184-1187`), so the inbox holds no closed issue and no `state_reason`, and the reason of each folder takes one more request for each repository at least, past the cap of the issue.
- **Read the open issues again to compare with every open issue and no item.** A second listing of `state=open` costs one request for each 100 open issues for each repository (`_read_issues`, `src/devops_cli/roadmap/stores/github_store.py:2100-2102`), which is a second request in most repositories and breaks the cap.
- **Read one recursive git tree of the repository.** `git ls-tree -r origin/main openspec/changes/` lists 57 files of the 10 active folders, and a recursive tree of the repository returns every path of the repository, so the answer is large for the same folder names.
- **A clone of the repository.** It costs many requests and bytes, and the inbox reads GitHub only (`src/devops_cli/roadmap/inbox.py:554-560`).
- **A new `devops roadmap changes` command.** It adds a command, a help text, a page of `docs/commands/` and a caller for one line that the inbox already has a place for.
- **`openspec archive --skip-specs` for an issue that closed as not planned.** An archive records delivered work, and `openspec archive --help` of version 2.3.0 gives no command that drops a change that will not be built.
- **Delete every folder whose issue is not open in this pull request.** The issue names 3 folders that are still on the default branch, and the line reports each other folder after the merge: `openspec/changes/4687-brain-daily` is one of them, and the issue does not name #4687.

## Risks / Trade-offs

- A folder of an open Candidate, which holds no Priority, is reported as a stale folder, because `select_items` drops it (`src/devops_cli/roadmap/stores/store.py:1457-1460`) and the read sends no second listing. The line names the read of the issue with `devops gh issue view`, so an agent that finds an open issue deletes nothing. The mitigation keeps the one-request cap; a second listing would not.
- The row `metrics` of the Service reads the inbox at each round (`src/devops_cli/roadmap/run.py:1163`), so each repository gets one more request at each round. At `roadmap.metrics.interval_minutes` 15 that is 96 requests a day for each repository, below the page cap of the listing that the same read already sends.
- A folder whose name is not `<issue>-<slug>` gives no line, because the grammar of `CONST_OPENSPEC_CHANGE_DIR_RE` reads no issue from it. Such a folder is a fault of the repository, and `openspec validate --all --strict` reports it.
- The three folders go with no test: a deletion names its command, and `npm exec --offline -- openspec validate --all --strict` and `git ls-tree HEAD openspec/changes/` prove it.

## Migration Plan

None. No setting, record key, manifest or stored data changes. The line appears at the next run of `devops roadmap inbox` and at the next round of the row `metrics` after the release reaches the cluster.
