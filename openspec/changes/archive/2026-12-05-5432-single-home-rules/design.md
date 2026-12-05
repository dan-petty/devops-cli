# Design: #5432 Keep rules in one document

## Goals / Non-Goals
- **Goals**: Remove the second copy of the private-data placeholder list from `openspec/config.yaml` and route readers to `SECURITY.md` rule 8.
- **Non-Goals**: Do not re-edit `docs/TESTING.md` or `docs/SDLC.md`, which already reference `CONTRIBUTING.md`.

## Rejected alternatives
- **Close #5432 as not planned**: rejected, because `openspec/config.yaml:10` still duplicated the `SECURITY.md` rule 8 placeholder list (`example.com`, RFC 5737, `<storage-node>`).
- **Keep the placeholder list inside `openspec/config.yaml`**: rejected, because `openspec/config.yaml:10` already states standards are not restated there and two copies drift.
