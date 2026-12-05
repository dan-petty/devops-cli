# roadmap-intake-jev Specification Delta

## ADDED Requirements

### Requirement: The intake shadow text names the Jev pass-through
`docs/roadmap/intake.md` SHALL state that in mode `shadow` the title and issue go to OpenRouter through the Jev pass-through `/v1/systemone`, also when `ai.tasks.intake` runs on a local model, and that the pass-through cannot set `data_collection`.

#### Scenario: The docs check and the intake text test pass
- **WHEN** `uv run devops docs check` runs and the docs test reads `docs/roadmap/intake.md`
- **THEN** it exits 0, and the test asserts that the shadow text names OpenRouter, `/v1/systemone`, `ai.tasks.intake`, and that the pass-through cannot set `data_collection`
