## ADDED Requirements

### Requirement: Angle-bracket placeholders with whitespace stay single tokens
`collect_markdown_argv_references` SHALL treat an unquoted `<...>` placeholder containing whitespace, such as `<plan id>`, as one `ArgvPlaceholder` token rather than splitting it on whitespace, while keeping quoted `<` and `>` characters literal and rejecting real extra arguments without angle brackets.

#### Scenario: Spaced placeholder in a command example
- **WHEN** `devops docs check` checks a `README.md` containing `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml --plan <plan id>`
- **THEN** the check passes with no unexpected extra argument error

#### Scenario: Nested README command defect is reported
- **WHEN** `devops docs check` checks a repository tree with a valid `README.md` and a `k8s/README.md` containing an invalid `devops` command example
- **THEN** the check fails and names `k8s/README.md`

#### Scenario: Real extra argument without angle brackets is rejected
- **WHEN** `devops docs check` checks a `README.md` containing `devops infra apply dan-petty/homelab ansible/playbooks/14_gvisor.yaml extra-arg`
- **THEN** the check fails and names `extra-arg`
