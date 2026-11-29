# Tasks

## 1. Verify and archive delivered changes

- [x] 1.1 Run the tests for `3077-an-agent-that-needs-a-decision` and `3447-read-named-pull-request-files` (`86 passed`) and archive both folders into `openspec/specs/`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/roadmap/test_inbox.py tests/roadmap/test_inbox_format.py tests/roadmap/test_owner_question.py tests/roadmap/test_owner_question_render.py tests/roadmap/test_stage_verify.py tests/roadmap/test_stage_verify_gate.py tests/roadmap/test_stage_verify_prompt.py -n auto -q`

## 2. Verify and remove stale folders

- [x] 2.1 Check `k8s/README.md` for `3782` and `src/devops_cli/commands/tf.py` for `1327`, then delete `3782-the-placement-rule-fits-the-nvme`, `1327-infra-commands-edge-fakes`, and `2176-use-mutation-to-merge-or-delete`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops roadmap plan-recheck`

## 3. Record unbuilt tasks and verify tree

- [x] 3.1 Comment the unbuilt status and continuing issue references on `#1327`, `#2176`, and `#6420`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops gh issue view 1327 --comments && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops gh issue view 2176 --comments && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops gh issue view 6420 --comments`
- [x] 3.2 Run `openspec validate --all --strict`, `devops roadmap plan-recheck`, and OpenSpec/docs checks
  - Verification: `$ openspec validate --all --strict && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops roadmap plan-recheck`
