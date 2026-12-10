## MODIFIED Requirements

### Requirement: The Service limits its model calls to a configured count in flight
The Service SHALL keep one pool of model call slots for each model tier: the local tier, whose model names `is_local_tier` accepts, with the slots of `service.model_call_concurrency`, default 1, and the hosted tier, every other model, with the slots of `service.model_call_concurrency_hosted`, default 4. A lane that cannot take a slot SHALL wait in the Service's process, where no stall timer runs. The Service SHALL set the limits from its settings at start.

#### Scenario: Two lanes send a model call at the same time
- **WHEN** the Service has a limit of 1 for the tier of the calls, two lanes each send a slow model call at the same time, and each call holds its slot while it sends
- **THEN** at most one call is in flight at once, and both calls finish

#### Scenario: A lane waits for a held slot
- **WHEN** the Service has a limit of 1 for the local tier, one call holds the local slot, and a lane sends a local-tier model call
- **THEN** the lane waits in the process and sends its call once the other call releases the slot

#### Scenario: The limit is raised
- **WHEN** the Service has a limit of 2 for the local tier, four lanes each send a slow local-tier model call at the same time, and each call holds its slot while it sends
- **THEN** at most two calls are in flight at once, and all four calls finish

#### Scenario: A local call does not wait behind a hosted call
- **WHEN** the Service has a limit of 1 for each tier, a hosted-tier call holds the hosted slot, a call with a model name that starts with `local/` starts, and a second such call starts while the first holds the local slot
- **THEN** the first local call takes its slot with no wait, and the second local call waits until the first ends

## ADDED Requirements

### Requirement: A wait for a model call slot has a timeout
A lane SHALL wait for a model call slot of the Service at most `service.model_call_slot_timeout_seconds`, default 1800. A call that has no slot when the timeout passes SHALL fail with an `AIClientError` that names the tier and its count of slots.

#### Scenario: The Service installs the hosted limit and the timeout
- **WHEN** the Service starts with `service.model_call_concurrency_hosted` 1 and `service.model_call_slot_timeout_seconds` 0.01, one hosted-tier call holds the hosted slot, a local-tier call starts, and a second hosted-tier call starts
- **THEN** the local-tier call takes its slot, and the second hosted-tier call fails with an `AIClientError` that names the slots of the hosted tier

### Requirement: A structured call takes its slot before its model run
`chat_structured` SHALL take the model call slot of its tier before the pydantic-ai run starts and SHALL hold it until the run ends, so the `invoke_agent` and `chat` spans of the run do not include the wait for the slot.

#### Scenario: The chat span starts after the slot is free
- **WHEN** a test sets the local limit to 1, holds the local slot in one thread, starts `chat_structured` with a pydantic-ai test model and a `local/` model name in a second thread, and frees the slot while the call waits
- **THEN** the `chat` span of the call starts after the slot is free, and the `ai.llm.model_call_slot` span of the call is a child of its `ai.client.chat_structured` span and ends before the `chat` span starts
