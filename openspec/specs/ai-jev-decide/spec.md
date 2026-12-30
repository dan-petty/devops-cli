# ai-jev-decide Specification

## Purpose
How a request goes to a TypeSafe Jev model: an `Agent` of `build_agent` runs with the model of `create_jev_model` in `src/devops_cli/ai/jev.py`. One model serves any number of requests.

## Requirements

### Requirement: Live Jev calls run through build_agent without portal glue
Live TypeSafe Jev calls SHALL construct an `Agent` with `build_agent(model, output_type=..., settings=...)` and run synchronously via `agent.run_sync(...)` or asynchronously via `await agent.run(...)`.

#### Scenario: The run usage reaches the spend hook
- **WHEN** a test runs one decision through `build_agent` with `JevFake` reporting 64 input tokens and 1 output token and a spend ledger
- **THEN** the run's `RunUsage` holds 64 input tokens and 1 output token, and the ledger holds one row for `typesafe/jev-1.14`

#### Scenario: Two sync runs reuse one model without a portal
- **WHEN** a test executes two `build_agent` sync runs against a loopback keep-alive server with the same `create_jev_model(settings)` instance
- **THEN** both runs succeed and reuse the thread loop without `BlockingPortal` or `RuntimeError`
