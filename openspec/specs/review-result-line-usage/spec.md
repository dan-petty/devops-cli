# review-result-line-usage Specification

## Purpose

The result line of the job `review` records the request size, the model and the route of its model call.

## Requirements

### Requirement: The review line records the model call
The result line of the job `review` SHALL hold `input_tokens_max`, `model` and `route` when its verdict came from a model call that recorded them, and SHALL hold none of them otherwise.

#### Scenario: The call recorded its usage
- **WHEN** the judge of a review records a call with 4096 input tokens, the model `local/qwen3.8:27b` and the route `local`
- **THEN** the result line holds `input_tokens_max=4096`, `model=local/qwen3.8:27b` and `route=local`

#### Scenario: No call recorded usage
- **WHEN** the judge records no call
- **THEN** the result line holds none of the three keys
