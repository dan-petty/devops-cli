## ADDED Requirements

### Requirement: The raw HTML check reports a tag after an HTML comment

The raw HTML check of the Vue site build SHALL report a raw HTML tag that follows an HTML comment in the same HTML block, and the finding SHALL name the line of the tag. An HTML comment that holds no tag SHALL give no finding.

#### Scenario: A comment and a tag on one line

- **WHEN** a page of `docs/` holds the line `<!-- note --> <b>bold</b>` and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<b>` tag

#### Scenario: A line with only an HTML comment

- **WHEN** a page of `docs/` holds the line `<!-- note -->` and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning for that line
