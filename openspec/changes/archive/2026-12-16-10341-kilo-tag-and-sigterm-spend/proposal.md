# Proposal: #10341 and #10355

## Why

The Kilo stage engine has two defects in one file.

- #10341: the engine cuts the resolved model name at the first colon. A provider that adds no pydantic-ai prefix leaves a tag as the model, so `qwen3.8:27b` becomes `27b`, with no base URL.
- #10355: a SIGTERM stop of a Kilo run records no spend. The process runner drops the output of the child on that path, although the gateway billed each finished step.

## What Changes

- The engine removes only a prefix that names a provider. A model tag stays part of the name.
- The engine starts no Kilo run when the stage endpoint has no base URL. The run ends as `setup`.
- The process runner keeps the standard output of a captured child when a signal stops it.
- The engine records the spend of the finished steps when a SIGTERM stops the run.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the model name, the gateway URL and the spend of a stopped Kilo run.

## Impact

- `src/devops_cli/roadmap/stage/stage_engine_kilo.py` and `src/devops_cli/core/process.py`.
- No dependency, setting, command or manifest.

This change fits one pull request. The two issues change the same file.

## Feasibility

- The premise of #10341 is confirmed. On the base, `_gateway_endpoint` with provider `ollama` and model `qwen3.8:27b` returns `27b`, and the new test fails.
- The premise of #10355 is confirmed. On the base, a real child that sends SIGTERM to its parent after one `step_finish` event leaves the spend ledger empty, and the new test fails.

## Existing Tool Considered

`subprocess.Popen.communicate` of the standard library already keeps the output that it read, and a second call returns it. The change uses that call, so no new tool is necessary. `is_pydantic_ai_provider` of `devops_cli.ai.providers` already tells a provider name from a tag. Cost to build: about 40,000 tokens and 45 minutes. No internal code is deleted.
