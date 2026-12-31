## MODIFIED Requirements

### Requirement: A commit refuses a flowchart above the size limits

Three hooks SHALL read each Mermaid block that starts with `flowchart`, with its fence in the first column, in the Markdown files of the root and `docs/`. `pygrep-mermaid-box-name` SHALL fail for a name of more than 28 characters, `pygrep-mermaid-box-count` for more than 15 boxes, and `pygrep-mermaid-group-count` for more than 6 groups. A box is an id directly before `[`, `(` or `{`, at the start of a line or after `>`, `---`, `&` or an edge label. They SHALL run at a commit and in `make lint`.

#### Scenario: A box name of 29 characters

- **WHEN** `uv run pre-commit run pygrep-mermaid-box-name --files docs/<page>.md` runs on a page with a flowchart that has a box name of 29 characters
- **THEN** the command exits 1, and the last line that the hook prints holds the name

#### Scenario: A box name of 28 characters

- **WHEN** the same command runs on a page whose longest box name has 28 characters and whose group name has 34
- **THEN** the command exits 0

#### Scenario: One box or one group too many

- **WHEN** `pygrep-mermaid-box-count` runs on a page with a flowchart of 16 boxes, or `pygrep-mermaid-group-count` on one of 7 groups
- **THEN** the hook exits 1, and it exits 0 for 15 boxes and for 6 groups

#### Scenario: Text that looks like a box

- **WHEN** `pygrep-mermaid-box-count` runs on a page with a flowchart of 15 boxes, a group with a title after them, and labels such as `-->|"run(cmd)"|` and `-- run(cmd) -->`
- **THEN** the hook exits 0

#### Scenario: A box name with a character outside ASCII

- **WHEN** `pygrep-mermaid-box-name` reads a box name with a character outside ASCII
- **THEN** the character counts as its UTF-8 bytes, so a name of 27 characters with one `ß` is the longest that passes
