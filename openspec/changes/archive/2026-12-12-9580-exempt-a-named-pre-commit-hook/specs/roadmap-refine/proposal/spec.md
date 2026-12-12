## MODIFIED Requirements

### Requirement: A command that a criterion adds or rejects needs no resolution

A `devops` command that the problem statement, or the name or the requirement of any criterion, names, one after a negation word and one that the mark `(target)` or `(example)` follows SHALL pass the form check `unrunnable_command`. A hook that the `.pre-commit-config.yaml` does not hold SHALL pass it in the same cases, only for its id as a whole word inside a code span. A hook of the config in a stage that it does not run in SHALL still fail.

#### Scenario: A command that the criterion adds or rejects

- **WHEN** `form_checks` reads a criterion whose requirement names `devops ci` *(example)*
- **THEN** it holds no `unrunnable_command`

#### Scenario: A hook that the requirement names

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run sloth-render`, whose requirement names the hook in a code span, `sloth-render`, with no such hook in the config
- **THEN** it holds no `unrunnable_command`, and the same command holds it when the requirement names the hook in plain words only, or names only a longer id

#### Scenario: A hook id in plain words

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run sloth-render`, whose requirement holds `sloth-render` as a plain word, as a part of a longer id, or between two code spans
- **THEN** it holds `unrunnable_command`

#### Scenario: A hook id in plain words near a negation or a target mark

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run check`, with no such hook in the config, and the word `check` in plain words stands after a negation word or before the mark `(target)`
- **THEN** it holds `unrunnable_command`, and it holds none when the code span `pre-commit run check` stands after the negation word or before the mark

#### Scenario: A stage mismatch of a hook of the config

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run kube-linter` in the stage `pre-commit`, whose requirement names `kube-linter`, with the hook in the stage `manual` only
- **THEN** it holds `unrunnable_command`
