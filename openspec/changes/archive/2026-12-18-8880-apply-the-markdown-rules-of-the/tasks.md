# Tasks

## 1. Rules and generator

Kind: behavior. Reads: `.rumdl.toml`, `src/devops_cli/docs/generator.py`. Changes: the same files, `src/devops_cli/docs/adr_records.py`, `src/devops_cli/github/pr_evidence.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/review/report.py`.

- [x] 1.1 Add the tests: the header `| Check | Result | Link |` in the evidence comment and in the monitor table.
  - Verification: `$ uv run pytest tests/github/test_pr_evidence.py tests/commands/test_pr_update.py`
- [x] 1.2 Turn on the rules, fix the generator and the check tables, and run `rumdl fmt` on the hand-written files.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
  - Verification: `$ uv run devops docs check`

## 2. Editor and forms

- [x] 2.1 Change the issue-form labels to sentence case, make `rvben.rumdl` the Markdown extension of the dev container, and name #8880 in `docs/DESIGN.md`.
  - Verification: `$ uv run pytest tests/docs tests/invariants`
