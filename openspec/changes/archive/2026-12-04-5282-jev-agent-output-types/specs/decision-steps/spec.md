## MODIFIED Requirements

### Requirement: Decision requests use one event loop and a time limit
`decide_all` SHALL send requests via `build_agent(...).run_sync(...)` with an output model holding one bounded float field (`Field(ge=0, le=1)`) per closed question, and SHALL NOT use `asyncio.run` or `BlockingPortal`. `adecide_all` SHALL await `build_agent(...).run(...)` for async callers. Both SHALL raise `TimeoutError` past `timeout` seconds.

#### Scenario: A shared model serves every request on one loop
- **WHEN** `decide_all` sends three requests with one model over `JevFake`
- **THEN** The endpoint records the same thread event loop for the three requests

#### Scenario: A request that is never answered
- **WHEN** `JevFake` holds a request open and `decide_all` runs with a timeout of 0.01 seconds
- **THEN** `decide_all` raises `TimeoutError`

#### Scenario: A call from a thread with a running loop
- **WHEN** `adecide_all` awaits requests inside a coroutine that `asyncio.run` runs with `JevFake`
- **THEN** It returns the responses in order and raises no `RuntimeError`

#### Scenario: Raw probabilities feed band_of
- **WHEN** `JevFake` answers 0.9 to a flag question and 0.1 to other questions
- **THEN** `probabilities_of` holds those raw probabilities and `band_of` returns the matching band for fitted cuts
