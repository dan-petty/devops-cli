# jev-limits Specification

## Purpose
The context window of the Jev decision model and the diff cap of the roadmap completeness check, both read from the model data of genai-prices rather than a fixed constant.

## Requirements

### Requirement: The window comes from the model data
`context_window` SHALL return the `context_window` that genai-prices gives for the model named by `CONST_AI_JEV_MODEL`, and SHALL return `CONST_AI_JEV_CONTEXT_WINDOW` only when the data names no window for that model.

#### Scenario: The pinned model
- **WHEN** a test calls `context_window()` for `typesafe/jev-1.14`
- **THEN** it returns 32000
