# Tasks

## 1. Keep an agent file that the default branch holds

Kind: behavior. Reads: `src/devops_cli/ai/instruction_generator.py`, `tests/github/onboard/test_onboard_baseline.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/github/test_onboard_copier_update.py`. Changes: `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/template_pr.py`, `tests/github/onboard/test_onboard_agent_files.py` (new), `tests/github/onboard/test_service_onboard.py`.

New lines: `tests/github/onboard/test_onboard_agent_files.py` 130

- [ ] 1.1 Write the failing tests in `tests/github/onboard/test_onboard_agent_files.py`: a default branch whose `AGENTS.md` holds a `## Merge a pull request` section keeps that section and records no write of `AGENTS.md` on `ci/repository-template`, a default branch that holds no `AGENTS.md` gets it with the text of the render, a differing `.github/labels.yml` is still written, and the kept files name a `.pre-commit-config.yaml` that the repository owns; then change the scenario test of `run_onboard_for_repo` in `tests/github/onboard/test_service_onboard.py` so the repository that holds its own `AGENTS.md` names it in `kept_files` and gets no `AGENTS.md` entry in the tree write
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_agent_files.py tests/github/onboard/test_service_onboard.py` fails on the base
- [ ] 1.2 Add the field `agent_files` to `Baseline` in `src/devops_cli/github/onboard/baseline.py`, filled from the paths that `scaffold_agent_instructions` returns in `render_baseline`, then keep each agent file that the default branch holds in `_file_states`, `_without_held` and `_branch_drift` of `src/devops_cli/github/onboard/template_pr.py`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_agent_files.py tests/github/onboard/test_service_onboard.py` passes

## 2. Name the agent files in the onboard document

Kind: other. Reads: `src/devops_cli/github/onboard/baseline.py`, `docs/repos/onboard.md`. Changes: `docs/repos/onboard.md`.

- [ ] 2.1 Edit `docs/repos/onboard.md`: name the four agent files of `devops ai agents --template` in the section "Files that the repository owns", say that row 9 writes one only when the default branch lacks it, and say the same in the line of the table for row 9
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A test gives a repository that holds `AGENTS.md` with other text. A `--confirm` run writes no `AGENTS.md`.
- Group 1: A test gives a repository that lacks `AGENTS.md`. A `--confirm` run adds it.
- Group 1: The scenario of the spec `repos-onboard` that writes `AGENTS.md` over a differing file (requirement "Write pass creates missing labels and one draft template PR without polling checks") says the new rule.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
