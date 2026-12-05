# Design

## Decisions
- **Single registry enum (`CommentJob`)**: All job comment markers and repeat-guard row names (`<= 12` series for `ROADMAP_COMMENT_REPEATS_REFUSED_TOTAL`) are declared once in `src/devops_cli/roadmap/stores/comment_registry.py`. Both `CONST_ROADMAP_JOB_COMMENT_MARKERS` and `COMMENT_JOBS` are derived from `CommentJob` specifications.
- **Hidden key line format**: `job_comment` always preserves full body text (zero truncation), ensures the body starts with the registered job marker, and appends `<!-- devops roadmap key job=<job> kind=<state|event> key=<encoded_key>[ hash=<sha256>] -->` at the end. Key matching parses and compares exact `(job, kind, key)`.
- **Person-prose vs job-comment classification**: `comment_job(body)` matches only a trailing registry key line OR an exact opening header marker line (never inline marker text inside prose paragraphs). `trust.is_person_comment` returns `False` whenever `comment_job(comment.body)` is not `None`, ensuring job comments posted under a person's token still classify as job comments.
- **`STATE` vs `EVENT`**: `STATE` edits an existing comment of the same `(job, key)` owned by the writer's actor in place; `EVENT` compares sorted-facts SHA-256 against the last matching `(job, key)` `EVENT` comment regardless of intervening person comments, then applies the 7-day repeat guard before creating.
- **Stop / stop-clear keying**: Both `ImplementReport.stop` / `implement_submit` / `watch_row` stops and `stop_clear` pass `implement.job` as the `JobComment` key with `CommentKind.EVENT` so retries consume one person comment without looping.

## Rejected alternatives
- **Keeping scattered helpers alongside `store.comment`**: Rejected because direct calls bypass marker/key rules and cannot be structurally prevented.
- **Storing EVENT hashes in the issue body record**: Rejected because extra body PATCHes race with record writers; storing `hash=` in the trailing hidden key line avoids body writes.
