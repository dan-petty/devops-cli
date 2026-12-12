# Spec Delta

## ADDED Requirements

### Requirement: Readiness refuses a Refs footer line

`devops pr check-readiness` SHALL add one `BlockerKind.GROUNDING` blocker for each line of the final paragraph of the body of a plan or a delivery pull request that `refs_footer_problems` names, and the exit status SHALL be 1. `devops pr ready` SHALL print each such blocker as a warning, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: A delivery whose body ends with a Refs footer

- **WHEN** `devops pr check-readiness` judges a pull request whose body ends with the line `Refs #123`, and nothing else blocks it
- **THEN** the exit status is 1, and the output holds the line `Refs #123` and the closing reference that release-please writes from it

#### Scenario: A Refs line in an earlier paragraph

- **WHEN** the body of the pull request holds the line `Refs #123` in a paragraph above its final paragraph, and nothing else blocks it
- **THEN** the exit status is 0 and the output holds the success line of the pull request

#### Scenario: A plan whose body ends with a Refs footer

- **WHEN** the title of the pull request is a plan title and the final paragraph of its body holds the line `Refs #123`
- **THEN** the verdict holds one blocker that names `Refs #123`

## MODIFIED Requirements

### Requirement: Readiness judges no form of a delivery body

`devops pr check-readiness` SHALL add no blocker for the form of the title or of the body of a delivery, apart from a line of the final paragraph of the body that starts with `Refs #`. The item rules SHALL still hold the one closing issue of the pull request and its archived change.

#### Scenario: A short body

- **WHEN** the body of a delivery is `x` and nothing else blocks the pull request
- **THEN** the verdict holds no blocker

#### Scenario: A short body with a Refs footer

- **WHEN** the body of a delivery is `x` followed by the final paragraph `Refs #123`, and nothing else blocks the pull request
- **THEN** the verdict holds the one `Refs #` blocker and no other blocker of the form of the body
