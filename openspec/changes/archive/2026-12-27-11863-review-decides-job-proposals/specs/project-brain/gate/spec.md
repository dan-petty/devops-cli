# project-brain/gate delta

## ADDED Requirements

### Requirement: The link of a run has the entropy of its slug only
In a line that is the link `run:<name>` and nothing more, with the full name of a stage run or of an implement run, the entropy rule SHALL read the slug of the repository only: the number and the hash of the name hold no text. Each other rule SHALL read the whole line.

#### Scenario: Name of a run
- **WHEN** a line is `run:` and a name that `unit_name` with an attempt or `adhoc_name` of the implement run makes, for 200 items of `github-workflows`
- **THEN** the gate refuses none of them

#### Scenario: Secret that looks like the name of a run
- **WHEN** a secret is in the place of the slug or of the hash of such a name, after it, beside it or in the next line, or the name is a part of a sentence
- **THEN** the gate refuses the text with `entropy`
