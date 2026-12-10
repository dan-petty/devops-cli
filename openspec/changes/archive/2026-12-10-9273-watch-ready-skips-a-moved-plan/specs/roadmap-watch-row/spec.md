## ADDED Requirements

### Requirement: The watch row skips a plan pull that moved or closed before the mark
Before it judges a plan draft, the watch row SHALL read the fresh status of the pull request once, compare it with the head of the round read, and give it to `read_ready_draft`. When the pull request is not an open draft, or its head is not the head of the round read, the row SHALL log the skip at INFO, send no `gh pr ready`, keep no `ready_head` for it, and go on with the next pull request of the round.

#### Scenario: A plan draft whose head moved before the mark
- **WHEN** the round read gives a green bot plan draft at head A with a ready verdict, the fresh status gives head B, and a second pull request follows in the same read
- **THEN** `watch_round` raises no error, runs no `gh pr ready` for the first pull request, marks the second pull request ready and runs `run_fix_checks_round`

#### Scenario: A plan draft that merged before the mark
- **WHEN** the round read gives a green bot plan draft at head A with a ready verdict, and the fresh status gives `state: closed`, `merged: true`, `draft: false` and head A
- **THEN** `watch_round` raises no error, runs no `gh pr ready` for the first pull request, marks the second pull request ready and runs `run_fix_checks_round`

### Requirement: The watch row sends only a plan draft to its ready path
The watch row SHALL send a plan pull request to its ready path only when the round read gives a draft, as it does for a delivery.

#### Scenario: A plan pull that is already ready
- **WHEN** the round read gives a green bot plan pull request with `isDraft: false` and a ready verdict
- **THEN** the row reads no draft for it and runs no `gh pr ready`

### Requirement: A moved head stops only the mark of its pull request
`_check_head` SHALL raise `HeadMovedError` on a moved head. The ready path and the draft path of the watch row SHALL catch `HeadMovedError`, log the skip at INFO, and go on with the next pull request. `mark_ready`, `mark_draft` and `devops roadmap step ready` SHALL still raise on a moved head.

#### Scenario: A ready bot pull request whose head moved before the draft mark
- **WHEN** the round read gives a ready bot pull request with a failed required check at head A, the head check gives head B, and a second such pull request follows
- **THEN** `watch_round` raises no error, runs no `gh pr ready --undo` for the first pull request and adds no cycle, makes the second pull request a draft and runs `run_fix_checks_round`

#### Scenario: A plan draft whose head moved at the ready mark
- **WHEN** the fresh status of a green plan draft gives the head of the round read, and the head check of `mark_ready` gives a new head
- **THEN** `watch_round` runs no `gh pr ready` for that plan draft, records no `stage.ready`, and goes on with the next pull request and `run_fix_checks_round`

#### Scenario: A moved head in another caller
- **WHEN** `mark_draft` or `devops roadmap step ready` runs with an expected head that is not the remote head
- **THEN** it raises `HeadMovedError`, which is a `RoadmapImplementError`
