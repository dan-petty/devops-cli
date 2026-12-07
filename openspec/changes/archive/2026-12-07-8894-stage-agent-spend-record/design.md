# Design

## Decisions
- Expose `_spend_capability` as public `spend_capability` in `src/devops_cli/ai/client/factory.py` so `stage_agent.py` reuses the exact pricing, OTLP answer counter, and duration hooks shared with `build_agent`.
- Pass `request_type="agent_run"` and `stage="stage"` (default parameter `stage: str = "stage"` on `build_stage_agent` if callers need to read it, keeping existing callers unchanged) matching `record_run_spend(..., stage=self.row)` in `agent.py` and `AITasksConfig.model_fields` (`resolve_spend_stage("stage") == "stage"`).
- Place `spend_capability("agent_run", "stage")` inside `build_stage_agent` capabilities so every completed `ModelRequest` writes a ledger record even if a subsequent step or request raises.

## Rejected alternatives
- Calling `record_run_spend` after `agent.run_sync`: requires unwinding `capture_run_messages` on exceptions and duplicates spend-hook logic.
- Duplicating a local spend hook in `stage_agent.py`: risks pricing and metric label drift between stage and implement agents.
