## MODIFIED Requirements

### Requirement: Row span parent of model requests

The `service.row <name>` span SHALL remain the active OpenTelemetry span while `row.runner` executes, except in the `service.item refine` span of a refine item and in the `service.item alternatives` span of an alternatives item, so child model request spans inherit the row span or the item span as their parent. The model requests of an agent with a tool loop go in linked traces of their own (`library-spans`).

#### Scenario: a refine row with a model request

- **WHEN** a `refine` row executes an `LLMClient` request over `FakeCollector`
- **THEN** the exported model request span carrying `gen_ai.usage.input_tokens` has the `service.row refine` span as its `parent_span_id`
