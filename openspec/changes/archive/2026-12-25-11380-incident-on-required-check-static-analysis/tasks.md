# Tasks

## 1. Manifest: run the files of the ast-grep hook in one invocation

Kind: other.

- [x] 1.1 In `.pre-commit-config.yaml`, in the hook `ast-grep-scan` (`:167`), add `require_serial: true` after the line `types_or: [python, css]` (`:176`). Extend the comment of the hook (`:169-172`) with one or two sentences in ASD-STE100: pre-commit starts one process for each batch of files when the hook sets no `require_serial`, 16 ast-grep processes over the 2971 files of the hook then took 5.8 s to 12.4 s each on a 2-CPU host, and the guard `timeout 10` of the entry ended them. Keep the entry, its `timeout 10`, the `files` pattern, the `types_or` line and the stages as they are: the limits of the stage `pre-push` add up to 119 s of the 120 s limit of the agent shell, and `tests/invariants/test_workflow_contracts.py:338` checks that sum.
  Verification: `$ uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` (exits 0 with no `exit code: 124`, in about 6 s)
- [x] 1.2 Run the static checks of the check `Static Analysis` the way the job runs them. The hook `ast-grep-scan` prints `Passed` with no `exit code: 124`. On a host that cannot reach the schema hosts of `kubeconform`, that hook fails on its download and not on this tree.
  Verification: `$ SKIP=openspec-validate,openspec-archived,vale-test make lint` (its log holds `ast-grep scan (rules in .ast-grep/rules)` with `Passed`)
- [x] 1.3 Run the invariant test of the limits of the stage `pre-push` and the negative control, which pass because the guard of `ast-grep-scan` stays at 10 s.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_workflow_contracts.py -k pre_push` (2 passed)

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11380-incident-on-required-check-static-analysis`.
- Pending an agent: after the merge, run `uv run devops gh api repos/dan-petty/devops-cli/commits/main/check-runs --jq '[.check_runs[] | select(.name == "Static Analysis")] | sort_by(.started_at) | last | .conclusion'` and post the printed conclusion, `success`, in one comment on #11380.
