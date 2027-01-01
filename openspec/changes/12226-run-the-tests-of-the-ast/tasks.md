# Tasks

## 1. Run the rule tests in the stage `manual`

Kind: workflows. Reads: `.pre-commit-config.yaml`, `Makefile`, `.github/workflows/ci.yml`, `.ast-grep/rules/`. Changes: `.pre-commit-config.yaml`.

- [ ] 1.1 Add a comment on the hook `ast-grep-test` of `.pre-commit-config.yaml` that gives the reason, and add the line `stages: [pre-commit, manual]` to the hook. Leave the `entry`, `language: unsupported`, `files`, `pass_filenames: false` and the `pre-commit` stage of the hook as they are. Do not touch the hook `ast-grep-scan`, the `Makefile` or `.github/workflows/ci.yml`.
  - Verification: `$ uv run pre-commit validate-config`
  - Verification: `$ uv run pre-commit run ast-grep-test --all-files --hook-stage manual` (runs the hook once and prints `30 passed; 0 failed`)
- [ ] 1.2 Do the one-time check of the acceptance criteria and record its output in the text of the pull request. Change the `pattern` of one case in `.ast-grep/rules/clock-seam-deadline.yml` from `stop_after_delay($$$)` to `stop_after_delay_broken($$$)`, run `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` (it exits 1 and prints `FAIL clock-seam-deadline`), restore the rule file, and run the same command again (it exits 0). Quote both runs in the pull request body.
  - Verification: `$ git diff --exit-code -- .ast-grep/` (the rule file is restored)
  - Verification: `$ uv run pre-commit run ast-grep-test --all-files --hook-stage manual`

## 2. Document where the check runs

Kind: documents. Reads: `.pre-commit-config.yaml`, `docs/SDLC.md`. Changes: `docs/SDLC.md`.

- [ ] 2.1 In `docs/SDLC.md`, set the CI column of the `ast-grep-test` row of the checks table to `Yes` and keep the Push column `-`. In item 3 of the list below the table, replace the sentence that says that the rule tests of `ast-grep-test` run only at a commit with a sentence that says that the rule tests run at a commit that changes `.ast-grep/` or `sgconfig.yml`, and in `make lint` and CI. Add `ast-grep-test` to the bullet that names the hooks that also run in the `manual` stage. Write the prose in ASD-STE100. Do not change the `Pre-Commit hardening` bullet that describes `ast-grep-scan` and `ast-grep-test`.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/12226-run-the-tests-of-the-ast/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the static checks as the `Static Analysis` check of CI runs them.
  - Verification: `$ SKIP=openspec-validate,openspec-archived,vale-test make lint`
- [ ] 3.2 Prove that the change folder validates.
  - Verification (regression guard): `$ uv run devops openspec validate 12226-run-the-tests-of-the-ast`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12226-run-the-tests-of-the-ast` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` on `main` and post in one comment on #12226, with the line `<!-- devops-roadmap-agent-result -->`, that the hook runs in the stage `manual` and that its run reports `30 passed; 0 failed`.
