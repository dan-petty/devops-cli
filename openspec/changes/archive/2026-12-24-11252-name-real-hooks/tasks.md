# Tasks

## 1. The hooks in the request

- [x] 1.1 Add the tests of the list in the request of each step and of the hook names in the instructions, which fail on the base
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`
- [x] 1.2 Give the hooks of `_hook_stages` to `_proposal_request`, and point the three prompts to `precommit_hooks`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine tests/ai/test_ai_task_loader.py`
- [x] 1.3 Check that no roadmap prompt names a hook or a live check of one repository
  - Verification: `$ ! git grep -nE "kubeconform|actionlint|searxng-check|uv run (pre-commit|devops)" -- "src/devops_cli/ai/tasks/roadmap_*.md"`

## 2. Documents

- [x] 2.1 Write the list in `docs/roadmap/refine.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change is live, run `devops roadmap refine -R dan-petty/danielpetty.com --source <checkout> --item 328 --confirm`. The result is a record of #328 of that repository with no `unrunnable_command`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
