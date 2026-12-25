# Spec Delta

## ADDED Requirements

### Requirement: The symbol chunker indexes lines outside symbols
The symbol chunker of a file that a tree-sitter grammar parses SHALL add a chunk for each contiguous span of lines that no symbol chunk and no preamble chunk covers, and SHALL split that span with the token-bounded line window that the Python chunker uses.

#### Scenario: Shell top-level line is indexed
- **WHEN** a test chunks a shell fixture with a function and a top-level `kubectl` line after the function
- **THEN** the chunks hold one chunk that contains the `kubectl` line

### Requirement: Preamble lines stay in one chunk
When the symbol chunker makes a module preamble chunk, the uncovered-span pass SHALL skip the lines of that preamble, so each preamble line appears in exactly one chunk and no two chunks of the file share an id.

#### Scenario: Shell file with a preamble and a function
- **WHEN** a test chunks a shell fixture with four or more lines before the first symbol and a function after them
- **THEN** each preamble line lies in exactly one chunk, and every chunk of the file has an id that no other chunk of the file has

### Requirement: Shell line coverage
The symbol chunker SHALL place each non-empty line of a shell file in at least one chunk.

#### Scenario: Shell fixture has uncovered lines
- **WHEN** a test chunks a shell fixture with functions and non-empty lines outside the functions
- **THEN** each non-empty line of the shell fixture lies in at least one chunk

### Requirement: JavaScript line coverage
The symbol chunker SHALL place each non-empty line of a JavaScript file in at least one chunk.

#### Scenario: JavaScript fixture has uncovered lines
- **WHEN** a test chunks a JavaScript fixture with classes or functions and non-empty lines outside them
- **THEN** each non-empty line of the JavaScript fixture lies in at least one chunk

### Requirement: TypeScript line coverage
The symbol chunker SHALL place each non-empty line of a TypeScript file in at least one chunk.

#### Scenario: TypeScript fixture has uncovered lines
- **WHEN** a test chunks a TypeScript fixture with classes or functions and non-empty lines outside them
- **THEN** each non-empty line of the TypeScript fixture lies in at least one chunk

### Requirement: OpenTofu line coverage
The symbol chunker SHALL place each non-empty line of an OpenTofu file in at least one chunk.

#### Scenario: OpenTofu fixture has uncovered lines
- **WHEN** a test chunks an OpenTofu fixture with blocks and non-empty lines outside the blocks
- **THEN** each non-empty line of the OpenTofu fixture lies in at least one chunk

### Requirement: Covered files keep their chunks
For a file whose non-empty lines all lie in symbol chunks or in the preamble chunk, the symbol chunker SHALL return only those symbol and preamble chunks, with no chunk for an uncovered span and no duplicate chunk id.

#### Scenario: Fully covered file keeps its chunks
- **WHEN** a test chunks a JavaScript file whose non-empty lines all lie inside its function symbols
- **THEN** the chunker returns one chunk for each symbol range with the text of that range, no other chunk, and each chunk id is unique

### Requirement: Blank or closing-bracket spans make no chunk
An uncovered span whose lines are blank, or whose non-empty lines hold only the closing brackets `)`, `]` or `}` with optional trailing `;` or `,`, SHALL make no chunk.

#### Scenario: Blank or closing-bracket span is skipped
- **WHEN** a test chunks a file with an uncovered span of blank lines or an uncovered span that holds only closing brackets
- **THEN** the chunker adds no chunk for that span
