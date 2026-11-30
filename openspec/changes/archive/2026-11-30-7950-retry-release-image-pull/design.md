# Design

## Decisions

- Retry only the pull. The smoke checks and the scan run one time, so a real fault of the image still stops the release.
- Retry each failure of the pull, because the client gives no stable code for a network error. A lasting fault fails after 3 tries.

## Rejected alternatives

- A retry action: a new pinned dependency for one step.
- A run of the failed jobs by a person: the release waits until a person sees it.
