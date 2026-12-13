# Design

## Decisions

- Add the rule as a second item of the `design` list in `openspec/config.yaml`, after the rule for rejected alternatives. `openspec instructions design` prints each item of that list (proof: in the output, line 19 holds the rule for rejected alternatives and line 20 holds the new rule).
- The rule asks for a command or a `path:line`, and asks the agent to run it before it writes the claim. A claim that the agent cannot prove becomes an open question. This gives a reviewer the same proof to run.
- The change has no spec delta. The `design` rules are a planning prompt, not a command, a manifest or a service, and no capability holds them.

## Rejected alternatives

- A hook or a plan-shape check that fails a claim with no proof. Issue #9644 states that no script can find this class, because the proof is the truth of the claim. The owner decision of 2026-12-01 also keeps plans checked only by `openspec validate`.
- A test under `tests/` that reads the rule text. The `specs` rule of `openspec/config.yaml` forbids a test that asserts a value of a config file, and the existing `design` rule has no such test. `uv run openspec instructions design` shows that the rule reaches the agent.
- An independent verifier agent that refutes each claim (#3039). It adds a stage and its cost, and a trial must measure it before it becomes a stage. This change does not block that trial.
