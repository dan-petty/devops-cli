# Design: #11144

The step writes `.files` of the compare to `$RUNNER_TEMP/files.json`, and `release_files` reads it as a list of `PullRequestFile`. The base branch and the head commit come from the pull request event through `env`.

## Failed reads

`gh api` writes with a redirect and not through a pipe. The default shell of the job, `bash -e`, then stops at a failed read, and the check does not start. The command also refuses a file that is missing, is not JSON or does not hold a list of changed files.

## Limit of 300 files

GitHub lists at most 300 files of one compare. A list of that length holds paths outside the four release files, so the check refuses it.

## Rejected alternatives

- **Allow a loopback address for `api.github.com` in the egress rules.** Rejected: that loosens a security rule, and only the owner can decide that.
- **Read the files of the pull request.** Rejected: that list can hold files of `main` after the merge base moves (#5388).
