## MODIFIED Requirements

### Requirement: Per-row root span with a link to the round

The Service SHALL run each due roadmap row inside a span named `service.row <name>`, setting the VCS attributes of its repository (`repository-names`), `service.row`, and `service.result` without recording prompt or tool content. The span SHALL be the root of a trace of its own, with one span link to the round span, so the trace of the round holds no row span and no span of a child process.

#### Scenario: a round with two rows

- **WHEN** `run_due_jobs` executes two due rows inside a round span over `FakeCollector`
- **THEN** two spans named `service.row <name>` are exported with no `parent_span_id`, each with a trace id that differs from the trace id of the round span and from the trace id of the other row, one link to the round span, and attributes `vcs.repository.name`, `service.row`, and `service.result`
- **AND** the trace of the round span holds no `service.row <name>` span and no `subprocess.<bin>` span

### Requirement: Each refine item starts its own trace

The refine row SHALL run each item in a span named `service.item refine`, with the VCS attributes, `service.row`, `service.item` (the issue number) and `service.result`. The span SHALL be the root of a trace of its own, with one span link to the `service.row refine` span.

#### Scenario: a refine row with three items

- **WHEN** the refine adapter refines three items inside the `service.row refine` span of `_row_span` over `FakeCollector`
- **THEN** three spans named `service.item refine` are exported, one for each item in the order of the round, each with no `parent_span_id`, a trace id of its own that differs from the trace id of the row span, one link to the row span, and `service.result` `success`

### Requirement: Each alternatives item starts its own trace

The alternatives row SHALL run each selected item in a span named `service.item alternatives`, with the VCS attributes, `service.row`, `service.item` (the issue number) and `service.result`. The span SHALL be the root of a trace of its own, with one span link to the `service.row alternatives` span. A check of the command line SHALL start no `service.item alternatives` span, so the trace of the command holds the work of each item, except the steps of an investigation (`library-spans`).

#### Scenario: an alternatives row with two items

- **WHEN** the alternatives adapter checks two items inside the `service.row alternatives` span of `_row_span` over `FakeCollector`
- **THEN** two spans named `service.item alternatives` are exported, one for each item in the order of the round, each with no `parent_span_id`, a trace id of its own that differs from the trace id of the row span and from the trace id of the other item, one link to the row span, and `service.result` `success`
- **AND** the trace of the row span holds no `service.item alternatives` span

#### Scenario: a check of the command line

- **WHEN** `plan_alternatives` checks two items with no `item_traces` inside a `cli.alternatives` span over `FakeCollector`
- **THEN** no `service.*` span is exported, and each exported span has the trace id of the `cli.alternatives` span or is in an `agent_step` trace that links to it
