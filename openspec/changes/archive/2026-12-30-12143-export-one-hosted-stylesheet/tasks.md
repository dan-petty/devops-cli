# Tasks

## 1. The option `--service`

- [x] 1.1 Write the tests of the export, the check, the dry run and the refused service, and see them fail
  - Verification: `$ uv run pytest -n 2 --no-cov tests/commands/test_design_export.py`
- [x] 1.2 Add `export_files(service)` and the option, and take `HOSTED_UIS` from the type `HostedService`
  - Verification: `$ uv run pytest -n 2 --no-cov tests/commands/test_design_export.py`

## 2. Documents

- [x] 2.1 Correct the two sections of `docs/DESIGN.md` and generate the command pages with `uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
