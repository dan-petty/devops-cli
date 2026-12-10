# gh-api-agent-guard Specification (delta)

## MODIFIED Requirements

### Requirement: gh api refuses non-github.com hosts and --hostname
`devops gh api` SHALL refuse `--hostname`, and SHALL refuse a URL endpoint, or an extra argument that names a host with `http://`, `https://` or `//`, whose host (`urllib.parse.urlsplit`) is not `api.github.com`, with exit code 2 before `--dry-run` planning or external requests, while permitting `https://api.github.com/...` URLs and relative endpoints.

#### Scenario: Disallowed host and --hostname exit 2 before requests
- **WHEN** tests run `devops gh api --hostname example.com user` and `devops gh api https://evil.example.com/x`
- **THEN** both exit 2 and start zero external processes

#### Scenario: api.github.com URL exits 0 under dry-run
- **WHEN** a test runs `devops gh api https://api.github.com/user --dry-run`
- **THEN** it exits 0 and prints the planned request

#### Scenario: A header value is not a URL
- **WHEN** a test runs `devops gh api repos/example/example/pulls/1 -H 'Accept: application/vnd.github.v3.diff' --dry-run`, the same with `--header 'X-GitHub-Api-Version: 2022-11-28'`, and with `--header='Accept: application/json'`
- **THEN** each exits 0 and starts zero external processes

#### Scenario: An extra argument that names another host
- **WHEN** a test runs `devops gh api repos/example/example` with the extra argument `https://evil.example.com/x`, `HTTPS://evil.example.com/x`, `//evil.example.com/x` or `http://api.github.com/user` with a space before it
- **THEN** each exits 2 and starts zero external processes
