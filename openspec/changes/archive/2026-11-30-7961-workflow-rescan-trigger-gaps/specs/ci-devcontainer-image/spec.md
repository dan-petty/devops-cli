## MODIFIED Requirements

### Requirement: The DevContainer image builds when an input of its build changes
The DevContainer Image workflow SHALL run on the daily schedule, on a manual run, and on a pull request that changes an input of the job other than `src/`: `.devcontainer/`, which holds the digest of the devtools image, `.dockerignore`, `pyproject.toml`, `uv.lock`, `README.md`, `.node-version`, `.trivyignore.yaml`, the actions `devcontainer-image`, `devcontainer-smoke` and `image-scan`, or the workflow file. A pull request that changes only `src/` files SHALL start no job of it.

#### Scenario: A pull request changes only src
- **WHEN** a pull request changes only files under `src/`
- **THEN** GitHub starts no DevContainer Image job for it

#### Scenario: A pull request changes an image input
- **WHEN** a pull request changes `.devcontainer/Dockerfile`, for example the digest of the devtools image
- **THEN** the DevContainer Image job builds the image and starts it as its remote user

#### Scenario: A pull request changes a file that an action reads
- **WHEN** a pull request changes only `.node-version`, which the build action and the smoke action read, or only `.trivyignore.yaml`, which the scan reads
- **THEN** the DevContainer Image job builds the image, starts it as its remote user and scans it

#### Scenario: The daily run
- **WHEN** the daily schedule fires
- **THEN** the DevContainer Image job builds the image from `main` and starts it
