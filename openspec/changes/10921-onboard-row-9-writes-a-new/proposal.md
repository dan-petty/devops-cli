# Proposal

## Why

`devops repos onboard --confirm --only 9,10,11` writes a new commit to the branch `ci/repository-template` on each run, although the files of the open template pull request already equal the render (#10921). Row 9 compares the blob ID of each rendered file with the object ID of its tree entry, but `_blob_sha` (`src/devops_cli/github/onboard/template_pr.py:74`) always hashes with SHA-1. A repository with the SHA-256 object format holds 64-character SHA-256 object IDs in its tree entries, so the comparison reports a difference on each run. Each new head starts the checks again, so row 9 ends `waiting` and rows 10 and 11 are `skipped`. Row 9 also stopped waiting before the 15 minutes that `docs/repos/onboard.md:96` gives, because one `gh pr checks --watch` child holds the whole wait and ends on a head with no check yet.

## What Changes

- Row 9 computes the Git blob ID of a rendered file with the object format of the target repository: SHA-1 with 40 hexadecimal characters, or SHA-256 with 64. Row 9 reads the format from the object IDs of one tree read. Because of that, the comparison finds the files of an open template pull request equal to the render in a SHA-256 repository, sends no commit and keeps the head.
- Row 9 waits for the check runs of the current head with a poll through the clock seam, for at most 15 minutes, in place of one `gh pr checks --watch` child. A poll that ends on passed check runs returns them to row 10 and row 11 goes on. A poll that reaches 15 minutes leaves row 9 `waiting`.
- Row 9 keeps its comparison of rendered file bytes with the files of the open template pull request. A change of the source of a Copier answer, from `default` to `repository`, sends no write.
- The fake GitHub of the tests gets an object format field, so a test runs row 9 against a SHA-256 repository. The tests of the `gh pr checks --watch` call change to the poll.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The change repairs the behavior of row 9 that `repos-onboard/cli` describes.

### Modified Capabilities

- `repos-onboard/cli`: row 9 hashes a rendered file with the object format of the repository, sends no write when the files of the open template pull request equal the render, waits for the check runs of the current head for at most 15 minutes, and gives the passed check runs to row 10.

## Impact

- `src/devops_cli/github/onboard/template_pr.py`: `_blob_sha`, `_file_states`, `_watch_and_read_checks`, and the `_EXIT_TIMEOUT` constant.
- `tests/support/github_repository.py` and `tests/github/onboard/test_onboard_rows.py`: the object format of the fake repository, the tree entries of the fake, and the tests of row 9.
- No change to `docs/repos/onboard.md`; row 9 there already states this contract.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the repository and with `git`:

- `src/devops_cli/github/onboard/template_pr.py:74-77` hashes every blob with `hashlib.sha1`, and `template_pr.py:98` compares the tree entry `held[path]` with that SHA-1 ID. `_template_changes` (`template_pr.py:321-323`) calls `_file_states` for the head of the open template pull request, so a differing tree entry becomes a change line and `_push_files` (`template_pr.py:542-547`) writes a commit on each run.
- `git init --object-format=sha256` and `git ls-tree HEAD` print `100644 blob 2cf8d83d9ee29543b34a87727421fdecb7e3f3a183d337639025de576db9ebb4\tf`: 64 hexadecimal characters. Python gives the same value with `hashlib.sha256(b"blob 6\000hello\n").hexdigest()`, while `hashlib.sha1` gives `ce013625030ba8dba906f756967f9e9ca394464a` (40 characters). `git rev-parse --show-object-format` prints `sha256`.
- `docs/repos/onboard.md:96` states the contract that the run writes nothing while the files of the open pull request are the files that the repository lacks, and that row 9 waits for the check runs of the head for at most 15 minutes.
- `src/devops_cli/github/onboard/template_pr.py:269-293` gives the whole wait to one `gh pr checks --watch` child with `timeout=_CHECKS_WAIT_SECONDS`. The row reads the checks once the child ends, whatever its exit code, other than 124. `read_pr_checks` (`src/devops_cli/github/check_verdict.py:438-439`) maps `no checks reported` to the pending stand-in, so a head whose checks have not appeared yet ends the wait early and row 9 returns `waiting`. This matches the 3 runs of #10921 that ended in less than 5 minutes with `waiting (#1: its checks have not ended)`.
- The change of the answer source is not the cause of the new commit: `template_pr.py:321-323` compares file bytes with `_file_states`, and the answer source only labels the report (`src/devops_cli/github/onboard/baseline.py:284`).

Not confirmed in this plan: a live run against a SHA-256 repository of GitHub was not made. The fake repository and the local `git` output above confirm the object IDs and the comparison path.

## Existing Tool Considered

Copier (`https://deps.dev/pypi/copier`, MIT, maintained) covers the template render, and the alternatives check of #10921 records verdict `partly`: Copier compares a fresh render with the project, but its documents give no SHA-256 destination handling, and a re-applied answers diff can give a new render. The change keeps Copier for the render and keeps the existing comparison of rendered bytes in `_file_states`; it adds the object format of the repository to the blob hash and the poll through the clock seam. It adds no dependency and builds no template engine. Internal code deleted: `_EXIT_TIMEOUT` and the `gh pr checks --watch` invocation in `_watch_and_read_checks` (`src/devops_cli/github/onboard/template_pr.py:269-293`), and the `--watch` process answer in `tests/support/github_repository.py:1179-1187`.
