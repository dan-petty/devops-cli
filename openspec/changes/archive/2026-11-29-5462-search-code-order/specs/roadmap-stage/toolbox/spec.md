## MODIFIED Requirements

### Requirement: A cut tool answer says so
The answer of a read-only tool of a roadmap job SHALL end at a whole line when the character limit shortens it, and a single line over the limit SHALL be cut. An answer that lost text to the line limit or to the character limit SHALL end with the line `(more lines are left out)`, except that `search_code` appends a `left out:` summary line after that notice when top directories hold left-out matches. An answer under both limits SHALL have no notice.

#### Scenario: The character limit drops lines
- **WHEN** a tool answers with 100 lines of 100 characters and the character limit is 8,000
- **THEN** the answer holds whole lines only, and its last line is `(more lines are left out)`

#### Scenario: An answer under both limits
- **WHEN** a tool answers with 10 lines of 100 characters
- **THEN** the answer is those lines and has no notice

#### Scenario: One line over the limit
- **WHEN** a tool answers with one line of 8,500 characters
- **THEN** the answer is the first 8,000 characters of the line and the notice

## ADDED Requirements

### Requirement: Search code defaults to excluding the archive with an optional path filter
`search_code` SHALL exclude `openspec/changes/archive` when no `path` argument is given, and SHALL accept an optional repository-relative `path` filter (directory or glob pathspec) that replaces the default exclusion.

#### Scenario: Default search skips archive and path searches it
- **WHEN** `search_code` runs with no `path` and then with `path="openspec/changes/archive"` on a commit holding matches in both `src/` and the archive
- **THEN** the default answer holds no archive line, and the `path` call returns the archive line

### Requirement: Search code orders code first, cuts long lines, and reports left-out counts
`search_code` SHALL order code-file matches before `.md`, `.rst`, and `.txt` document matches, SHALL cut each formatted match line to at most 200 characters, SHALL end a cut answer with `left out:` directory counts, and SHALL state these rules in its tool description for `InvestigationTools` and `StageTools`.

#### Scenario: Code comes before docs with short lines and left-out summary
- **WHEN** `search_code` finds a long `CHANGELOG.md` line and `src/` matches, and when matches in top directories exceed the answer cap
- **THEN** `src/` appears before `CHANGELOG.md`, every line is at most 200 characters, and the cut answer ends with `left out:` counts
