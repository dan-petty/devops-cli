## ADDED Requirements

### Requirement: Each piece of an over-limit chunk keeps the fields of the chunk
When the chunker splits a chunk whose text is longer than the token limit, each piece SHALL hold the fields of that chunk, such as its section path, its symbol names and its metadata. Only the id, the lines, the text and the hash of the text SHALL be its own.

#### Scenario: A Markdown section over the token limit
- **WHEN** a test chunks a Markdown file with a section over the token limit below the heading `Guide`
- **THEN** each piece of that section holds the same section path, which starts with `Guide`, and the pieces together hold the text of the section

#### Scenario: A new version that changes only a section path
- **WHEN** the store holds the pieces of a section with no section path, and a run with a later chunker version indexes the unchanged file
- **THEN** the run embeds no text, and each point of the section holds its section path
