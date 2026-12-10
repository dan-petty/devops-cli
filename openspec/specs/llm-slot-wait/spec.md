# llm-slot-wait Specification

## Purpose
The wait of an LLM call for a slot in the process. A call to Ollama waits for a slot on one of its nodes, queued by priority. The wait is a histogram by priority and outcome, and a dashboard panel charts it, so a call that queued in the process is told apart from a slow reply.

## Requirements

### Requirement: A call to Ollama observes its wait for a slot by priority and outcome
Each call that asks for an Ollama slot SHALL send one observation of the histogram `devops_cli_ai_ollama_slot_wait_seconds`, in seconds, with the label `priority` set to the priority that the call waited with and the label `outcome` set to `ok` when it holds a slot or `timeout` when its deadline passes with no slot.

#### Scenario: A call finds a free slot
- **WHEN** a `high` call asks for a slot on a node with a free slot
- **THEN** one observation is sent with `priority` `high` and `outcome` `ok`

#### Scenario: A call waits for a held slot
- **WHEN** a `normal` call asks for the one slot of a node that another call holds
- **AND** the other call releases the slot while the `normal` call waits
- **THEN** the `normal` call sends one observation with `priority` `normal` and `outcome` `ok`, and a wait above 0 s

#### Scenario: An as-available call finds no free slot
- **WHEN** an `as_available` call asks for the one slot of a node that another call holds
- **THEN** the call fails with an `AIClientError`
- **AND** one observation is sent with `priority` `as_available` and `outcome` `timeout`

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
