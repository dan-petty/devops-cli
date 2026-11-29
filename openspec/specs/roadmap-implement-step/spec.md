# roadmap-implement-step Specification

## Purpose

Record step start markers, closed file-tool path classes with per-run keyed digests, closed limit classes on limit stops, and first-request input token counts during roadmap implement runs.

## Requirements

### Requirement: Step start line
The runner SHALL log `step start group=<n>` once when each implement step begins, with no prompt, path, or tool content.

#### Scenario: Two task groups execute
- **WHEN** an implement run executes two task groups
- **THEN** two `step start group=<n>` lines are logged containing only the group numbers

### Requirement: Closed path class and keyed digest on file tools
Each `read_file`, `grep`, `list_files`, and `edit_file` log line in implement SHALL include one path class (`named file`, `test file`, `rule document`, `change folder`, or `other`) and a 16-hex-char HMAC-SHA256 digest keyed with a per-run random 32-byte key that is never stored or logged.

#### Scenario: Path classes and distinct per-run digests
- **WHEN** paths across all five classes are logged and two separate `ToolCallLog` runs read the same path
- **THEN** the five classes match `named file`, `test file`, `rule document`, `change folder`, and `other`, digests differ across runs, and neither path nor key appears in the log

### Requirement: Closed stop limit class on limit_reached
`implement_limits.py` SHALL map limit stops strictly to `refusals`, `turns`, `input`, or `time` (raising on unknown reasons), and the runner SHALL log `limit_reached limit_class=<class>` with no prompt or tool content.

#### Scenario: Four limit classes
- **WHEN** a runner hits a refusal limit, turn limit, input token budget, or time budget
- **THEN** the logged `limit_reached` line contains `limit_class=refusals`, `turns`, `input`, or `time` respectively with no content leak

### Requirement: First request input count on step outcomes
`StepOutcome` SHALL record `first_request_input_tokens` from the first model response as `input_tokens + cache_read_tokens + cache_write_tokens`.

#### Scenario: Step first response with cache tokens
- **WHEN** the first reply in a step reports `input_tokens=100`, `cache_read_tokens=40`, and `cache_write_tokens=10`
- **THEN** `outcome.first_request_input_tokens` equals `150`
