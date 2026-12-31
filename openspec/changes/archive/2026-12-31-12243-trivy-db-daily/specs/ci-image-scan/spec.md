## ADDED Requirements

### Requirement: The scans of a pull request read a copy of the databases
The workflow `.github/workflows/trivy-db.yml` SHALL keep one copy of the Trivy vulnerability database and of the Java database in the Actions cache of `main`, and SHALL run two times a day. Each scan of `image.yml` SHALL restore the copies before it starts Trivy.

#### Scenario: A pull request downloads no database
- **WHEN** a person reads the logs of the jobs `Service Image`, `Runner Image` and `DevContainer Image Scan` of a pull request after a run of `Trivy Databases` on `main`
- **THEN** no log holds `Downloading artifact`, and each log names the `NextUpdate` of the database

### Requirement: An old database decides no scan
The first Trivy step of `.github/actions/image-scan` SHALL pass no `--skip-db-update`, so Trivy judges the age of a copy. A scan SHALL fail when the copy is old or missing and no registry answers. The scans of `publish.yml`, `release-image.yml`, `devcontainer-image.yml` and `image-rescan.yml` SHALL set no `database-dir`.

#### Scenario: The first step judges the copy
- **WHEN** a developer runs `yq '.runs.steps[] | select(.name == "Scan the image") | .with.args' .github/actions/image-scan/action.yml`
- **THEN** the output holds no `--skip-db-update`

#### Scenario: A release reads no copy
- **WHEN** a developer runs `grep -rl 'database-dir' .github/workflows`
- **THEN** the command prints `.github/workflows/image.yml` only
