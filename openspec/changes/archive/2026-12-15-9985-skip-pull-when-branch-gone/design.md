# Design

## Decisions
- Detect gone upstream branches using `git for-each-ref --format=%(upstream:track) refs/heads/<branch>` after `fetch_all_remotes` runs `git fetch --prune`, avoiding any change to `pull_command`'s recorded git call sequence.
- Never auto-switch checkouts or delete local branches during `devops repos sync`; warn with the clone and branch name (`on a branch whose remote is gone`) and exit 0.

## Rejected alternatives
- Switching the clone back to `main` automatically: rejected by the issue ("It never changes the checkout and never deletes the local branch") because dirty working trees or unmerged local commits must stay untouched.
