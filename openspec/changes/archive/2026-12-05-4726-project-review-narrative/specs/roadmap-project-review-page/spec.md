## ADDED Requirements

### Requirement: Narrative structured output and validation
The project review narrative agent SHALL return a list of `Statement` items (`text`, `fact_ids`, `issue_refs`) using task `project_review` (`load_task_prompt`) and MUST reject replies whose text contains any digit (`0-9`), unknown `fact_ids`, or unknown `issue_refs`, retrying at most once via `ModelRetry`.

#### Scenario: Digits and unknown references trigger one retry then fallback
- **WHEN** the stub model returns statements holding a digit, an unknown `fact_id`, or an unknown `issue_ref`
- **THEN** validation rejects the reply, retries once, and after a second rejected reply falls back to data-only sentences with zero third calls and increments `devops_cli_project_review_narrative_total{result="fallback"}`

### Requirement: Code renders numbers and labels model paragraphs
Code SHALL inject verified numeric values from cited `Fact` records into the rendered narrative paragraphs and SHALL label each model-written paragraph with `model-written` and the model name.

#### Scenario: Cited fact number and model label appear in rendered output
- **WHEN** a valid `Statement` cites a fact holding `12` with digit-free `text`
- **THEN** the rendered paragraph includes `12` and `model-written` with the model name, and increments `devops_cli_project_review_narrative_total{result="model"}`

### Requirement: Narrative call budget, projection, and conditional incident draft
The narrative builder SHALL project inputs to headings and change titles when estimated size exceeds `context_window`, SHALL refuse calls with zero model requests when estimated cost exceeds `0.05` USD, SHALL keep model timeout strictly shorter than the job deadline, SHALL record gateway spend under stage `project_review`, and SHALL call the incident draft only when `data.sre.incident` is present.

#### Scenario: Large window projection, cost cap, spend stage, and incident gating
- **WHEN** tested over a window exceeding `context_window`, an estimate of `0.06` USD, a normal run with no incident, and a gateway call at `0.004` USD
- **THEN** large inputs contain headings/titles without commit bodies, `0.06` USD makes zero requests and falls back, normal runs make functional change and lead calls with no incident call, and accepted gateway calls record `stage="project_review"`

### Requirement: Golden narrative replay for v0.111.0..v0.112.1
A golden test SHALL verify deterministic narrative output against a recorded reply for `v0.111.0..v0.112.1`.

#### Scenario: Replay matches expected golden narrative
- **WHEN** the golden test replays the recorded `v0.111.0..v0.112.1` reply against its fixture `ReviewData`
- **THEN** the generated `ReviewNarrative` matches the recorded golden fixture output
