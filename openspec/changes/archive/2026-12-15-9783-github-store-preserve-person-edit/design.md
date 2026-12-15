## Context

GitHub's REST `PATCH /repos/{owner}/{repo}/issues/{number}` replaces the entire issue body without conditional `If-Match` enforcement. Intra-process locking (`_JOB_RECORD_LOCK`) and cross-pod store locks only serialize store writers; an edit by a person in the browser or via `devops gh issue edit` can land in the seconds between `GET` and `PATCH` and be silently overwritten (#9783).

## Goals / Non-Goals

- **Goals:**
  - Detect any concurrent body text edit overwritten by `PATCH` using GitHub GraphQL `userContentEdits(first: 3)` (verified live on GitHub GraphQL: `userContentEdits` is newest-first, so `first: 3` returns the 3 newest edits and `diff` holds the post-edit body).
  - Count every detected lost edit in `ROADMAP_RECORD_LOST_EDIT_TOTAL`.
  - Recover the person's body text and re-apply record changes once for record writes; stop with `RoadmapItemChangedError` on a `text=` write or a second loss.
- **Non-Goals:**
  - Three-way text merging for `text=` writes (callers must re-read and recompute their body).

## Decisions

- **Use `userContentEdits(first: 3)` rather than `last: 3`:** Live GraphQL inspection on `dan-petty/devops-cli#4693` proved that GitHub orders `userContentEdits` newest-first (`last: 3` returns the oldest 3 edits from issue creation, while `first: 3` returns the 3 newest edits, with `nodes[0].diff == issue.body`).
- **Compare text outside the record block:** `_find_lost_body_edit` excludes the store's own `PATCH` (`diff == written`), stops at the pre-`GET` revision (`diff == before_raw_body` or `edited_at < before_updated_at`), and checks that the text outside the record block changed. This preserves the existing `#4555` mark-repair path for concurrent record-only store writes.
- **At most one corrective write:** A second loss in one `_edit_issue` call or any loss on a `text=` write increments `ROADMAP_RECORD_LOST_EDIT_TOTAL` and raises `RoadmapItemChangedError`.

## Risks / Trade-offs

- **One extra GraphQL read per issue body `PATCH`:** Uses the GraphQL quota (separate from REST quota) and adds one lightweight query per body write; eliminates silent loss of human edits.
