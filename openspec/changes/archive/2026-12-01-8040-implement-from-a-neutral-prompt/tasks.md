# Tasks

## 1. One agent run

Kind: behavior

- [x] 1.1 Write failing tests of the agent run over a temporary git repository with a scripted model.
  - Verification: `$ uv run devops ci test tests/roadmap/phases/test_roadmap_phase_agent.py`
- [x] 1.2 Add `roadmap/phases/agent.py`, the neutral prompt, and the implement and fix-checks phases on it.
  - Verification: `$ uv run devops ci test tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/implement/test_roadmap_implement_job.py tests/roadmap/steps/test_roadmap_step_fix_checks.py`
- [x] 1.3 Select items with `openspec validate` and the dependency section.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_selection.py`

## 2. Delete the old execution

Kind: other

- [x] 2.1 Delete the modules, settings, commands, messages, metrics, panels, manifest values and tests that only the old execution used.
  - Verification: `$ ! git grep -n -e implement_step -e toolchains -e harbor_run src/`

## 3. Documents

Kind: other

- [x] 3.1 Rewrite the implement page and the pages that named the old execution, and regenerate the generated documents.
  - Verification: `$ uv run devops ci --check --only docs,openspec`

- Pending a person: close #3429 and #7986 as not planned, because this change replaces their plans.
- Pending a person: remove `ai.tasks.implement_split` from the live ConfigMap and overrides before the new image runs.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
