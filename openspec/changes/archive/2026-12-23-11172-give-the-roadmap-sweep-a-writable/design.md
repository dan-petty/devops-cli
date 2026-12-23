# Design

## Decisions
Mount the home folder as the Service does. The runtime mounts `/home/devops/.data` below it.

## Rejected alternatives
- **Set `XDG_CACHE_HOME` to a folder below `/tmp`.** Rejected: it helps only tools that read that variable. Other tools of the rows, such as `git` and `gh`, also use the home folder.
- **Mount the claim at `/home/devops`.** Rejected: the clones and the state move to a new path in the claim, and `review-data` reads the clones at the present path (`openspec/specs/review-data-refresh/spec.md`).
