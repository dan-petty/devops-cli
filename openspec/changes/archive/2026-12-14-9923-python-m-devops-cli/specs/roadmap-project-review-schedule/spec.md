# roadmap-project-review-schedule Specification

## ADDED Requirements

### Requirement: Review child start
`devops roadmap review due --run` SHALL start the review of each due week or version window with the interpreter of the parent, `-P` and `-m devops_cli.entry`, in the clone of the reviewed repository. No module of the clone SHALL take the place of a module that the child imports.

#### Scenario: Help of the review child in a clone with a planted module
- **WHEN** a test runs the argv that `execute_due_review` gives its runner, with `--help` after `review run`, in a fresh interpreter in the given working folder, and that folder holds a `typer.py` that exits on import
- **THEN** the child exits 0 and prints the usage of `devops roadmap review run`
