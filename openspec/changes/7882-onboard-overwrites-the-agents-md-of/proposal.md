# Proposal: #7882

## Why

Row 9 of `devops repos onboard` writes the generated agent files over the files that a repository holds (#7882). `render_baseline` adds the four files of `devops ai agents --template` to the baseline, and row 9 writes each one that differs. A repository then loses the project rules of its own `AGENTS.md` to a generated file: the template pull request dan-petty/homelab#889 removed the section `## Merge a pull request` of the `AGENTS.md` of homelab. The Service runs row 9 with writes for each repository of `service.repos`.

## What Changes

- `Baseline` holds the paths of the agent files that the render writes, taken from the paths that `scaffold_agent_instructions` returns in `src/devops_cli/github/onboard/baseline.py`.
- Row 9 writes an agent file only when the default branch lacks it. It lists a held agent file that differs under the kept files, and it restores the file of the default branch on an open template pull request that changes or deletes it.
- The `repos-onboard` spec states the rule in the new requirement "Row 9 keeps the agent file of a repository" and in the scenario of the write pass of the Service row.
- `docs/repos/onboard.md` names the four agent files and says that row 9 writes one only when the default branch lacks it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard`: Row 9 keeps the agent file of a repository, The template pull request adds the missing files, Write pass creates missing labels and one draft template PR without polling checks

## Impact

- Code: `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/template_pr.py`
- Documents: `docs/repos/onboard.md`
- Tests: `tests/github/onboard/test_onboard_agent_files.py`, `tests/github/onboard/test_service_onboard.py`

The change fits one pull request.

## Feasibility

- The probe lines of the run name the premise: "The path `src/devops_cli/github/onboard/baseline.py` is a file of the staging commit." and "The path `AGENTS.md` is a file of the staging commit."
- `git grep -n scaffold_agent_instructions src/devops_cli/github/onboard/` of this run gives `baseline.py:415:scaffold_agent_instructions(dest, force=False, template=True)`, and `git grep -n repository_owned src/devops_cli/github/onboard/` gives `template_pr.py:92:held = baseline.repository_owned.difference(missing)`: the baseline adds the agent files, and row 9 keeps only the paths of `repository_owned`.
- `git grep -n AGENTS.md openspec/specs/repos-onboard/spec.md` gives `spec.md:646` with `writes AGENTS.md on ci/repository-template with empty kept_files`: the living spec states the write that this change removes.
- `uv run devops ci test tests/github/onboard/test_service_onboard.py` passes 15 tests on the base, and `test_missing_dependencies_create_labels_draft_pr_and_issue_updating_agents_and_no_settings_writes` asserts at `tests/github/onboard/test_service_onboard.py:174:entry["path"] == "AGENTS.md"` that the base writes over a differing `AGENTS.md`.
- The live reproduction of the issue, `uv run devops repos onboard dan-petty/devops-cli --plan --only 9`, reads GitHub and is not checked in this run.
- The first checks of the implementation against the real system: `uv run devops ci test tests/github/onboard/test_onboard_agent_files.py` fails on the base, and `uv run devops repos onboard dan-petty/homelab --plan --only 9` on a host that holds the program `copier` lists `AGENTS.md` under `Kept as the repository holds them` and no `update AGENTS.md`.

## Existing Tool Considered

Copier (MIT, https://github.com/copier-org/copier, last activity 2026-11-28) holds the skip rule of an existing file in `_skip_if_exists`, and the template of `github.template_repository` renders no agent file, so Copier never names one. The project generator `scaffold_agent_instructions` with `force=False` skips an agent file that its target folder holds, and it reads no default branch. So the change adds the keep decision of row 9: about 30 lines of product code, one field of `Baseline` and one test module, at a cost of about 15,000 tokens to build, about 2,000 tokens a year to keep and fix, and about 2 hours elapsed. It deletes no internal code.

This change builds its own tool.

## Dependencies

None.
