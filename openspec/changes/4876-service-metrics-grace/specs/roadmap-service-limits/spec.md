## MODIFIED Requirements

### Requirement: A stop of the Service drains in two bounded phases
The rounds in flight SHALL get `CONST_SERVICE_STOP_DRAIN_SECONDS` to end. Then the request budget SHALL refuse every GitHub request with the stop error, also one the window has room for, and the rounds still in flight SHALL get `CONST_SERVICE_STOP_CUT_SECONDS` to end. The grace period of the Service pod SHALL be `CONST_SERVICE_STOP_GRACE_SECONDS`, more than the sum of the two waits and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS`.

#### Scenario: A cut budget
- **WHEN** the budget is cut and its window has room
- **THEN** a request fails with the stop error

#### Scenario: A round past the drain wait
- **WHEN** a round still runs at the end of the drain wait and sends a GitHub request
- **THEN** the request fails with the stop error, the round counts as `stopped`, and the Service logs that the drain wait is over

#### Scenario: The grace period covers the waits
- **WHEN** a test reads `CONST_SERVICE_STOP_GRACE_SECONDS`
- **THEN** it is more than `CONST_SERVICE_STOP_DRAIN_SECONDS`, `CONST_SERVICE_STOP_CUT_SECONDS` and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` together

#### Scenario: The grace period of the pod
- **WHEN** a person runs `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.terminationGracePeriodSeconds}'`
- **THEN** it prints the value of `CONST_SERVICE_STOP_GRACE_SECONDS`
