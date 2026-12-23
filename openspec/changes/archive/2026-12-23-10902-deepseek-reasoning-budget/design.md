# Design

## Decisions
Set `reasoning_effort: medium` on each individual DeepSeek task rather than on `ai.reasoning_effort`. That keeps the `local/qwen3.8:27b` tasks (`alternatives`, `intake`) unchanged during their active trial.

## Rejected alternatives
Setting `ai.reasoning_effort: medium` globally would also send `reasoning_effort` to `local/qwen3.8:27b` tasks, changing the trial inputs.
