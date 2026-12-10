## ADDED Requirements

### Requirement: A model call of the Service records its wait for a slot
Each model call that asks for a model call slot of the roadmap Service SHALL record one `ai.llm.model_call_slot` span with the attributes `llm.model_call.tier`, `llm.model_call.slots` and `llm.model_call.slot_wait_seconds`, and SHALL send one observation of the histogram `devops_cli_ai_model_call_slot_wait_seconds`, in seconds, with the label `tier` set to `local` or `hosted` and the label `outcome` set to `ok` when it holds a slot or `timeout` when the slot timeout passes with no slot.

#### Scenario: A wait that takes the slot records outcome ok
- **WHEN** a test holds the local slot, starts `chat_structured` with a pydantic-ai test model and a `local/` model name, and frees the slot while the call waits
- **THEN** the call sends one observation of the histogram with `tier` `local`, `outcome` `ok` and a wait above 0 s

#### Scenario: A wait past the timeout fails the call
- **WHEN** a test sets the slot timeout to 0.01 s, holds the local slot, and starts `chat_structured` with a pydantic-ai test model and a `local/` model name
- **THEN** the call raises `AIClientError`, sends one observation of the histogram with `tier` `local` and `outcome` `timeout`, and makes no `chat` span

### Requirement: The gauge of waiting model calls follows each wait for a slot
The gauge `devops_cli_ai_model_call_slot_waiting`, with the label `tier`, SHALL hold the count of model calls of the roadmap Service that wait for a slot of that tier. A call SHALL add one to the count when its wait starts and SHALL take one from it when it holds a slot or when its wait times out.

#### Scenario: The gauge follows one waiting call
- **WHEN** a test holds the local slot, starts `chat_structured` with a pydantic-ai test model and a `local/` model name, reads the gauge while the call waits, and frees the slot
- **THEN** the gauge reads 1 while the call waits and 0 after the call takes the slot
