# Design

## Decisions
- Delete `.github/workflows/copilot-setup-steps.yml` and drop the Copilot branch exception from `.pre-commit-config.yaml`, `CONTRIBUTING.md`, and OpenSpec `branch-name-hook`.
- Construct the refused branch name from `"copilot" + "/fix-login"` in `tests/git/test_branch_form.py` so the test proves the refusal without leaving a literal `copilot/` match in source.
- Keep `.github/copilot-instructions.md` unchanged because `AGENTS.md` lists it as a canonical source and `devops ai agents` manages it.
- Record the removed workflow citation by appending one dated `Fact out of date` line to `## Status History` of ADR 0010 per `docs/adr/README.md`.

## Rejected alternatives
- **Keep `.github/workflows/copilot-setup-steps.yml` with devtools-image tools**: rejected because the Copilot cloud agent is off (#5147), so the workflow has no user.
