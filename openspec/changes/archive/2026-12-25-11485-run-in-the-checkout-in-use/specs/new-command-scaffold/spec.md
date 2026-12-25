## ADDED Requirements

### Requirement: The scaffold writes into the checkout it runs in
`devops new command` and `devops new test` SHALL read and write the files of the nearest folder, from the working directory upward, that holds `.git` or `pyproject.toml`, and SHALL change no file of a folder around it.

#### Scenario: A clone below a workspace
- **WHEN** a user runs either command in a clone under `repos/` of a workspace, and both hold the group and the module
- **THEN** the files of the clone change, and no file of the workspace outside the clone changes

#### Scenario: A clone of another project
- **WHEN** a user runs `devops new command sample hi` in a clone with no `sample` group, and the workspace around it has one
- **THEN** the command exits nonzero, names the group module it looked for, and changes no file
