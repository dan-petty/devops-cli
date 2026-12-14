# Design

## Decisions

- Run the `openspec` on PATH for a review. The reviewed repository is a tree that devops-cli does not own, so no program of it runs in the review.
- Keep `isolated_openspec(root)` for the commands that run in a checkout of the person or of devops-cli (`devops openspec`, the scaffold). There the installed program of the checkout is the version that the project pins.

## Rejected alternatives

- Call `deny_environment_reads()` in the review processes and keep the program of the clone: a program of the clone still runs with the network and the files of the pod.
- Run the program of the clone in the review sandbox: the step needs no program of the clone, so a sandbox adds cost and no value.
