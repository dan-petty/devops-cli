## ADDED Requirements

### Requirement: Row 9 compares the template files with one tree read
Row 9 of `devops repos onboard` SHALL compare the rendered template files with one recursive tree read of the commit that it compares. It SHALL take a file as unchanged when the object ID of the path equals the git blob ID of the rendered text. It SHALL read a path on its own only when the tree does not name the path and GitHub cut the tree or answered 404 for it.

#### Scenario: A plan of an onboarded repository
- **WHEN** an agent plans a repository whose `AGENTS.md` differs from the render and that lacks `CLAUDE.md`
- **THEN** row 9 sends one tree read, names `add CLAUDE.md`, and reports `AGENTS.md` as kept

#### Scenario: A cut tree
- **WHEN** GitHub cuts the tree and it does not name a template file that the repository holds
- **THEN** row 9 reads that path and does not name it as missing
