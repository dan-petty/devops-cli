---
name: devops-pr-review
description: Review a pull request, record the review and merge it with the allowed command. Use when you review a pull request or merge one that has two clean lenses.
---

# Review and merge a pull request

Do not run bare `gh` commands. Do not call the raw merge API: auto mode refuses it. Do not run `devops config set` or any other command that writes the keyring or `config.yaml`. To learn a command, read its source or run `--help` only.

## Scope of a review

A review checks two things: the change does what the linked issue states, and the code has no smell. It does not judge the architecture or the tools again. A nit never blocks a merge. See [docs/SDLC.md](../../../docs/SDLC.md#scope-of-a-pull-request-review).

## Record a review

1. Run `uv run devops pr view <number> --json headRefOid --jq .headRefOid` to read the head SHA. Read it again before each record.
2. Run `uv run devops pr review-record <number> --head <sha> --verdict clean --lens <lens>` to record a clean review. Use `--verdict defects` when you find a defect. Add `--command "<command you ran>"` for each check that you ran.

The valid lens names are `devsecops`, `architect`, `pm`, `auditor`, `qa` and `challenger`. Any other name fails. A merge needs clean records from two different lenses on the same head SHA. All the lenses of one head share one comment: a record of a second lens edits it. Post no other comment that repeats a record.

## Merge

1. Run `uv run devops pr merge-check <number>` to see each criterion. Exit 0 means that all pass.
2. Run `uv run devops pr merge <number> -R <owner>/<repo> --match-head-commit <sha> --review <review-comment-url>` to squash-merge. The repository must be in `pr.merge.agent_repositories`.
