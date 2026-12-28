# Design

## Context

See `proposal.md` - Why. Two body writers render a whole issue body from their job data and send it with `GitHubClient.update_issue_body`: `reconcile_finding_issues` at `src/devops_cli/roadmap/finding_issues.py:756` and `_apply_grade_actions` at `src/devops_cli/roadmap/steps/grade_check.py:1003`. Both calls replace the whole body and do not go through the roadmap store. The store has the operation that keeps the record block and takes the record lock: `GitHubRoadmapStore.write_issue_body` (`src/devops_cli/roadmap/stores/github_store.py:1782-1788`) and the contract at `src/devops_cli/roadmap/stores/store.py:1853-1855`. The store contract test proves that a body write keeps the record block (`tests/roadmap/stores/test_roadmap_store_contract.py:634-646`). `_sync_onboarding_issue` (`src/devops_cli/github/onboard/service_onboard.py:303-332`) writes a marker-bounded report through that method and keeps the tail after its end marker; `_split_report_and_tail` (`service_onboard.py:228-238`) uses the end marker when present and else cuts at the first job block to preserve old issue bodies.

The body helpers in `src/devops_cli/roadmap/body_hash.py` already find job blocks with CommonMark rules: `block_marker_spans` (`:330`), `job_block_bounds` (`:355`), `close_blocks_before_markers` (`:395`) and `close_open_block` (`:366`). The job blocks of the body are the refine section, the alternatives block and the task-update block (`_JOB_BLOCKS`, `body_hash.py:64-70`). Refine and alternatives keep text outside their own block (`src/devops_cli/roadmap/refine/refine.py:6502-6503`; `src/devops_cli/roadmap/alternatives.py:1478-1490`), so marked finding and grade-check text stays in the outside text.

## Goals / Non-Goals

**Goals:**

- A finding edit keeps the record block, the refine section and the alternatives block.
- A clean finding run changes only the hidden marker's miss count on the current body and keeps text written after the search.
- A grade-check edit keeps the record block, the refine section and the alternatives block.
- Both writers use `RoadmapStore.write_issue_body` and take the record lock.

**Non-Goals:**

- Change `infra drift` (`src/devops_cli/infra/drift.py:136`) or `infra-apply` (`src/devops_cli/roadmap/steps/infra_apply.py:253`). #11975 proves only the finding-issue path and the acceptance names the grade-check writer.
- Change the store, the record lock, the refine writer, the alternatives writer or the task writer.
- Change the finding marker syntax, the grade marker syntax or the issue search queries.

## Decisions

### D1: Wrap each writer's own text between a start and an end marker

Add two constants for the finding text and two for the grade-check text to `src/devops_cli/config/constants.py`, beside the refine and alternatives markers:

- `CONST_ROADMAP_FINDING_TEXT_START_MARKER = "<!-- devops-roadmap-finding-text:start -->"` and `CONST_ROADMAP_FINDING_TEXT_END_MARKER = "<!-- devops-roadmap-finding-text:end -->"`.
- `CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER = "<!-- devops-roadmap-grade-check-text:start -->"` and `CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER = "<!-- devops-roadmap-grade-check-text:end -->"`.

`render_finding_body` (`finding_issues.py:294-318`) returns its current Markdown, including the hidden `devops-finding-issue` marker, between the finding text markers. `_render_body` (`grade_check.py:388-461`) returns the hidden `devops-job-grade` marker and its Markdown between the grade-check text markers. Both close an open block before the end marker with `close_open_block` (`body_hash.py:366`), as `_normalize_rendered_report` does for the onboarding issue (`service_onboard.py:241-249`), so the end marker is an HTML block of its own.

Each create path files the marked body, so every new finding or grade-check issue carries the pair. An older issue or a test body without the pair stays readable: the shared helper in D2 keeps its job blocks.

Rejected: replace only the text before the first job block as the normal rule. A job block marker is not stable across jobs (`_JOB_BLOCKS`, `body_hash.py:64-70`), and a new job block can appear before the old one, so a cut at the first block can remove text that no job owns. The issue offers this rule as a fallback, and D2 uses it only when the body has no marker pair.

### D2: One shared helper replaces only the marked text and keeps job blocks

Add `replace_marked_text(body, text, *, start_marker, end_marker)` to `src/devops_cli/roadmap/body_hash.py`. `text` is the new own text with its marker pair.

1. Run `close_blocks_before_markers(body)` (`body_hash.py:395`), so the job blocks stay readable after the replacement.
2. Find the existing pair with `job_block_bounds(body, start_marker, end_marker)` (`body_hash.py:355`). When it exists, return `body[:start] + text + body[end:]`.
3. When the body has no pair, use the cut of `_split_report_and_tail` (`service_onboard.py:228-238`): `spans = block_marker_spans(body)` (`body_hash.py:330`), `cut = spans[0][1]` when `spans` is non-empty and `len(body)` otherwise. Keep `tail = body[cut:].lstrip("\r\n")` and return `f"{text}\n\n{tail}"` when `tail` is non-empty, else `text`. This keeps the refine section, the alternatives block and the task-update block of an existing issue that has no pair yet.

The hidden finding or grade marker stays inside the marked text, so `parse_finding_marker` (`finding_issues.py:240`) and `parse_grade_marker` (`grade_check.py:273`) still read it from the body.

Rejected: put the new text at the end of the body. Refine and alternatives append their blocks at the end (`refine.py:6502-6503`; `alternatives.py:1478-1490`), so the finding or grade text would sit below the job blocks, and the next edit would have to guess where the job blocks start. The marker pair gives the edit one bounded span.

Rejected: parse the body as a Markdown tree in the two writers. The project already owns the CommonMark marker and block rules in `body_hash.py` (`:64-70`, `:330-414`); a second reader would drift from `block_marker_spans`.

### D3: `reconcile_finding_issues` plans from the hit and writes from the current body through the store

`PlannedBodyEdit` (`finding_issues.py:166-177`) keeps its `body` field as the planned body that the plan and dry-run show, and gains the new marker fields and `own_text`:

- `key_hash: str = ""` and `own_text: str = ""`.
- For `findings_changed`, `_plan_present_groups` (`finding_issues.py:428-516`) renders the marked finding text and sets `own_text` to it. `body` is `replace_marked_text(hit.body or "", own_text, ...)`, so the plan shows the kept job blocks.
- For `clean_run_miss`, `_plan_missing_groups` (`finding_issues.py:519-557`) sets `body` to `_rewrite_marker_misses(hit.body or "", marker, 1)` as today and `own_text` empty.

In `reconcile_finding_issues` (`finding_issues.py:715-799`), resolve `body_store = store or get_roadmap_store(repo)` only when `plan.edits` is non-empty. For each edit:

- Read `live = body_store.read_issue_body(edit.number)` (`store.py:1849-1851`). This body has no record block and holds the job blocks that the issue has now.
- For `findings_changed`, set `new_body = replace_marked_text(live, edit.own_text, start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER, end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER)`.
- For `clean_run_miss`, parse `live_marker = parse_finding_marker(live)`, construct the marker from the edit's `job`, `check`, `key_hash`, `findings_hash` when `live_marker` is None, and set `new_body = _rewrite_marker_misses(live, live_marker or fallback, edit.misses)`. Only the miss count changes in `live`.
- Call `body_store.write_issue_body(edit.number, new_body)` (`store.py:1853-1855`). Do not call `gh_client.update_issue_body`.
- Keep the existing `edited_numbers` entry and `_emit_doc_finding_sample` call.

`plan_finding_issues` and `dry_run_finding_issues` keep sending no request and no write: they read only the search result and render the planned body.

The store parameter already exists in `reconcile_finding_issues` (`finding_issues.py:725`) and defaults to `get_roadmap_store(repo)` through `_file_via_intake` (`finding_issues.py:688`). A test passes the `roadmap_store` fixture and seeds the issue with `seed_issue` (`tests/support/fakes/roadmap_store.py:406`); the store records one `write_issue_body` entry in `job_writes` (`:592-594`).

Rejected: write `edit.body` from the search hit with `write_issue_body`. `write_issue_body` keeps only the record block (`github_store.py:1782-1788`); it replaces the body text with the given text. A block that a job wrote after the search would be lost, and the clean-run acceptance requires the current body.

Rejected: keep `gh_client.update_issue_body`. It sends the whole body with no record lock (`finding_issues.py:756`; `src/devops_cli/github/client.py:1285`), drops the record block and keeps no job blocks.

### D4: `grade-check` uses the same marker and store rules

`PlannedGradeEdit` (`grade_check.py:176-184`) gains `own_text: str = ""`. `_plan_existing_issue` (`grade_check.py:765-814`) renders the marked grade-check text with `_render_body`, sets `own_text` to it, and sets `body` to `replace_marked_text(hit.body or "", own_text, ...)` so the plan keeps the job blocks.

`_apply_grade_actions` (`grade_check.py:991-1025`) and `run_grade_check` (`grade_check.py:1028-1090`) gain an optional `store: RoadmapStore | None = None`. When `edits` is non-empty, resolve `body_store = store or get_roadmap_store(repo)`. For each edit, read `live = body_store.read_issue_body(e.number)`, set `new_body = replace_marked_text(live, e.own_text, start_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_START_MARKER, end_marker=CONST_ROADMAP_GRADE_CHECK_TEXT_END_MARKER)`, and call `body_store.write_issue_body(e.number, new_body)`. Do not call `gh_client.update_issue_body`. Pass `store` to `_file_via_intake` so a create in the same run reuses one store when a caller gives one; keep the close and comment calls as they are.

The create candidate keeps the marked body from `_render_body`, so a new grade-check issue carries the marker pair. `parse_grade_marker` still reads the hidden marker inside the pair.

Rejected: write the whole rendered grade body through the store. The store keeps the record block only; the refine section and alternatives block would go. The marker replacement in D2 keeps them.

Rejected: use a different editor for grade-check. Its body has the same shape as a finding body: job text at the start and job blocks after it. One helper keeps one rule and one set of tests.

### D5: The two other body writers stay unchanged

A probe, `rg -n "update_issue_body" src/devops_cli`, gives 4 call sites: `finding_issues.py:756`, `grade_check.py:1003`, `steps/infra_apply.py:253` and `infra/drift.py:136`. This change replaces the first 2 with the store write. The `infra drift` and `infra-apply` call sites stay unchanged: #11975 proves only the finding-issue path, and its acceptance criteria name the finding-issue and grade-check paths. A later item can give them the same treatment with their own acceptance tests.

Rejected: change all 4 call sites in one pull request. The issue states that only the finding-issue path was proved and names no acceptance for the infra writers; changing them would widen the change past its proof and tests.

## Risks / Trade-offs

- **Existing issues without a marker pair.** Issues created before this change, such as the finding issues described in #11975, have no marker pair. Their first edit uses the fallback cut at the first job block (`D2`), which keeps the refine section, the alternatives block and the task-update block. Text that a person wrote before the first job block is replaced by the job text. The new body then carries the pair, so later edits use the marker span.
- **One extra read per edited issue.** The apply step reads `read_issue_body` before `write_issue_body`; the GitHub store reads the issue again inside the lock (`github_store.py:1782-1788`). This is one extra read of an edited issue and is needed to keep blocks written after the search.
- **Concurrent body writes.** A job that writes a block between this writer's read and its store write can still lose that block, because `write_issue_body` uses the caller's text and merges only the record. This change narrows the window and fixes the reported loss; it does not add a compare-and-swap of the body text.
- **Body readability.** The helper runs `close_blocks_before_markers` and the renderers close open blocks before the end marker, so the next CommonMark read finds the marker pair and the job blocks (`body_hash.py:64-70`, `:366`).

## Open Questions

None.
