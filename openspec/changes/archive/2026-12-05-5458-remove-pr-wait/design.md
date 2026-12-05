# Design: #5458 Remove second command path pr wait

## Goals / Non-Goals
- **Goals**: Remove `pr wait` and `gh pr wait`, keep `monitor` intact, update dry-run/format tests and specs, and regenerate docs.
- **Non-Goals**: Do not remove `devops gh pr` (#4833) or add a deprecation shim; root `format` and `lint` were already removed in #8578.

## Rejected alternatives
- **Keep a hidden `wait` alias or deprecation warning**: rejected, because `CONTRIBUTING.md` removes obsolete pre-1.0.0 paths immediately rather than keeping aliases that split usage telemetry.
- **Hand-edit `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, and `docs/commands/gh.md`**: rejected, because `devops docs check` (`src/devops_cli/docs/generator.py`) validates generated docs against `devops docs generate`.
