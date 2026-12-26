## ADDED Requirements

### Requirement: Markdown line coverage
Each line of a Markdown file that is not blank SHALL be in a chunk. The text before the first heading SHALL get line-window chunks with no section path. When that text holds no letter and no digit, it SHALL go into the chunk of the first heading.

#### Scenario: Text before the first heading
- **WHEN** a test chunks a Markdown file with a sentence, a comment and a badge, or front matter before its first heading
- **THEN** the first chunk holds that text with its lines, and the section of the heading has its own chunk

#### Scenario: A long text before the first heading
- **WHEN** the text before the first heading is over the size of a chunk
- **THEN** the chunker splits it into windows that hold each of its lines

#### Scenario: The opening rule of short front matter
- **WHEN** a file starts with `---`, two fields, `---` and a heading
- **THEN** the first chunk holds the two rules and the two fields, and no chunk holds only `---`

#### Scenario: A file that starts with a heading
- **WHEN** a test chunks a Markdown file whose first line with text is a heading
- **THEN** the file has one chunk for each section and no other chunk
