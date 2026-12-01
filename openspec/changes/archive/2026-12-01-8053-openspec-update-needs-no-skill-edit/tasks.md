# Tasks

## 1. The gate compares no version and no skill

Kind: behavior.

- [x] 1.1 Write the failing tests of a gate that passes other skill text and another version
  - Verification: `$ uv run devops ci test tests/openspec/test_openspec_gate.py tests/core/test_openspec_command.py`
- [x] 1.2 Remove the two checks and the code with no other user, and move the version guard to `openspec/skills.py`
  - Verification: `$ uv run devops openspec check`
- [x] 1.3 Regenerate the documentation with `devops docs generate`
  - Verification: `$ uv run devops ci docs`

## 2. Documents

Kind: other.

- [x] 2.1 Remove the manual steps from `.github/renovate.json`, `CONTRIBUTING.md`, `docs/SDLC.md` and the hook text
  - Verification: `! git grep -nE 'skill_drift|record OpenSpec again for' -- src .github CONTRIBUTING.md docs`
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).

## Workflow follow-up

- Add the status line of this change to ADR 0010. The hook `rumdl-check` refuses each edit of that record (#8058).
