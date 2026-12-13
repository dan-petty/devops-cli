## ADDED Requirements

### Requirement: Each alternatives item starts its own trace

The alternatives row SHALL run each selected item in a span named `service.item alternatives`, with `service.repo`, `service.row`, `service.item` (the issue number) and `service.result`. The span SHALL be the root of a trace of its own, with one span link to the `service.row alternatives` span. A check of the command line SHALL start no `service.item alternatives` span, so the trace of the command holds the work of each item.

#### Scenario: an alternatives row with two items

- **WHEN** the alternatives adapter checks two items inside the `service.row alternatives` span of `_row_span` over `FakeCollector`
- **THEN** two spans named `service.item alternatives` are exported, one for each item in the order of the round, each with no `parent_span_id`, a trace id of its own that differs from the trace id of the row span and from the trace id of the other item, one link to the row span, and `service.result` `success`
- **AND** the trace of the row span holds no `service.item alternatives` span

#### Scenario: a check of the command line

- **WHEN** `plan_alternatives` checks two items with no `item_traces` inside a `cli.alternatives` span over `FakeCollector`
- **THEN** no `service.*` span is exported, and each exported span has the trace id of the `cli.alternatives` span

### Requirement: An alternatives item span holds the result of its item

An item whose check failed SHALL end its `service.item alternatives` span with `service.result="error"`, the status `STATUS_CODE_ERROR` and the class of the failure as the status description. An item whose check is done SHALL end its span with `service.result="success"` and the status `STATUS_CODE_OK`.

#### Scenario: an alternatives item whose check failed

- **WHEN** the alternatives adapter checks two items inside the `service.row alternatives` span over `FakeCollector`, and the check of the first item fails
- **THEN** the `service.item alternatives` span of the first item has `service.result` `error` and `STATUS_CODE_ERROR`, and the span of the second item has `service.result` `success` and `STATUS_CODE_OK`

## MODIFIED Requirements

### Requirement: Row span parent of model requests

The `service.row <name>` span SHALL remain the active OpenTelemetry span while `row.runner` executes, except in the `service.item refine` span of a refine item and in the `service.item alternatives` span of an alternatives item, so child model request spans inherit the row span or the item span as their parent.

#### Scenario: a refine row with a model request

- **WHEN** a `refine` row executes an `LLMClient` request over `FakeCollector`
- **THEN** the exported model request span carrying `gen_ai.usage.input_tokens` has the `service.row refine` span as its `parent_span_id`
