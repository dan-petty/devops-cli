## ADDED Requirements

### Requirement: pr monitor counts failed reads with tenacity
`devops pr monitor` SHALL read the status of the pull request in a tenacity `Retrying` on `StopAfterDelay` and `stop_after_attempt`. A failed read SHALL print `MESSAGES.pr.monitor_read_failed` with its attempt number and the limit of 3, wait one poll interval on the clock seam, and read again. The third failed read in a row, or a failed read after the timeout, SHALL raise the last error. A good read SHALL start the count again.

#### Scenario: Two failed reads, then a good one
- **WHEN** the first two reads of the pull request fail with a server error and the third gives a merged pull request, with an interval of 60 s
- **THEN** the monitor prints "1 of 3" and "2 of 3", records two waits of 60 s and exits 0

#### Scenario: Three failed reads in a row
- **WHEN** each read of the pull request fails with a server error
- **THEN** the monitor makes 3 reads, records two waits of 60 s and exits with the last error

#### Scenario: A read fails at the deadline
- **WHEN** a read fails after the timeout of the monitor has passed
- **THEN** the monitor raises the error at once and prints no warning before it
