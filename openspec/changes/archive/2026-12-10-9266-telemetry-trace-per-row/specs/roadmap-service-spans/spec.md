## RENAMED Requirements

- FROM: `### Requirement: Per-row child span`
- TO: `### Requirement: Per-row root span with a link to the round`

## MODIFIED Requirements

### Requirement: Per-row root span with a link to the round

The Service SHALL run each due roadmap row inside a span named `service.row <name>`, setting `service.repo`, `service.row`, and `service.result` without recording prompt or tool content. The span SHALL be the root of a trace of its own, with one span link to the round span, so the trace of the round holds no row span and no span of a child process.

#### Scenario: a round with two rows

- **WHEN** `run_due_jobs` executes two due rows inside a round span over `FakeCollector`
- **THEN** two spans named `service.row <name>` are exported with no `parent_span_id`, each with a trace id that differs from the trace id of the round span and from the trace id of the other row, one link to the round span, and attributes `service.repo`, `service.row`, and `service.result`
- **AND** the trace of the round span holds no `service.row <name>` span and no `subprocess.<bin>` span

### Requirement: Row span parent of model requests

The `service.row <name>` span SHALL remain the active OpenTelemetry span while `row.runner` executes, except in the `service.item refine` span of a refine item, so child model request spans inherit the row span or the item span as their parent.

#### Scenario: a refine row with a model request

- **WHEN** a `refine` row executes an `LLMClient` request over `FakeCollector`
- **THEN** the exported model request span carrying `gen_ai.usage.input_tokens` has the `service.row refine` span as its `parent_span_id`

## ADDED Requirements

### Requirement: Each refine item starts its own trace

The refine row SHALL run each item in a span named `service.item refine`, with `service.repo`, `service.row`, `service.item` (the issue number) and `service.result`. The span SHALL be the root of a trace of its own, with one span link to the `service.row refine` span.

#### Scenario: a refine row with three items

- **WHEN** the refine adapter refines three items inside the `service.row refine` span of `_row_span` over `FakeCollector`
- **THEN** three spans named `service.item refine` are exported, one for each item in the order of the round, each with no `parent_span_id`, a trace id of its own that differs from the trace id of the row span, one link to the row span, and `service.result` `success`

### Requirement: A refine item span holds the result of its item

An item whose model call or write fails SHALL end its `service.item refine` span with `service.result="error"` and `STATUS_CODE_ERROR`. An item that is done SHALL end its span with `service.result="success"`.

#### Scenario: a refine item whose write fails

- **WHEN** the refine adapter refines three items inside the `service.row refine` span over `FakeCollector`, and the write of the second item fails
- **THEN** the `service.item refine` span of the second item has `service.result` `error` and `STATUS_CODE_ERROR`, and the spans of the other items have `service.result` `success` and `STATUS_CODE_OK`

### Requirement: A refine of the command line starts no item trace

A refine of the command line SHALL start no `service.item refine` span, so the trace of the command holds the work of each item.

#### Scenario: a refine of the command line

- **WHEN** `plan_refine` refines three items with no `item_traces` inside a `cli.refine` span over `FakeCollector`
- **THEN** no `service.*` span is exported, and each exported span has the trace id of the `cli.refine` span
