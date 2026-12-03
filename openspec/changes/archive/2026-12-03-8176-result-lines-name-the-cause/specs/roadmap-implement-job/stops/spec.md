## ADDED Requirements

### Requirement: The Service counts a failed Job with no result that it does not stop
When a round reports a Job that has the condition Failed and left no `implement.result` on an item that the round does not stop, such as an item that closed during the run, the Service SHALL add 1 to `devops_cli_service_implement_failures_total` with the class of the end of the Job and the `repo` of the round. It SHALL record no stop and write no comment.

#### Scenario: A failed Job of a closed item
- **WHEN** a round of `example/app` reports a Job that failed with no result, its item is closed, and its log holds "Cannot allocate memory"
- **THEN** the counter for `oom` and `example/app` grows by 1, the record of the item holds no `implement.stopped`, the item gets no comment, and a second round adds nothing
