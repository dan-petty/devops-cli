## 1. Tests First

- [x] 1.1 Add failing tests in `tests/roadmap/stage/test_roadmap_stage_verify_eval.py` for call recording, call-level resume, and call-indexed read reset errors

## 2. Implementation

- [x] 2.1 Add `CallRecord`, `completed_messages`, `completed_call_records`, `messages_from_calls`, `RunTrace.messages`, and `call_index` on `model_call_error` in `src/devops_cli/roadmap/agent_run.py`
- [x] 2.2 Support `message_history`, stripped incomplete trailing response on error, and `call_index` reporting in `investigate` (`src/devops_cli/roadmap/refine/refine_investigation.py`)
- [x] 2.3 Pass resume `history` through `ToolboxClient` (`src/devops_cli/roadmap/stage/stage_toolbox.py`)
- [x] 2.4 Record and reload `CaseOutcome.calls` in `src/devops_cli/roadmap/stage/stage_verify_eval.py`

## 3. Verification

- [x] 3.1 Pass pytest on verify eval, gateway call, and agent run suites
- [x] 3.2 Pass `devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree` and `fail-to-pass --base origin/main`
