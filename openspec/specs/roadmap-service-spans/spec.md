# roadmap-service-spans Specification

## Purpose

Emit one OpenTelemetry trace for each row of a Service round (`service.row <name>`) and for each item of a row that works on many items, the refine row (`service.item refine`) and the alternatives row (`service.item alternatives`), each root span linked to the span that started it, and tag runner Job root spans with `service.row` so slow rounds can be attributed by roadmap row. The steps of an investigation are in linked traces of their own (`library-spans`), and their link leads to the row or the item.

## Requirements

### Requirement: Per-row root span with a link to the round

The Service SHALL run each due roadmap row inside a span named `service.row <name>`, setting `service.repo`, `service.row`, and `service.result` without recording prompt or tool content. The span SHALL be the root of a trace of its own, with one span link to the round span, so the trace of the round holds no row span and no span of a child process.

#### Scenario: a round with two rows

- **WHEN** `run_due_jobs` executes two due rows inside a round span over `FakeCollector`
- **THEN** two spans named `service.row <name>` are exported with no `parent_span_id`, each with a trace id that differs from the trace id of the round span and from the trace id of the other row, one link to the round span, and attributes `service.repo`, `service.row`, and `service.result`
- **AND** the trace of the round span holds no `service.row <name>` span and no `subprocess.<bin>` span

### Requirement: Error status on a failed row

A row whose runner raises an exception SHALL set `STATUS_CODE_ERROR` and `service.result="error"` on its `service.row <name>` span. A row that ends because the Service stops SHALL end its span with `service.result="stopped"`, a status that is not `STATUS_CODE_ERROR` and no `error` or `otel.status_code` attribute, and `run_due_jobs` SHALL raise the stop after the span ends.

#### Scenario: a failed row

- **WHEN** a due row runner raises an exception over `FakeCollector`
- **THEN** the exported `service.row <name>` span has `status_code == "STATUS_CODE_ERROR"` and `service.result == "error"`

#### Scenario: a stopped row

- **WHEN** the intake row runner raises `stop_before("the intake")` in `run_due_jobs` over `FakeCollector`
- **THEN** the exported `service.row intake` span has a status code that is not `STATUS_CODE_ERROR`, `service.result == "stopped"`, and no `error` or `otel.status_code` attribute
- **AND** `run_due_jobs` raises a `RoadmapRunError` for which `ended_by_stop` is true

### Requirement: Row span parent of model requests

The `service.row <name>` span SHALL remain the active OpenTelemetry span while `row.runner` executes, except in the `service.item refine` span of a refine item and in the `service.item alternatives` span of an alternatives item, so child model request spans inherit the row span or the item span as their parent. The model requests of an agent with a tool loop go in linked traces of their own (`library-spans`).

#### Scenario: a refine row with a model request

- **WHEN** a `refine` row executes an `LLMClient` request over `FakeCollector`
- **THEN** the exported model request span carrying `gen_ai.usage.input_tokens` has the `service.row refine` span as its `parent_span_id`

### Requirement: Runner Job root span carries the row

Runner Job CLI entry points for `implement`, `fix_checks`, and `stage` SHALL set `service.row` on their root trace span.

#### Scenario: an implement runner Job and a fix-checks Job

- **WHEN** `cli("roadmap", "implement", ...)` and `cli("roadmap", "step", "fix-checks", ...)` execute over `FakeCollector`
- **THEN** each root span (`parent_span_id is None`) has attribute `service.row` set to `"implement"` and `"fix_checks"` respectively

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

A refine of the command line SHALL start no `service.item refine` span, so the trace of the command holds the work of each item, except the steps of an investigation (`library-spans`).

#### Scenario: a refine of the command line

- **WHEN** `plan_refine` refines three items with no `item_traces` inside a `cli.refine` span over `FakeCollector`
- **THEN** no `service.*` span is exported, and each exported span has the trace id of the `cli.refine` span or is in an `agent_step` trace that links to it

### Requirement: Each alternatives item starts its own trace

The alternatives row SHALL run each selected item in a span named `service.item alternatives`, with `service.repo`, `service.row`, `service.item` (the issue number) and `service.result`. The span SHALL be the root of a trace of its own, with one span link to the `service.row alternatives` span. A check of the command line SHALL start no `service.item alternatives` span, so the trace of the command holds the work of each item, except the steps of an investigation (`library-spans`).

#### Scenario: an alternatives row with two items

- **WHEN** the alternatives adapter checks two items inside the `service.row alternatives` span of `_row_span` over `FakeCollector`
- **THEN** two spans named `service.item alternatives` are exported, one for each item in the order of the round, each with no `parent_span_id`, a trace id of its own that differs from the trace id of the row span and from the trace id of the other item, one link to the row span, and `service.result` `success`
- **AND** the trace of the row span holds no `service.item alternatives` span

#### Scenario: a check of the command line

- **WHEN** `plan_alternatives` checks two items with no `item_traces` inside a `cli.alternatives` span over `FakeCollector`
- **THEN** no `service.*` span is exported, and each exported span has the trace id of the `cli.alternatives` span or is in an `agent_step` trace that links to it

### Requirement: An alternatives item span holds the result of its item

An item whose check failed SHALL end its `service.item alternatives` span with `service.result="error"`, the status `STATUS_CODE_ERROR` and the class of the failure as the status description. An item whose check is done SHALL end its span with `service.result="success"` and the status `STATUS_CODE_OK`.

#### Scenario: an alternatives item whose check failed

- **WHEN** the alternatives adapter checks two items inside the `service.row alternatives` span over `FakeCollector`, and the check of the first item fails
- **THEN** the `service.item alternatives` span of the first item has `service.result` `error` and `STATUS_CODE_ERROR`, and the span of the second item has `service.result` `success` and `STATUS_CODE_OK`

### Requirement: Lane round steps emit child spans and histogram seconds
A lane round SHALL wrap `changes`, `newest_issue`, `comment_stamps`, and `idle_check` in child spans `service.step <step>` under `service.job` and emit `devops_cli_roadmap_step_seconds` with `row="round"` and `lane`. `IncrementalListing.read` SHALL open `roadmap.listing read` with `repository`, `mode`, `issue_count`, and `lock_wait_seconds` and emit `listing` under `row="round"` outside a row and the row name inside a row.

#### Scenario: Intake round exports step spans and listing reuse
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_service_idle.py` runs an intake-lane round with an incremental listing over `FakeCollector`
- **THEN** all four `service.step *` child spans nest under `service.job`, `roadmap.listing read` carries its four attributes, `devops_cli_roadmap_step_seconds` carries `lane="intake"`, and `open_items` sends no `state=open` request
