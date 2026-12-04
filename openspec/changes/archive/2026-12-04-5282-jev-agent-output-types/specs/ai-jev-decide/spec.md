## REMOVED Requirements

### Requirement: One model serves every request
**Reason**: Removed in favor of calling `build_agent` directly with typed Pydantic `output_type` models over `SystemOneModel`, removing `decide_with_jev`, `record_jev_spend`, and the shared `BlockingPortal`.

### Requirement: Errors reach the caller
**Reason**: Removed `decide_with_jev`; callers handle exceptions raised by `Agent.run_sync` and `Agent.run`.

### Requirement: The call settings win
**Reason**: Removed `decide_with_jev`; callers pass `model_settings` directly to `Agent.run_sync` or `Agent.run`.

## ADDED Requirements

### Requirement: Live Jev calls run through build_agent without portal glue
Live TypeSafe Jev calls SHALL construct an `Agent` with `build_agent(model, output_type=..., settings=...)` and run synchronously via `agent.run_sync(...)` or asynchronously via `await agent.run(...)`. `src/devops_cli/ai/jev.py` SHALL NOT import `BlockingPortal` or `start_blocking_portal` or expose `decide_with_jev`, `record_jev_spend`, `jev_portal`, or `reset_jev_portal`.

#### Scenario: The run usage reaches the spend hook
- **WHEN** a test runs one decision through `build_agent` with `JevFake` reporting 64 input tokens and 1 output token and a spend ledger
- **THEN** the run's `RunUsage` holds 64 input tokens and 1 output token, and the ledger holds one row for `typesafe/jev-1.14`

#### Scenario: Two sync runs reuse one model without a portal
- **WHEN** a test executes two `build_agent` sync runs against a loopback keep-alive server with the same `create_jev_model(settings)` instance
- **THEN** both runs succeed and reuse the thread loop without `BlockingPortal` or `RuntimeError`
