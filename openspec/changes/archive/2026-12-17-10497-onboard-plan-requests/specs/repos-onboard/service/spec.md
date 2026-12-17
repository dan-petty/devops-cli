## MODIFIED Requirements

### Requirement: A path that reads as no text is held
For each template file, row 9 SHALL take the default branch to lack it only when GitHub holds nothing at its path. A link, a folder or a file that reads as no text SHALL count as held. Row 9 SHALL compare the files at the head commit of the default branch that it uses as the base of its tree.

#### Scenario: A path that reads as no text
- **WHEN** the default branch holds a folder at `version.txt` or at `.github/CODEOWNERS` and `--confirm` runs
- **THEN** no tree write holds that path, and the kept files name it
