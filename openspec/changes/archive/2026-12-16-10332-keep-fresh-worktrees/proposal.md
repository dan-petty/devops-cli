# Proposal: #10332

## Why

#10332: `devops repos worktrees add` first removes the merged worktrees. It treats a clean worktree as merged when `origin/main` holds its tip. A new worktree has no commit of its own, so its tip is on `origin/main`. The `add` of a different session then removes that worktree and deletes its branch while the first session works in it.

The rule also disagrees with the living specification. `repos-worktrees-prune` says that only a merged pull request whose head is the tip makes a worktree removable, "whatever refs contain its tip".

## What Changes

- `prune_worktrees` no longer treats a worktree as merged because `origin/main` holds its tip. Only a merged pull request whose head is the tip does that. `worktrees prune` and the reclaim of `worktrees add` both get this behavior.
- A new requirement of `repos-worktrees-add` replaces the requirement that named the ancestor rule.

This change fits one pull request.

## Capabilities

- `repos-worktrees-add`: the requirement "A removed worktree loses its local branch" replaces "Prune removes merged worktrees with their local branches".

## Impact

- A new worktree with no commit stays when a different session runs `worktrees add` or `worktrees prune`.
- A clean worktree that has a tip on `origin/main` and no merged pull request with that head now stays. Examples are a new worktree that nobody uses and a detached checkout of `main`. A person removes it with `git worktree remove`, or `worktrees prune --force` removes it with all other worktrees.
- The squash merge of this repository puts a different commit on `main`. Thus the removed rule found no squash-merged branch.

## Feasibility

At `391237873`, `uv run pytest tests/git/test_repos_worktrees_reclaim.py -k fresh_worktree` failed for the two cases, `at-main` and `behind-main`: the second `add` reported `w-2337` as `removed`.

## Existing Tool Considered

Worktrunk (https://github.com/max-sixty/worktrunk, Apache-2.0) got the verdict `partly` in the alternatives check of #10332: it does not have the scope rule or the pull request rule of `worktree_inventory.py`. This change builds nothing. It deletes `_is_ancestor_of_origin_main`, the `is_ancestor` parameter of `_decide`, the test of the ancestor rule and the `merge-base` answer of the git fake.
