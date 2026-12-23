# Proposal: #10687

## Why
Of the test files with the mark `live("git")`, 157 build a real working tree. In 22 more files, almost all the marked tests need only the answer of a git command, or no git (#10687). These tests started the real git and read the history, the origin and the configuration of the host.

## What Changes
- 19 files start no real git and have no mark. The answers come from `git_fake`, from two new recorded scenarios (`pinned_corpus` and `unfetched_commits`) and from two shared helpers in `tests/support/git_repo.py` (`answer_head` and `outside_git`).
- Two files keep the mark on one test each. That test checks what the real git does.
- Two tests that started `git grep` read the source files.

No product code changes, so the change has no spec delta.

## Capabilities
None. The spec `test-git-live-mark` holds as before.

## Impact
The tests of these files do not depend on the clone, the origin remote or the git configuration of the host. The change fits one pull request.

## Feasibility
Each file ran without the mark. The guard of the suite named each git command that had no fake. The stage harness and the other files that make a repository with `git init`, `git clone` or `git worktree` keep the mark. `tests/core/test_process.py` also keeps it, because it tests the process runner with real children.

## Existing Tool Considered
`git_fake` and its recorder exist (ADR 0056), and `answer_origin` of `tests/support/gh_process.py` gives the origin. No new tool and no new fake are necessary.
