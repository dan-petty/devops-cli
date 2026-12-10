## ADDED Requirements

### Requirement: Archive accepts the yes option of the upstream tool
`devops openspec archive` SHALL accept `-y` and `--yes`, the confirmation option of upstream `openspec archive`, and SHALL pass `--yes` to the upstream `openspec archive` call with or without the option, so the option changes nothing.

#### Scenario: A run with the option archives
- **WHEN** a test runs `devops openspec archive <change> --yes` over a change that the doubled `openspec` process moves to the archive folder
- **THEN** the run exits 0, records the upstream call `archive <change> --yes`, and prints `Archived`

#### Scenario: A dry run accepts the option in both forms and plans the same call
- **WHEN** a test runs `devops openspec archive <change> --dry-run`, `devops openspec archive <change> --yes --dry-run` and `devops openspec archive <change> -y --dry-run`
- **THEN** each run exits 0, starts no `openspec` process, and prints the same planned command `openspec archive <change> --yes`

### Requirement: The yes option help explains the pass-through
The help of `-y/--yes` SHALL say that the command always passes `--yes` to upstream `openspec archive` and that the option changes nothing.

#### Scenario: The option help line
- **WHEN** a test runs `devops openspec archive --help`
- **THEN** the output holds `-y, --yes` and a help line that says the command always passes `--yes` upstream and that the option changes nothing

### Requirement: Archive help names the upstream call without the yes form
The help of `devops openspec archive` SHALL name the upstream `openspec archive` call and SHALL say that the call runs with no prompt. It SHALL NOT show the form `openspec archive <change> --yes`.

#### Scenario: The archive help text
- **WHEN** a test runs `devops openspec archive --help`
- **THEN** the output holds "with no prompt" and holds no `openspec archive <change> --yes`
