# Design

## Decisions

### The verdict carries the summary, and the merge check reads it

`assess_merge_readiness` already reads the review records of the head commit once, for the defect
verdict (`src/devops_cli/github/merge_readiness.py:729-733`, with `read_pr_review_records` and
`head=head_sha`). `devops pr merge-check` always runs that function first
(`src/devops_cli/commands/pr.py:2121`), then passes the verdict to `evaluate_merge_check`. The
other criteria take their data from that verdict, and only `active_jobs` reads outside it, because
no readiness step reads Jobs (`_check_active_jobs` takes `runner` and `list_jobs`).

So `_judge_defects` stores the summary that it reads in the new field
`MergeReadiness.review_records` (`ReviewRecordsSummary | None`, default `None`), as it stores
`defect_state` today. `evaluate_merge_check` reads that field and calls no reader. It keeps its
signature, its read-only contract and its request count: the command keeps one `GET` of the issue
comments.

- When the read succeeds, the field holds the summary of the head commit, which
  `read_pr_review_records` builds. Its `records` are the records of the head commit, its
  `stale_records` are the records of older commits, and `clean_lenses` and `clean_lens_count` come
  from `records` only. The criterion does not look at `stale_records`.
- When the read raises `DevOpsCLIError` or `OSError`, `_judge_defects` adds the blocker
  `defect_unread` and leaves the field `None`. The criterion then fails closed with
  `read_error` true.
- When the pull request payload names no head commit, `_judge_defects` returns before it reads,
  and the field stays `None`. The criterion fails closed in the same way.

### The criterion `review_lenses`

The criterion is the last of the criteria, so the order of the existing lines does not change. It
passes only when `summary.clean_lens_count >= _MIN_CLEAN_LENSES`, where `_MIN_CLEAN_LENSES` is 2
and only `merge_check.py` reads it.

The detail always gives the clean lenses with their clean record counts, in the form of the line:

- Pass: `2 clean lenses (devsecops=1 qa=1)`.
- One lens with two clean records: `1 clean lens (devsecops=2); 2 distinct lenses required`. The
  lens is named, as the acceptance criteria require.
- No clean record: `0 clean lenses; 2 distinct lenses required`.
- Summary not available: `review records are not available (<blocker text>)`, or
  `review records were not read` when no blocker names a cause. `read_error` is true.

The per-lens count is the number of records in `summary.records` that are clean and have that
lens, for each lens of `summary.clean_lenses`. So the line and the criterion use the same set of
lenses. The module defines no lens list and no record model: the lens names are the `Persona`
values that the summary already holds.

### The line `lenses:`

`MergeCheckReport` gets the field `lenses_line: str`. `evaluate_merge_check` builds it, and
`devops pr merge-check` prints it on its own line after the criterion lines, before the exit. A
criterion line starts with `PASS` or `FAIL`, so the line cannot be a criterion line.

- `lenses: devsecops=1 qa=1`: the clean lenses sorted by name, `<lens>=<clean records>`, joined by
  one space.
- `lenses: none`: the head commit has no clean record.
- `lenses: unknown`: the summary is not available.

### The read error of the criterion

When the verdict also holds the blocker `defect_unread`, the criterion `readiness` fails with the
same cause. Both failures carry `read_error`, so `MergeCheckReport.only_read_errors` stays true
when no other criterion fails, and the command exits with `typer.Exit(1)` and not `VerdictExit`,
as for the other read failures.

## Rejected alternatives

### Inject a `ReviewRecordsReader` into `evaluate_merge_check`

The issue refinement proposed a keyword parameter `read_review_records` that defaults to
`read_pr_review_records`, which `evaluate_merge_check` would call with `owner/repo` and the pull
request number. Rejected: it makes a second read of the same records.

- The probe of `devops pr merge-check 42` shows one `GET issues/42/comments?per_page=100`. A second
  read adds at least one more `GET` of the comments (one for each page of 100 comments). Without
  `head=`, it adds a `GET pulls/42` too (`src/devops_cli/github/review_records.py:202`).
- Two reads see two snapshots. A record written between them gives a defect verdict and a lens
  count that disagree.
- `src/devops_cli/github/merge_readiness.py:130` already defines `ReviewRecordsReader` for the
  verdict. A second injection point for the same data gives tests two fakes to keep in step.

### Call `read_pr_review_records` directly in `merge_check.py`

Rejected for the same two reasons, and because a test then needs the GitHub session fake and the
pull request route in addition to the comments route, where the verdict gives the summary as data.

### Print the lens count as a field of the criterion line only

Rejected: the acceptance criteria require a line that starts with `lenses:`, and
`MergeCheckCriterion.format_line` always starts with `PASS` or `FAIL`
(`src/devops_cli/github/merge_check.py:54-56`).

### Print the distinct lens names or their number only

Rejected: `lenses: devsecops qa` and `lenses: 2` do not match the example `lenses: devsecops=1
qa=1` of the issue, and the second hides which lens has how many clean records. A head with two
clean records of one lens needs the count (`devsecops=2`) to explain its failure.

### Skip the criterion when the read fails

Rejected: a skipped criterion would let the merge check pass without the lens gate when GitHub
reads fail. `_check_active_jobs` and the other criteria fail closed with `read_error`
(`src/devops_cli/github/merge_check.py:190-196`).

### Add a lens list, a record field or a writer

Rejected: the acceptance criteria forbid it. `Persona` and `ReviewRecordsSummary` hold every datum
that the criterion needs (`src/devops_cli/github/review_records.py:44`, `:63-64`).
