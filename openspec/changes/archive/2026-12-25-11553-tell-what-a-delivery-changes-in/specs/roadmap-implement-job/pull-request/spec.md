## MODIFIED Requirements

### Requirement: The job writes the title and the body of the draft
Right before it pushes, the job SHALL set the title and the body of a draft that exists, with `build_body` for the body: the `## What Changes` text of the `proposal.md` first, the `## Why` text second, `Closes #N`, and `Change:` with the change folder in a code span. A draft of a new branch SHALL get the same title and body after its first push.

#### Scenario: The body
- **WHEN** the job finishes the change of item 7 and the proposal holds both `## What Changes` and `## Why`
- **THEN** the body of the pull request starts with the `## What Changes` text, holds the `## Why` text after it, holds `Closes #7` before the `Change:` line, and ends with the `Change:` line of the change folder

#### Scenario: A change that is not archived
- **WHEN** the run leaves the change folder active
- **THEN** the `Change:` line names `openspec/changes/<change>/`

#### Scenario: A why that closes an issue
- **WHEN** the `## Why` holds a closing keyword for an issue, or the proposal has no `## Why` text
- **THEN** the body holds the title of the issue as its text

#### Scenario: A refused body stops the item
- **WHEN** the section texts and the title of the issue are both refused
- **THEN** the job stops the item with the class `refused_reply` and sends no `PATCH` of the pull request

## ADDED Requirements

### Requirement: The body shortens two over-limit sections in whole units
When the `## What Changes` and `## Why` texts together exceed `BODY_MAX_CHARS`, the job SHALL drop whole trailing list points or sentences, first of `## Why` and then of `## What Changes`, and SHALL cut no sentence and no code span. Each section SHALL keep one unit when one of each fits; else the body SHALL hold `## What Changes` alone, or `## Why` alone when no unit of `## What Changes` fits. The length of a section SHALL NOT stop the item.

#### Scenario: Sections longer than the limit
- **WHEN** the combined text of `## What Changes` and `## Why` is longer than `BODY_MAX_CHARS`
- **THEN** the body holds at most `BODY_MAX_CHARS` characters of those texts, holds complete list points or sentences from each section, and is not the title of the issue

#### Scenario: No whole unit of the why fits
- **WHEN** one whole list point or sentence of each section does not fit together in `BODY_MAX_CHARS`
- **THEN** the body holds the whole list points or sentences of `## What Changes` that fit, and no text of `## Why`

#### Scenario: No whole unit of what changes fits
- **WHEN** the first list point or sentence of `## What Changes` is longer than `BODY_MAX_CHARS`
- **THEN** the body holds the whole list points or sentences of `## Why` that fit, and no text of `## What Changes`

#### Scenario: No whole unit of the two sections fits
- **WHEN** the first list point or sentence of each section is longer than `BODY_MAX_CHARS`
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the sections and the limit

#### Scenario: A section with a code block
- **WHEN** a section holds a fenced block, also one that never closes
- **THEN** the body holds the block as one code span on one line, and the line `Closes #<issue>` stays outside code

### Requirement: A closing keyword in a section falls back to the title with a warning
When the `## What Changes` or `## Why` text holds a GitHub closing keyword, the job SHALL fall back to the title of the issue and SHALL write a WARNING log record that names the section and the closing keyword. A title of the issue with a closing keyword SHALL stop the item with the class `refused_reply`.

#### Scenario: A section with a closing keyword
- **WHEN** a section of the proposal holds a closing keyword such as `Closes #123`
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the section and the closing keyword

#### Scenario: The title of the issue also holds a closing keyword
- **WHEN** a section holds a closing keyword and the title of the issue holds one too
- **THEN** the job stops the item with the class `refused_reply` and sends no `PATCH` of the pull request

### Requirement: A title fallback for a missing section logs its reason
When the `## What Changes` or `## Why` text is missing or empty, the job SHALL fall back to the title of the issue and SHALL write a WARNING log record that names the missing section.

#### Scenario: Proposal missing a section
- **WHEN** the proposal has no `## What Changes` text or no `## Why` text
- **THEN** the body of the pull request holds the title of the issue as its text, and a WARNING log record names the missing section
