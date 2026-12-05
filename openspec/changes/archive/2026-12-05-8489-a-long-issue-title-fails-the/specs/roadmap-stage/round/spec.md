## MODIFIED Requirements

### Requirement: A staged item gets a draft pull request
The job SHALL open a draft pull request whose title is `docs(spec): plan #<issue> <summary>` and whose body starts with `Plans #<issue>`. The part of the title after the colon SHALL have at most 60 characters. When the issue summary is longer than the room after `plan #<issue> `, the job SHALL shorten it at a word boundary, so the title keeps whole words and ends with no `...`. The body SHALL hold the whole issue summary. The job SHALL NOT mark the draft ready: the Service row `watch` does.

#### Scenario: The draft opens
- **WHEN** the job stages a Ready bug
- **THEN** a draft pull request opens with a body that starts with `Plans #<issue>`

#### Scenario: The body names no closing keyword
- **WHEN** the plan of the model holds the text `Closes #12` in its description of the change
- **THEN** the job stops that item with a failure that names the closing keyword, and pushes nothing

#### Scenario: The title of a bug and of a feature
- **WHEN** the job stages item 12, a bug, and item 13, a feature
- **THEN** the title of each draft starts with `docs(spec): plan #12` and `docs(spec): plan #13` (each followed by a space), and the branch of each keeps the type of its issue

#### Scenario: A summary at the limit
- **WHEN** the issue titles of item 7 and of item 3249 hold a summary of 47 characters, the room of an issue number of 6 digits
- **THEN** the part of the title after the colon holds the whole summary and ends with no `...`, and the whole title has at most 72 characters

#### Scenario: A long summary
- **WHEN** the issue title of item 929 holds the summary `shorten the plan title summary at a word boundary a`, 51 characters, so that the title would have 61 characters after the colon
- **THEN** the part of the title after the colon has at most 60 characters, its summary is a prefix of the issue summary that ends at a space, the title ends with no `...`, and the body holds the whole summary

#### Scenario: One word longer than the room
- **WHEN** the issue title of item 929 holds a summary of one word of 80 characters
- **THEN** the part of the title after the colon holds that word cut to the room of the number, and the summary is not empty

#### Scenario: Spare whitespace costs nothing
- **WHEN** the issue title of item 999999 holds a summary of 47 characters followed by a new line
- **THEN** the title holds the whole summary, because the title shows the text on one line

#### Scenario: A number of 7 digits
- **WHEN** the issue title of item 1000000 holds a summary of 47 characters, one more than the room of 46
- **THEN** the part of the title after the colon has at most 60 characters, its summary is the whole words of the issue summary that fit the room, and the job opens the draft

#### Scenario: An emoji counts as two
- **WHEN** the issue title of item 1000000 holds a summary of 60 emoji, which are 120 UTF-16 code units
- **THEN** the part of the title after the colon holds 23 emoji, which are 46 units, the room of the number

#### Scenario: A blank summary
- **WHEN** the issue title of an item holds no summary, such as `fix:`
- **THEN** the job stops that item with an error that names the body of the plan, and no draft opens
