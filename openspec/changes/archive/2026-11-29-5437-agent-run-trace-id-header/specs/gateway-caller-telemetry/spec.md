## ADDED Requirements

### Requirement: Run context for each agent run
The shared agent-run helper SHALL set a run id in a context variable for one run and SHALL reset it when the run ends.

#### Scenario: Run context set and reset
- **WHEN** a test enters the agent-run context for job `stage`, item `5437` and attempt `1`, then exits
- **THEN** the context holds a non-empty run id inside the block and holds `None` after exiting

### Requirement: Trace header from the run context
`gateway_caller_headers` SHALL include `CONST_AI_GATEWAY_TRACE_HEADER` (`x-litellm-trace-id`) with the active run id when the context holds one, and SHALL omit it otherwise.

#### Scenario: Header mapping with and without a run id
- **WHEN** a test sets the run context to `refine-5437-1-0123abcd` and calls `gateway_caller_headers()`
- **THEN** `x-litellm-trace-id` equals `refine-5437-1-0123abcd`, and outside any context the key is absent

### Requirement: Same run id for each request of a run
Each gateway request in one agent run through `LLMClient` or `build_agent` SHALL carry the same `x-litellm-trace-id`, calls in another run SHALL carry another value, and calls outside a run SHALL send no trace header.

#### Scenario: LLMClient and build_agent across two runs and outside
- **WHEN** tests make gateway requests with `LLMClient` and `build_agent` inside two runs and outside any run
- **THEN** requests inside each run share one `x-litellm-trace-id` that differs between runs, and requests outside carry none

### Requirement: Run id form
The run id SHALL match `^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$`, SHALL have at most 64 characters, and SHALL hold no `@`.

#### Scenario: Run id from an email-like or long job name
- **WHEN** a test builds a run id for `refine@example.com`, item `5437`, and attempt `2`
- **THEN** the id matches `^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$`, fits 64 characters, and holds no `@`

### Requirement: Gateway README names the run id header
`k8s/README.md` SHALL name `x-litellm-trace-id` and its `<job>-<item>-<attempt>-<8 hex>` run id form in a gateway section.

#### Scenario: Docs check passes with gateway README section
- **WHEN** `uv run devops ci --only docs` validates `k8s/README.md`
- **THEN** the docs check passes with the gateway section present
