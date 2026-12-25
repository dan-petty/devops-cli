## ADDED Requirements

### Requirement: A block that SIGTERM stops ends as a kill
After SIGTERM came in a block of `sigterm_raises`, the block SHALL end with `AttemptKilled`, also when code in the block changed that exception into another `Exception` or caught it. `raise_if_killed` SHALL raise `AttemptKilled` when SIGTERM came in the block that runs, and SHALL do nothing before and after that block.

#### Scenario: A serializer changes the exception
- **WHEN** SIGTERM comes while pydantic-core runs a serializer in the block, and the block ends with `PydanticSerializationError`
- **THEN** `AttemptKilled` leaves the block with the exit status 143, its cause is that error, and the handler before the block is back

#### Scenario: The block catches the exception
- **WHEN** code in the block catches `AttemptKilled` and goes on
- **THEN** `raise_if_killed` raises `AttemptKilled` in the block, the block ends with `AttemptKilled`, and `raise_if_killed` does nothing after it

#### Scenario: The agent phase of a stage Job
- **WHEN** SIGTERM comes in a serializer while the stage agent runs and its time budget is not spent
- **THEN** the phase ends with a kill of class `evicted` and the exit status 75, and writes no outcome
