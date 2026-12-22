# Design

## Context

See `proposal.md` - Why. Row 9 compares the rendered files with the commit that it compares through one tree read (`src/devops_cli/github/client.py:820-831`). `_file_states` maps each tree entry path to its object ID and compares it with `_blob_sha(text)` (`src/devops_cli/github/onboard/template_pr.py:74-107`). `_blob_sha` always hashes with SHA-1 (`template_pr.py:74-77`), and `_template_changes` calls `_file_states` against the head of the open template pull request (`template_pr.py:321-323`). A change line makes `template_row` call `_push_files` (`template_pr.py:542-547`), which writes one commit on `ci/repository-template` over the default head.

The wait of row 9 is one `gh pr checks --watch --interval 15` child with `timeout=_CHECKS_WAIT_SECONDS` (900 s) (`template_pr.py:269-293`). The row reads the checks with `read_pr_checks` after the child ends, unless the child exits 124. `read_pr_checks` reads the answer `no checks reported` as the pending stand-in (`src/devops_cli/github/check_verdict.py:438-439`), so a head whose check runs have not appeared yet gives a pending summary and row 9 returns `waiting` before the 15 minutes.

The fake GitHub of the row 9 tests builds every blob entry with SHA-1 (`tests/support/github_repository.py:282-285`, `tests/support/github_repository.py:943`) and answers `gh pr checks --watch` at once (`tests/support/github_repository.py:1179-1187`).

## Goals / Non-Goals

**Goals:**

- Row 9 hashes a rendered file with the object format of the target repository, so a SHA-256 repository whose open template pull request holds the render gets no write.
- Row 9 waits for the check runs of the current head for at most 15 minutes through the clock seam, and gives passed check runs to row 10.
- The tests of the fake GitHub cover a SHA-256 repository and the wait through the `clock` fixture.

**Non-Goals:**

- Replacing Copier or adding `copier update` to row 9.
- Changing the rule that the repository owns the files that it holds (`docs/repos/onboard.md:46`).
- Making `--only 11` read the checks without row 9.

## Decisions

### D1. Hash a rendered file with the object format of its tree entry

`_blob_sha(text, object_format)` hashes `<b"blob %d\0" + bytes>` with `hashlib.sha1` for `sha1` and with `hashlib.sha256` for `sha256`. `_object_format(sha)` gives `sha256` when the object ID has 64 characters, else `sha1`. `_file_states` calls `_blob_sha(text, _object_format(held[path]))` at `template_pr.py:98`.

Proof: in a repository that `git init --object-format=sha256` makes, `git rev-parse --show-object-format` prints `sha256` and `git ls-tree HEAD` prints a 64-character blob ID; `hashlib.sha256(b"blob 6\000hello\n").hexdigest()` gives the same 64 characters, and `hashlib.sha1` gives 40. A GitHub tree entry carries the object ID of the path (`src/devops_cli/github/client.py:555-557` holds `path` and `sha`), so the entry that the comparison reads gives the format with no extra request. `_TreeEntry` holds no type: a folder or link at a path (for example the `tree-of-...` entry of the fake) gets another hash input and still counts as other text, as `docs/repos/onboard.md:46` says.

### D2. Wait with `poll` through the clock seam

`_watch_and_read_checks` keeps its name and replaces the `gh pr checks --watch` call with `poll` from `src/devops_cli/core/polling.py:60-93`:

- `read=lambda: read_pr_checks(number, repo)`;
- `done=lambda summary: summary.exit_code != 8`: `CheckVerdictSummary.exit_code` is 0 for passed or skipped checks, 1 for a failed check or an unread answer, and 8 while a check is pending (`src/devops_cli/github/check_verdict.py:112-127`);
- `interval=_CHECKS_WATCH_INTERVAL_SECONDS` (15 s), `timeout=_CHECKS_WAIT_SECONDS` (900 s), `on_timeout=lambda last: last`.

`poll` reads `clock.monotonic` through `StopAfterDelay` (`src/devops_cli/core/polling.py:46-57`) and waits through `clock.sleep` (`polling.py:92`). The `clock` fixture moves the wall and monotonic clocks when the code sleeps (`tests/support/fakes/clock.py:111-126`), so a test with pending checks ends the 15-minute wait at once and can change `state.check_runs` with `after_each_sleep`. `read_pr_checks` reads `no checks reported` as the pending stand-in (`check_verdict.py:438-439`), whose `exit_code` is 8, so a head whose checks have not started keeps polling.

`_EXIT_TIMEOUT` (`template_pr.py:67`) and the `--watch` invocation (`template_pr.py:271-292`) go. The plan path (`writer.confirm` false) stays one `read_pr_checks` read (`template_pr.py:573`, `_record_open_pull_checks` at `template_pr.py:452-459`).

### D3. Write nothing when the rendered bytes equal the files of the open pull request

`_template_changes` (`template_pr.py:321-323`) compares the rendered bytes with the head tree against the object format. With no change line, `template_row` skips `_push_files`, keeps `pull["head"]["sha"]` as `ctx.template_head` (`template_pr.py:566-568`), waits, and `_checks_row` (`template_pr.py:395-449`) sets `ctx.checks_passed`, `ctx.successful_checks` and `ctx.skipped_checks`, so row 10 and row 11 go on in the same run. The comparison reads no Copier answer: the answer source only labels the report (`src/devops_cli/github/onboard/baseline.py:284-313`).

### D4. Extend the fake repository and change the row 9 tests

`RepositoryState` (`tests/support/github_repository.py:316`) gets `object_format: str = "sha1"`. `git_blob_sha(text, object_format="sha1")` (`github_repository.py:282-285`) hashes with SHA-1 or SHA-256, and `_read_tree` (`github_repository.py:943`) builds each blob entry with `self.object_format`. No test imports `_blob_sha`: the SHA-256 behavior is asserted through `_run` of `tests/github/onboard/test_onboard_rows.py` (the rule of `docs/TESTING.md` holds the tests to the public interface).

The `--watch` process answer (`github_repository.py:1179-1187`) goes with the code that starts the child. The tests of `gh pr checks --watch` change to the poll: `test_row_9_watches_then_reads_every_check_without_required_flag` (`tests/github/onboard/test_onboard_rows.py:2487-2502`) asserts the repeated `gh pr checks --json` reads and no `--required`, and the `watch-timeout-124` case of `test_row_9_waits_on_no_checks_or_watch_timeout` (`test_onboard_rows.py:2520-2538`) becomes the 15-minute poll through `clock`. Every test that reaches pending checks takes the `clock` fixture, including `test_checks_that_do_not_end_leave_the_template_row_waiting` (`test_onboard_rows.py:840-851`).

### D5. No document change

`docs/repos/onboard.md:96` already states that the run sends no write while the files of the open pull request are the files that the repository lacks, and that row 9 waits for the check runs of the head for at most 15 minutes. The code changes to match it; the document stays.

## Rejected alternatives

- **Set `GIT_DEFAULT_HASH=sha256` for the Copier render.** The command runs `copier copy` into an empty temporary folder (`src/devops_cli/github/onboard/baseline.py:435-465`, `_copier_argv` at `baseline.py:327-338`), so Copier never opens the Git objects of the target repository. The index error recorded in #10921 comes from `copier update` in a clone of the SHA-256 repository, which row 9 does not run.
- **Use `copier update` as the guard.** The alternatives check of #10921 records verdict `partly`, with no SHA-256 destination handling, and records that the re-applied answers diff can give a new render. `copier update` also writes to the destination project, against the rule that the repository owns the files that it holds (`docs/repos/onboard.md:46`).
- **Compare Copier answers or answer sources instead of file bytes.** The comparison already reads bytes (`template_pr.py:321-323`), and #10921 records that an answer changes from source `default` to `repository` while the files stay equal. A guard on answers would write for a change that changes no file.
- **Keep `gh pr checks --watch` as the wait.** The whole 900 s goes to one child, and the row returns as soon as the child ends with a code other than 124 (`template_pr.py:269-293`). A fresh head answers `no checks reported`, which `read_pr_checks` maps to a pending item (`check_verdict.py:438-439`), and the 3 runs of #10921 ended in less than 5 minutes with `waiting (#1: its checks have not ended)`. A test can move the `poll` clock (`tests/support/fakes/clock.py:111-126`) but not the clock of a child process.
- **Raise the wait past 15 minutes.** `docs/repos/onboard.md:96` gives a wait of at most 15 minutes, and the next run goes on when the wait ends.

## Risks / Trade-offs

- **A folder or link at a template path:** `_object_format` reads the length of the entry ID, and an entry that is not a blob gets a hash that does not match its text. The path still counts as other text, as it does today (`docs/repos/onboard.md:46`).
- **A confirmed run waits up to 15 minutes:** one `gh pr checks --json` read each 15 s, up to 60 reads, through `run_gh` of `read_pr_checks`. A pending head holds the command for the whole bound; the `--plan` run still reads once.
- **A test without `clock`:** with the poll, a test whose check runs stay pending waits in real time for 15 minutes. The 2 tests that reach pending checks take the `clock` fixture.
- **The live SHA-256 repository:** the fake covers the 64-character IDs and the local `git` output confirms them; no run against a repository of GitHub was made in this plan. The post-merge check in `tasks.md` reads the head before and after a second run.

## Open Questions

- `--only 11` alone still reads `skipped` while the open template pull request holds passed checks, because row 9 does not run and no head is known. #10921 records the observation and asks no behavior for it; `docs/repos/onboard.md:96-98` gives none. This change keeps that behavior.
