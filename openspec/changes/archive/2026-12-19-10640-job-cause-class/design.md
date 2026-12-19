# Design

## Decisions
- The values of `class` are the values of `FailureClass`, as the stage job counter reads them (#4559). `failed_class` in `roadmap/work_span.py` gives the class of an exception: `ci_infra` for an exception that is no `DevOpsCLIError`, as `_count_failure` reads it; `none` for a stop.
- The seed holds only the classes that `CLASS_BY_EXCEPTION` can give, so a row has 12 label sets.

## Rejected alternatives
- A second set of classes (`shared_state`, `other`): the project has one taxonomy, and `SharedStateUnavailableError` is `ci_infra` in it.
- A WARNING level for the retry log of the HTTP transport: it changes the output of each command, and the premise of an error count for a retried success is false.
