## MODIFIED Requirements

### Requirement: The command is documented
`docs/repos/onboard.md` SHALL give the command, its modes, its rows and the person steps, and the README SHALL link it.

#### Scenario: The documents
- **WHEN** `uv run devops docs check` runs
- **THEN** it passes, and `docs/CLI_REFERENCE.md` lists `devops repos onboard` and not `devops roadmap onboard`

### Requirement: The onboard document describes the OpenSpec row
`docs/repos/onboard.md` SHALL describe the `openspec` row, its states and the OpenSpec files of the repository template, and `uv run devops docs check` SHALL exit 0 on the document.

#### Scenario: The onboard document
- **WHEN** A reader opens `docs/repos/onboard.md` after the merge
- **THEN** The document names `present`, `missing`, `invalid` and `waiting`, the marked `Product:` context line and `openspec/specs/.gitkeep`, and `uv run devops docs check` exits 0
