## ADDED Requirements

### Requirement: gh api refuses non-github.com hosts and --hostname
`devops gh api` SHALL refuse `--hostname` and any URL endpoint whose host (`urllib.parse.urlsplit`) is not `api.github.com` with exit code 2 before `--dry-run` planning or external requests, while permitting `https://api.github.com/...` URLs and relative endpoints.

#### Scenario: Disallowed host and --hostname exit 2 before requests
- **WHEN** tests run `devops gh api --hostname example.com user` and `devops gh api https://evil.example.com/x`
- **THEN** both exit 2 and start zero external processes

#### Scenario: api.github.com URL exits 0 under dry-run
- **WHEN** a test runs `devops gh api https://api.github.com/user --dry-run`
- **THEN** it exits 0 and prints the planned request
