# Design

## Decisions
- **Fix the selection, not the refusal.** The window code refuses a time before the history on purpose (a test holds it). The due selector made the request that cannot run, so it stops making it.
- **The creation time of the repository is the bound.** The selector reads no git history, because it runs before a clone. GitHub gives `created_at` in the read of the repository that the code makes for the visibility, so the change adds no request.
- **The week of the creation is lost.** A repository has no commit at the start of that week, so no review can start there. A review from the empty tree would need a new base rule in the window code.

## Rejected alternatives
- **Catch the error in the run loop and mark the week done.** It swallows an error, and the week would show as reviewed.
- **Review from the empty tree.** It changes what a window means, for a partial week of one repository.
- **Raise `due_limit`.** The failing week stays first and still blocks the weeks behind it.

## Known limit
A repository that GitHub made after it held history (an import) has commits before `created_at`. The selector skips its weeks that start before `created_at` inside the lookback of 30 days. The loss is bounded to that lookback. A repository that GitHub made empty and that got its first commit in a later week than `created_at` still has a week that cannot run. Such a week stays rare, and a later change can read the first commit instead.
