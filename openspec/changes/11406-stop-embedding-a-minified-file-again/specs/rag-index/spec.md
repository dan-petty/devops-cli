## ADDED Requirements

### Requirement: The symbol chunker gives one chunk for each joined line range
The symbol chunker of a file that a tree-sitter grammar parses SHALL join the line ranges of the symbols that share a line, and SHALL give one chunk for each joined range. The text of the chunk SHALL be the lines of that range, and its `symbol_names` SHALL hold the name of each symbol of that range in the order of the parser. No two of these chunks SHALL share a line. Two ranges on lines that follow each other SHALL stay apart.

#### Scenario: Two functions on one line
- **WHEN** a test chunks a JavaScript source with two function symbols on the same line
- **THEN** the chunker gives one chunk for that line range, and its `symbol_names` hold both function names

#### Scenario: One function on each of two lines
- **WHEN** a test chunks a JavaScript source with one function symbol on one line and one on the next line
- **THEN** the chunker gives one chunk for each line, and each chunk holds the name of its one function

#### Scenario: A nested function inside an outer function
- **WHEN** a test chunks a JavaScript source with an outer function on lines 1 to 6 and a nested function on lines 2 to 4
- **THEN** the chunker gives one chunk for lines 1 to 6, its `symbol_names` hold both function names, and no chunk holds lines 2 to 4 alone

### Requirement: No two chunks of a file share an id
The chunker SHALL give each chunk of a file an id that no other chunk of that file has. It SHALL give each part of the text of a joined line range in one chunk only.

#### Scenario: JavaScript file with 100 functions on one line
- **WHEN** a test chunks a JavaScript file with 100 functions on one line
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

#### Scenario: A nested function and an over-limit outer function
- **WHEN** a test chunks a JavaScript file whose outer function holds a nested function and has lines longer than the token limit, so the outer chunk splits
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

#### Scenario: Two functions that meet on one over-limit line
- **WHEN** a test chunks a JavaScript file in which one function ends and the next one starts on a line longer than the token limit
- **THEN** no two chunks have the same id, and no two chunks have both the same text and the same line range

### Requirement: Each piece of an over-limit chunk has its own id
When the chunker splits a chunk whose text is longer than the token limit, it SHALL give each piece an id of its own, also when two pieces hold the same line range because one line is longer than the limit.

#### Scenario: One long line that holds a symbol
- **WHEN** a test chunks a file whose one line is longer than the token limit and holds a symbol
- **THEN** the chunker gives more than one piece, and no two pieces have the same id

### Requirement: The store holds every chunk of a file whose symbols share a line
After a run indexes a file whose symbols share a line, the store SHALL hold one point for each chunk of that file, so that a second run with no cache file counts the file complete and embeds no chunk.

#### Scenario: A JavaScript file whose functions share a line, indexed twice
- **WHEN** a test indexes a JavaScript file with 100 functions on one line, or with two functions that meet on one over-limit line, two times against the same store, each run with an empty cache folder
- **THEN** the store holds one point for each chunk of the file, and the second run embeds no chunk and reports the file as skipped

### Requirement: The repository marks the built UI bundle as vendored
The repository SHALL mark the built UI files `src/devops_cli/roadmap/project_review/assets/ui/*.js` as `linguist-vendored` in `.gitattributes`, so that `devops ai rag index` leaves them out of the index.

#### Scenario: The attribute of the UI bundle
- **WHEN** `git check-attr linguist-vendored -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` runs in a clone of the repository
- **THEN** git prints `set` for that file

#### Scenario: A run skips the UI bundle
- **WHEN** `devops ai rag index` walks a work tree whose `.gitattributes` sets `linguist-vendored` on `assets/ui/*.js`
- **THEN** the run stores no chunk of a file that matches `assets/ui/*.js`
