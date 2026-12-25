## ADDED Requirements

### Requirement: A watch-row stop logs the result line of the recorded role
When the watch row stops an item for an unowned draft, it SHALL write one `stopped` result line with `row=watch` and the pull request in `pull` for `stage` when the item records the pull request as its plan and not as `implement.pr`, and for `implement` with `step=pull_request` and `error=none` otherwise. It SHALL write no result line of the other job.

#### Scenario: A plan draft whose review fix rounds are used up
- **WHEN** the watch row stops an open plan draft whose reviews end with `ReviewNext.STOP` or `ReviewNext.GIVE_UP` after its review fix rounds are used up, and the item does not record the pull request as `implement.pr`
- **THEN** the round writes one `job=stage` `result=stopped` line with `row=watch`, `pull` set to the plan pull request and the failure class, and no `job=implement` result line for the item

#### Scenario: A delivery draft on the plan branch
- **WHEN** the watch row stops a delivery draft whose item records its pull request as `implement.pr`, including when the item also records that pull request as its plan
- **THEN** the round writes one `job=implement` `result=stopped` line with the failure class, `pull`, `row=watch`, `step=pull_request` and `error=none`, and no `job=stage` result line
