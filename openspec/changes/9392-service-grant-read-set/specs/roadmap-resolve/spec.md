## ADDED Requirements

### Requirement: A spent cap stops the run before the next repository
One cap SHALL bound the spend of all the repositories of a run. When the cap has no room for the next model call after a repository, and the run has more items to take and another repository, the run SHALL stop before the next repository. It SHALL list no item and clone nothing there, and the plan SHALL name the stop `spend_cap`.

#### Scenario: The answer of the first repository spends the cap
- **WHEN** `devops roadmap resolve --plan --limit 3` runs with three repositories in `service.repos`, one eligible item in each, a fake clone, and an answer that spends the cap of 0.10 USD in the first repository
- **THEN** the run answers one item, opens the store of the first repository only, clones the first repository only, and prints `The run stopped before its last item: spend_cap.`
