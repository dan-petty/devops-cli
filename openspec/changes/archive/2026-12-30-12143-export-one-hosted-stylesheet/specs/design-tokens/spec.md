# Spec Delta

## ADDED Requirements

### Requirement: The export command writes the stylesheet of one hosted service
`devops design export --service <service> --out <dir>` SHALL write `<service>.css` with the bytes of the package data to the directory, and no other file. The option SHALL take each service of `HOSTED_UIS`. With `--check`, the command SHALL compare that file only.

#### Scenario: A service export passes its check
- **WHEN** a user runs the command with `--service argocd` or `--service gitea` on a directory that does not exist, and then the same command with `--check`
- **THEN** each run exits with code 0, and the directory holds only `<service>.css` with the bytes of the package data

#### Scenario: The check names a stylesheet with one other byte
- **WHEN** one byte of `<service>.css` differs from the package data, and a user runs the command with `--service <service> --check`
- **THEN** the command exits with code 1, names the file, gives the export command with `--service <service>`, and leaves the file as it was

#### Scenario: A dry run of a service export writes no file
- **WHEN** a user runs `devops --dry-run design export --service argocd --out <dir>`
- **THEN** the command exits with code 0, names `argocd.css` as the one file and makes no directory

#### Scenario: A service with no stylesheet is refused
- **WHEN** a user runs the command with `--service grafana`
- **THEN** the command exits with code 2, names `argocd` and `gitea`, and writes no file
