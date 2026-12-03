## MODIFIED Requirements

### Requirement: The comment lists the searches and the tools considered
The comment SHALL be the event of a change of the result. After the marker, one line SHALL say that the result in the block of the body changed, name the result before the check (its verdict and its tool, or no check), and say that refine decides what the new result means for the item. One `<details>` block whose summary is `Searches (<count>)` SHALL then hold every tool whose facts the run read, each answered search with its number of results, and the sources. No query SHALL be outside it.

#### Scenario: Two searches with results
- **WHEN** a run makes two searches and the fake search returns two results each
- **THEN** the folded block `Searches (2)` lists each query with `results: 2`, and no query is outside the block

#### Scenario: Two tools read
- **WHEN** the run reads the facts of two repositories and names one as the tool
- **THEN** the folded block lists both under `Tools considered:`, each with its license and last activity

#### Scenario: Ten searches
- **WHEN** a run makes ten searches and names a covering tool with three covers and three lacks
- **THEN** the comment outside the folded block holds only the marker and the line of the change, and the block `Searches (10)` lists the ten queries

#### Scenario: The result before the check
- **WHEN** a check with the verdict `partly` follows a check whose record holds `covers` with a tool, a check whose record holds `none` with no tool, or no check
- **THEN** the line of the change names `` `covers`, tool <url> ``, `` `none`, no tool `` or `no check`
