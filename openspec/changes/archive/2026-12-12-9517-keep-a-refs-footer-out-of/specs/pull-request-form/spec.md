# Spec Delta

## ADDED Requirements

### Requirement: A Refs footer line of the final paragraph is a problem

`refs_footer_problems` SHALL return one problem for each line of the final paragraph of a pull request body whose text, with the whitespace at its ends removed, starts with `Refs #` and an issue number. It SHALL return no problem for a `Refs #` line in an earlier paragraph, and none for a final paragraph that holds no such line.

#### Scenario: A Refs footer in the final paragraph

- **WHEN** `refs_footer_problems` reads a body whose final paragraph is the line `Refs #123`
- **THEN** it returns one problem, and that problem holds the line `Refs #123` and names the closing reference that release-please writes from it

#### Scenario: A Refs line in an earlier paragraph

- **WHEN** the body holds the line `Refs #123` in a paragraph above its final paragraph
- **THEN** `refs_footer_problems` returns no problem

#### Scenario: A final paragraph that closes an issue

- **WHEN** the final paragraph of the body is the line `Closes #123`
- **THEN** `refs_footer_problems` returns no problem

#### Scenario: Two footer lines of the final paragraph

- **WHEN** the final paragraph of the body holds the lines `Refs #123` and `refs #456`
- **THEN** `refs_footer_problems` returns two problems, one for each line

#### Scenario: A reference with no issue number

- **WHEN** the final paragraph of the body is the line `Refs #<n>`
- **THEN** `refs_footer_problems` returns no problem
