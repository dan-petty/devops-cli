## ADDED Requirements

### Requirement: A refused verification command shows a safe reason
The words of a verification command of any program SHALL hold at most 2000 characters in all, and no word SHALL hold a NUL byte or a character that does not encode to UTF-8. A word and a command that a reason names SHALL be escaped and cut, so that the reason holds no raw control character, no line or paragraph separator and no bidi override.

#### Scenario: A command that is too long
- **WHEN** a Verification line names `! git grep -n` followed by a literal of 300000 characters and `src/`
- **THEN** the reason says that the command is longer than 2000 characters and shows the command cut

#### Scenario: A word with a control character
- **WHEN** a Verification line names a word that holds a NUL byte or a line break
- **THEN** the reason shows the word with the escapes and holds no NUL byte and no line break

## MODIFIED Requirements

### Requirement: A negative search is a verification command in a fixed shape
The reader (`read_verification`) SHALL accept a verification command that starts with `!` only as `! git grep [options] <literal> [--] <path>...` or as `! git grep [options] -e <literal> [-e <literal>]... -- <path>...`, with at least one path and with the options `-n -I -F -i -w -l -c -q` in words of those letters. The reason of a refusal SHALL say which rule of the shape the command breaks.

#### Scenario: A command that is not the fixed shape
- **WHEN** a Verification line names `! rm -rf src/`, `! git grep -n name src/ | cat`, `! git grep -O name src/`, `! git grep --no-index -n name src/`, `! git grep -n name /etc` or `! git grep -n name ../other`
- **THEN** `verification_problem` gives the reason that says which rule of the shape the command breaks

#### Scenario: A letter outside ASCII
- **WHEN** a Verification line names a literal or a path with a letter outside ASCII
- **THEN** the reason says that the text is not a literal, or that the word is not a path

### Requirement: A verification command runs git only as the negative search
The reader of a verification command (`read_verification`) SHALL refuse a command whose first word is `git`, with the reason that `git` runs only as the negative search `! git grep -n <literal> -- <paths>`. The list of programs that a refusal names SHALL NOT hold `git`. The gate of the stage job and the plan reader SHALL read the same rule.

#### Scenario: A git call that reaches a remote
- **WHEN** a Verification line names `git ls-remote` or `git fetch` of a remote, also after the global option `-c`
- **THEN** `verification_problem` gives the reason that the command is refused

#### Scenario: Any other git command
- **WHEN** a Verification line names `git -C <folder> push origin main`, `git grep -n name src/` or `git status`
- **THEN** `verification_problem` gives the reason that `git` runs only as the negative search

#### Scenario: The negative search
- **WHEN** a Verification line names `! git grep -n name src/`
- **THEN** `verification_problem` gives no reason

## REMOVED Requirements

### Requirement: A negative search passes when git finds no match
**Reason**: No job runs a verification command: the reader of the commands serves the plan gates only (#8040).
**Migration**: None.

### Requirement: A behavior group's tests fail on the base commit
**Reason**: No job runs a verification command: the reader of the commands serves the plan gates only (#8040).
**Migration**: None.

### Requirement: The trace holds each base replay
**Reason**: No job runs a verification command: the reader of the commands serves the plan gates only (#8040).
**Migration**: None.

### Requirement: The PR comment shows the fail-to-pass result of each behavior group
**Reason**: No job runs a verification command: the reader of the commands serves the plan gates only (#8040).
**Migration**: None.

### Requirement: A group of kind other records its verify output
**Reason**: No job runs a verification command: the reader of the commands serves the plan gates only (#8040).
**Migration**: None.

### Requirement: A verification command has a limit and a reason that is safe to show
**Reason**: The requirement `A refused verification command shows a safe reason` replaces it (#8040).
**Migration**: None.
