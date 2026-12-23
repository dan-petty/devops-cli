# Design

## Decisions
- The state key is the head SHA. `_find_state_comment` in `src/devops_cli/roadmap/stores/job_comments.py` then finds the one comment of the head and login.
- `JobComment.merge` takes the found comment and returns the new body. The writer thus reads the comments once.
- Each hidden payload line holds one record. `_judge_defects` in `src/devops_cli/github/merge_readiness.py` lets the latest record decide. With one time for the whole comment, an old `defects` record and a new `clean` record would be equal, and the merge check would fail closed.
- The newest record comes first and holds no time, so it takes the `updated_at` of the comment. A newer record moves it down, and the writer then stores that `updated_at` in it as `recorded_at`. Thus all times come from GitHub.
- The reader keeps only the latest record of each login and lens on the head. One login can have two comments on a head while a comment with the key `<head>:<lens>` exists.
- `FileLock` in the user cache directory holds the read and the write together. The reviewers of a pull request run on one host. Two hosts with one login can still write at the same time, and the later write then removes the other record.

## Rejected alternatives
- Store the clock time of the host in each record: with a clock 3 minutes fast, a later `defects` record got an older time than two `clean` records, and `_judge_defects` returned `clear`.
- Post both lenses with one command: two reviewers finish at different times, so the second still posts a comment. On `dan-petty/homelab#1932` two lenses arrived 1 second apart.
- One comment for the whole pull request: `devops pr merge` in `src/devops_cli/github/pr_merge.py` needs a review comment that is not older than the head commit, and the requirement `Current-head reader and stale detection` keeps the records of earlier heads.
- Remove the repeat guard exception (`allow_repeat=True`): the guard then refuses the record of a new head again (#11028).
