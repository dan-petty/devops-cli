# roadmap-implement-step/verification Specification

## Purpose
The verification commands of a task group: their form, the negative search, their limits, and the base replay that shows that the tests of a behavior group fail on the base commit.

## Requirements

### Requirement: The verification commands of a group are the code spans of its Verification lines
The verification commands of a group SHALL be the code spans of the `Verification:` lines of its tasks that start with `$ `, with the mark removed, each one once, in the order of the file. Every other code span of such a line SHALL be prose. The step SHALL run each command as a list of words, never through a shell, and SHALL stop with the reason when the first word is not a program of the verification list or the `!` of a negative search in the fixed shape.

#### Scenario: Two lines name one command
- **WHEN** two tasks of the group name `$ uv run devops ci test tests/test_sample.py` and the second names `$ uv run devops docs check` as well
- **THEN** the step runs `uv run devops ci test tests/test_sample.py` once and `uv run devops docs check` once, in that order

#### Scenario: A prose code span beside a marked command
- **WHEN** a task holds a `Verification:` line with the code span `tagged_image` and the code span `$ pytest tests/roadmap/test_step_files.py`
- **THEN** the commands of the group are `pytest tests/roadmap/test_step_files.py` only

#### Scenario: A line with no mark
- **WHEN** a task holds a `Verification:` line with the code span `pytest tests/roadmap/test_step_files.py` and no mark
- **THEN** the group has no command from that line

#### Scenario: A marked command that the step refuses
- **WHEN** a task holds the code span `$ nosuchprogram --version` on its `Verification:` line
- **THEN** the step stops with a reason that names `nosuchprogram` as a program that is not in the allowed list

### Requirement: A negative search is a verification command in a fixed shape
The reader (`read_verification`) SHALL accept a verification command that starts with `!` only as `! git grep [options] <literal> [--] <path>...` or as `! git grep [options] -e <literal> [-e <literal>]... -- <path>...`, with at least one path and with the options `-n -I -F -i -w -l -c -q` in words of those letters. The reason of a refusal SHALL say which rule of the shape the command breaks.

#### Scenario: A command that is not the fixed shape
- **WHEN** a Verification line names `! rm -rf src/`, `! git grep -n name src/ | cat`, `! git grep -O name src/`, `! git grep --no-index -n name src/`, `! git grep -n name /etc` or `! git grep -n name ../other`
- **THEN** `verification_problem` gives the reason that says which rule of the shape the command breaks

#### Scenario: A letter outside ASCII
- **WHEN** a Verification line names a literal or a path with a letter outside ASCII
- **THEN** the reason says that the text is not a literal, or that the word is not a path

### Requirement: The literal and the paths of a negative search are plain
The literal SHALL hold only letters, digits, spaces and the signs `_ . : / = @ + , # % ~ -`. A path SHALL be relative, SHALL hold only letters, digits and the signs `_ . + @ ~ * / -`, SHALL NOT start with `-`, and SHALL NOT have a `..` part.

#### Scenario: A literal or a path that is not plain
- **WHEN** a Verification line names `! git grep -n 'a|b' src/` or `! git grep -n name :(top)src`
- **THEN** the step stops with the reason that names the text or the word, and starts no process

### Requirement: A negative search takes repeated -e literals
The step SHALL read each `-e` option of a negative search as the option that takes the literal after it. Each such literal SHALL hold only the characters of a positional literal and SHALL NOT start with `-`. The step SHALL run `git grep` with each literal after its own `-e`, and SHALL pass the search when git exits 1.

#### Scenario: Two names that do not occur
- **WHEN** a Verification line names `! git grep -n -e "ImagetoolsFake" -e "inspect_command" -- src tests` and no file under `src` or `tests` holds either name
- **THEN** the step runs `git grep -n -e ImagetoolsFake -e inspect_command -- src tests` and the verification command passes

#### Scenario: One of the names occurs
- **WHEN** a Verification line names `! git grep -n -e hello -e absent_name -- src/ tests/` and `src/sample.py` holds `hello`
- **THEN** the step stops with the matching lines that git printed, and starts no other process

#### Scenario: A value that is not a plain literal
- **WHEN** a Verification line names `! git grep -n -e 'a|b' -- src/`, `! git grep -n -e 'a;b' -- src/` or `! git grep -n -e -- src/`
- **THEN** the step stops with the reason that names the text, or that the `-e` option has no literal, and starts no process

#### Scenario: A value that starts with -
- **WHEN** a Verification line names `! git grep -n -e -E -- src/` or `! git grep -n -e --addons -- src/`
- **THEN** the step stops with the reason that the text starts with `-`, and starts no process

### Requirement: A negative search with -e puts -- before its paths
A negative search with `-e` options SHALL have `--` after its last literal and before its paths. It SHALL NOT have a word between the last literal and `--`.

#### Scenario: Both forms in one line
- **WHEN** a Verification line names `! git grep -e name literal -- src/`, or `! git grep -e name src/`
- **THEN** the step stops with the reason that names both forms of the search, and starts no process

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

### Requirement: A refused verification command shows a safe reason
The words of a verification command of any program SHALL hold at most 2000 characters in all, and no word SHALL hold a NUL byte or a character that does not encode to UTF-8. A word and a command that a reason names SHALL be escaped and cut, so that the reason holds no raw control character, no line or paragraph separator and no bidi override.

#### Scenario: A command that is too long
- **WHEN** a Verification line names `! git grep -n` followed by a literal of 300000 characters and `src/`
- **THEN** the reason says that the command is longer than 2000 characters and shows the command cut

#### Scenario: A word with a control character
- **WHEN** a Verification line names a word that holds a NUL byte or a line break
- **THEN** the reason shows the word with the escapes and holds no NUL byte and no line break
