# Clarify intake shadow Jev privacy text (#6362)

## Why
`docs/roadmap/intake.md` still states that in `roadmap.intake.jev` mode `shadow`, the title and issue go to "the hosted model, as in any model call of intake". On `origin/main`, `ai.tasks.intake` defaults to and runs on a local model in the cluster, so the Jev shadow request is the call that sends the title and issue out of the cluster to OpenRouter through the Jev pass-through (`/v1/systemone`), which cannot set `data_collection`.

Note: Issue `#6362` originally listed two additional items:
1. Gateway timeout comment (moved to `dan-petty/homelab#313`).
2. `roadmap.stage.gate_return_extensions` field description and regenerated `docs/ENV_VARS.md` (`gate_return_extensions` and `stage_findings.py` were removed in `#8430`).

## What Changes
- Update the `Mode \`shadow\`` section in `docs/roadmap/intake.md` to state that in mode `shadow` the title and issue go to OpenRouter through the Jev pass-through `/v1/systemone`, also when `ai.tasks.intake` runs on a local model, and that the pass-through cannot set `data_collection` so the OpenRouter account privacy setting applies.
- Add a test in `tests/docs/test_docs.py` asserting that `docs/roadmap/intake.md` names OpenRouter, `/v1/systemone`, the local `ai.tasks.intake` case, and that the pass-through cannot set `data_collection`.
