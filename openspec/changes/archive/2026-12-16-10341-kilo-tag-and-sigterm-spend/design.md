# Design

## Decisions

- **Model name.** `_gateway_endpoint` removes the text before the first colon only when `is_pydantic_ai_provider` accepts it. `_model_prefix_and_target` (`src/devops_cli/ai/pydantic_ai_bridge.py`) reads a prefix with the same function, so the two agree.
- **No base URL.** `run_kilo_stage_agent` returns `StageEnd.SETUP` before it starts `kilo`, and prints the stop line of the stage agent. The OpenAI-compatible provider of Kilo has no endpoint without a base URL.
- **Output at a signal stop.** After `_stop_tree`, `_run_child` (`src/devops_cli/core/process.py`) calls `communicate` again and puts the standard output on the error. `stopped_child_stdout` reads it. This applies to a signal stop, an error that is no `Exception`, such as `AttemptKilled` or a Ctrl+C. A `TimeoutExpired` holds its output already.
- **Bounded read.** A grandchild that the stop did not find can hold the pipe open. The second read waits for a fixed time, then takes the bytes that it has.
- **Engine.** `run_kilo_stage_agent` catches `AttemptKilled`, records the spend of the finished steps and raises the same error again.

## Rejected alternatives

- **Take the text after the first colon.** This is the defect: `partition(":")[2]` turns `qwen3.8:27b` into `27b`.
- **Write the output of the child to a file.** `run_subprocess` has no `stdout` parameter. A new one changes `ProcessRunner.run` (`src/devops_cli/core/process.py:1213`), its implementation and `ProcessFake`.
- **Pass a callback for the output of a stopped child.** It changes the same signatures.
- **Start `kilo` with `subprocess.Popen` in the engine.** It goes past the process seam, which stops the child at a SIGTERM (`stop_children`).
