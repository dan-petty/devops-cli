# Tasks

## 1. Check the proof commands of a proposal

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/core/command_resolver.py`, `src/devops_cli/docs/markdown_argv_collector.py`. Changes: `tests/roadmap/refine/test_roadmap_refine_proof_commands.py`, `src/devops_cli/roadmap/refine/proof_commands.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 1.1 Tests for the devops command, the pre-commit hook and stage, the exemptions and the stages of the config fail first.
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_proof_commands.py -q`
- [x] 1.2 `proof_commands.py` and its call in `form_checks`, `form_check_details` and the round read the hooks at the commit.
  - Verification: `$ uv run pytest tests/roadmap/refine -q`

## 2. Give an old section one new round

Kind: behavior. Changes: `tests/roadmap/refine/test_roadmap_refine_proof_commands.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/config/constants.py`.

- [x] 2.1 A test for a Ready item with an old section fails first, and `_refinable` and `refine_due_reason` take the item.
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_proof_commands.py -q -k ready`
- [x] 2.2 `CONST_ROADMAP_REFINE_RULES_SINCE` moves to 2026-12-09T13:00:00+00:00.
  - Verification: `$ uv run pytest tests/roadmap -q`

## 3. Document the form check

Kind: documents. Changes: `docs/roadmap/refine.md`.

- [x] 3.1 The document names the form check, its exemptions and the new round.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The scenario lines of `openspec/specs` in the docs check: #9189.
- Pending an agent after the release: 7 days after the release, `uv run devops gh issue list -R dan-petty/devops-cli --state open --limit 500 --json number,body --jq '[.[] | select(.body | test("\\*\\*WHEN\\*\\*[^\\n]*devops (ci|openspec check)\\b"))] | length'` prints 0. On 2026-12-06 it printed 52.
