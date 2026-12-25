# Design

## Decisions

- **One token for each repository.** Inside `token_repository_scope(<owner>/<name>)`, the lookup of the session token takes the repository of the scope for the `repositories` entry and for the installation of its owner. The `repository` argument of `configured_app` still selects only the installation, because the drift token of a settings stack covers each repository of the owner. The token cache of `core.process` has the repository in its key, so the token of the item and the token of the part do not replace each other. The scope is a `ContextVar`, as `token_permissions_scope` is, so a REST request of the session and a `gh` child get the same token.
- **Only a repository of `service.repos` gets a scope.** The record is text in the body of the item, which a collaborator can edit. A reference to another repository is read with the token of the item, as before.
- **The callback leaves the scope.** `apply_intake` calls `on_filed` inside the scope of the part. The callback writes to the item, so it enters `token_repository_scope(None)`, which goes back to the setting.
- **Record first.** `on_filed` runs between the create and the comment. A rate limit, a stop of the pod and a refused write then all leave a record. The cost is one read and one `PATCH` of the item for each new issue, and a proposal holds at most 3 parts.
- **A failed write is an error of the attempt.** `_file_deferrals` raises `RoadmapRefineError`, and `RefineWriter` already logs `result=error`, counts the item as unwritten and fails the unit for each error of a write. `apply_refine` catches the error for one item, because a round writes each other item.
- **An issue with no Priority stays with its repository.** The next round drops the recorded part, and the intake row of the other repository places the issue, because an open issue with no Priority is its candidate.

## Rejected alternatives

- **A token with the two repositories in one request.** GitHub gives a token for the repositories of one installation, and the App has one installation for each owner (`installation_ids` in `src/devops_cli/config/settings.py`). A part for another owner would still fail.
- **No `token_repository` in the refine pod.** `_exchange` then sends no `repositories`, so the token covers each repository of the installation for the full run, and #2667 forbids that.
- **A check of the scope before the create, and no issue in another repository.** Each part of another repository would then keep its item on a person, and #8458 added these parts so that no person files them.
- **A record only after a failed write.** `apply_intake` raises on a rate limit (`GitHubRateLimitError`), and a pod that Kubernetes stops runs no handler, so an issue could still have no record.
- **Set the item Ready when the issue exists but a write of it failed.** The spec requires that the item keeps its section and Status until each part is filed, and the next round is short of no fact: it reads the record.
