# `devops gh`

GitHub Views, Projects, Issues, Pages, Milestones, and Labels automation.

## Commands

## `devops gh api`

**Execute a GitHub API request with quota-derived spacing, rate-limit backoff, and optional caching. Agent callers are refused on mutating requests (POST, PATCH, PUT, DELETE) targeting repository settings, rulesets, secrets, organization settings, repository transfer, or deployment review (`pending_deployments`, `deployment_protection_rule`; `--dry-run` still previews the request). Issue, pull request, label, and workflow dispatch routes stay open.**

```bash
devops gh api [OPTIONS] <endpoint>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<endpoint>` | `string` | Yes | GitHub API endpoint (e.g. repos/:owner/:repo/issues) |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--method`, `-X` | `string` | - | HTTP method (GET, POST, PUT, DELETE, PATCH) |
| `--paginate` | `boolean` | - | Read every result page. The GitHub session reads each page of a REST GET, so each page counts as one request; gh keeps the other reads |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression |
| `--template`, `-t` | `string` | - | Format JSON output using a Go template |
| `--cache` | `boolean` | - | Cache response in-memory for subsequent reads |
| `--cache-ttl` | `float` | `15.0` | Cache TTL in seconds (default 15.0) |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh rate-limit`

**Display GitHub REST and GraphQL API rate limits, quotas, and reset countdowns.**

```bash
devops gh rate-limit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh status`

**Display GitHub published operational status, key components, and active incidents.**

```bash
devops gh status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Emit structured JSON service status summary |
| `--emit-telemetry` | `boolean` | - | Emit operational service status metrics over OpenTelemetry to Prometheus |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh app-token`

**Write an installation token of a GitHub App to a file with mode 0600, and print where and when GitHub ends it, never the token. GitHub ends the token after 1 hour, so run the command again before each run that uses it. --app renovate reads renovate.github_app_id (the App ID or the Client ID), renovate.github_app_installation_id and renovate.github_app_private_key.**

```bash
devops gh app-token [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--app` | `choice (renovate)` | - | The GitHub App whose settings give the token. |
| `--write` | `path` | - | The file that gets the token. The command replaces it, and the new file has mode 0600. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh metrics`

**Display comprehensive project metrics including release frequency, PRs, commits, CI pass rates, milestones, and roadmap Items.**

```bash
devops gh metrics [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--limit`, `-l` | `integer` | `10` | Number of recent releases to inspect |
| `--ci-limit` | `integer` | `50` | Number of recent CI workflow runs to inspect |
| `--milestone`, `-m` | `string` | - | Filter metrics to a specific milestone |
| `--repo`, `-R` | `string` | - | Target repository |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Emit structured JSON metrics report |
| `--emit-telemetry` | `boolean` | - | Emit project and velocity metrics over OpenTelemetry to Prometheus |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh label`

```bash
devops gh label COMMAND [ARGS]...
```

### `devops gh label list`

**List all labels defined in the remote repository.**

```bash
devops gh label list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh label sync`

**Synchronize repository labels with the workflow labels and the declarative YAML schema.**

```bash
devops gh label sync [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--file`, `-f` | `path` | `.github/labels.yml` | Path to declarative labels.yml file |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview label reconciliation without making changes |

### `devops gh label audit`

**Audit open pull requests for mandatory type/ and scope/ taxonomy labels.**

```bash
devops gh label audit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh milestones`

```bash
devops gh milestones COMMAND [ARGS]...
```

### `devops gh milestones list`

**List every milestone, by due date and then by number, with its issue completion rate.**

```bash
devops gh milestones list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--state`, `-s` | `string` | `all` | Milestone state filter (open, closed or all) |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh milestones status`

**Inspect detailed progress and issue health for a specific milestone.**

```bash
devops gh milestones status [OPTIONS] <name>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<name>` | `string` | Yes | The milestone's exact title, or its number when no milestone has that title. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh milestones close`

**Close the milestone with this title or number.**

```bash
devops gh milestones close [OPTIONS] <name>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<name>` | `string` | Yes | The milestone's exact title, or its number when no milestone has that title. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh milestones edit`

**Edit a milestone's title, description, state, or due date; fields left out stay as they are.**

```bash
devops gh milestones edit [OPTIONS] <name>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<name>` | `string` | Yes | The milestone's exact title, or its number when no milestone has that title. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--title`, `-t` | `string` | - | New milestone title |
| `--description`, `-d` | `string` | - | New milestone description |
| `--state`, `-s` | `string` | - | New state (open or closed) |
| `--due-date` | `string` | - | ISO due date (YYYY-MM-DD) |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh project`

```bash
devops gh project COMMAND [ARGS]...
```

### `devops gh project status`

**Inspect the declarative GitHub Projects v2 template structure and views.**

```bash
devops gh project status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |

### `devops gh project sync`

**Find or create the project board from its template, link it, create the fields it lacks, and reconcile Status and Priority on the cards already on it. Sync adds no issue or pull request to the board, and a pull request's progress shows on its issue's card. No roadmap job reads the board: labels hold an item's fields. Exits 1 when reconcile stops early.**

```bash
devops gh project sync [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` / `--no-dry-run` | `boolean` | - | Make no request and describe what a sync does. |
| `--reconcile-fields` / `--no-reconcile-fields` | `boolean` | `True` | Also reconcile Status and Priority on the cards already on the board, from issue and pull request state and labels. |

### `devops gh project reconcile`

**Reconcile Status and Priority on the cards already on the board, listing each change and its source; the board owns Status, and reconcile never writes Milestone, Value or Effort or adds a card. A planned value the board's field has no option for is refused before any write. A run that stops early (mutation budget, GraphQL quota or a failed write) says why and how many planned changes remain, and exits 1. Running it again continues from there: after the reset when the quota stopped it, and once the cause is fixed when a write failed.**

```bash
devops gh project reconcile [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--project-number`, `-n` | `integer` | - | GitHub Projects v2 board number |
| `--state`, `-s` | `string` | `all` | Filter issue/PR states (open, closed, all) |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Make no request, reads included, and list the requests a run makes. |
| `--plan` | `boolean` | - | Read the board and the repository and list the changes a run makes, making none. |

### `devops gh project link`

**Link a GitHub Project v2 board to the repository.**

```bash
devops gh project link [OPTIONS] <project_number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<project_number>` | `integer` | Yes | GitHub Projects v2 board number |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh project list`

**List available GitHub Projects v2 boards for user or organization.**

```bash
devops gh project list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--owner`, `-o` | `string` | - | Target user or organization |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh project audit`

**Audit the project board's views against the template.**

```bash
devops gh project audit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh project template`

**Display the raw GitHub Projects v2 declarative JSON template.**

```bash
devops gh project template [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |

### `devops gh project workflows`

```bash
devops gh project workflows COMMAND [ARGS]...
```

#### `devops gh project workflows list`

**List built-in project workflows, enabled statuses, and configuration links.**

```bash
devops gh project workflows list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--project-number`, `-n` | `integer` | - | GitHub Projects v2 board number |
| `--repo`, `-R` | `string` | - | Target repository |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Output findings or metrics as JSON. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh views`

```bash
devops gh views COMMAND [ARGS]...
```

### `devops gh views list`

**List all standardized GitHub Projects v2 views configured for this workspace.**

```bash
devops gh views list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |

### `devops gh views spec`

**Output JSON schema specification for all configured project views.**

```bash
devops gh views spec [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |

### `devops gh views sync`

**Synchronize standardized views with the remote GitHub Projects v2 board.**

```bash
devops gh views sync [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh views audit`

**Audit remote project views against standardized template specifications.**

```bash
devops gh views audit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `path` | - | Path to the project template JSON; defaults to .github/project-template.json at the repository root. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh pages`

```bash
devops gh pages COMMAND [ARGS]...
```

### `devops gh pages status`

**Inspect GitHub Pages deployment status, URL, build type, and HTTPS enforcement.**

```bash
devops gh pages status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pages verify`

**Verify that zensical.toml has the settings of the docs site and that docs/ holds Markdown pages.**

```bash
devops gh pages verify [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dir`, `-d` | `path` | `.` | Path to project root directory |

---

## `devops gh issue`

```bash
devops gh issue COMMAND [ARGS]...
```

### `devops gh issue list`

**List repository issues with search, JSON, jq, and limit options.**

```bash
devops gh issue list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--state`, `-s` | `string` | `open` | Issue state: open, closed, all |
| `--milestone`, `-m` | `string` | - | Filter by milestone |
| `--label`, `-l` | `string` | - | Filter by label |
| `--search`, `-S` | `string` | - | Search issues with query |
| `--json` | `string` | - | Output JSON with the specified fields |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression |
| `--template`, `-t` | `string` | - | Format JSON output using a Go template |
| `--limit`, `-L` | `integer` | `30` | Maximum number of issues to fetch |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue view`

**View one issue with comments, JSON, jq, or Go template options.**

```bash
devops gh issue view [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Issue number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--comments`, `-c` | `boolean` | - | View issue comments |
| `--json` | `string` | - | Output JSON with the specified fields |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression |
| `--template`, `-t` | `string` | - | Format JSON output using a Go template |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue create`

**Create a new issue with title, body or body file, milestone, and labels.**

```bash
devops gh issue create [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--title`, `-t` | `string` | - | Issue title |
| `--body`, `-b` | `string` | - | Issue description |
| `--body-file`, `-F` | `string` | - | Read body text from file |
| `--milestone`, `-m` | `string` | - | Target milestone |
| `--label`, `-l` | `string` | - | Taxonomy label (repeatable) |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue triage`

**Audit open issues for mandatory taxonomy labels, count open issues by label, and report those with no priority/* label as awaiting intake.**

```bash
devops gh issue triage [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue status`

**Show status of relevant issues via gh issue status.**

```bash
devops gh issue status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--json` | `string` | - | Output JSON with the specified fields |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression |
| `--template`, `-t` | `string` | - | Format JSON output using a Go template |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue edit`

**Edit an existing issue title, body, state, milestone, or taxonomy labels.**

```bash
devops gh issue edit [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Issue number to edit. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--title`, `-t` | `string` | - | New issue title. |
| `--body`, `-b` | `string` | - | New issue body text. |
| `--state`, `-s` | `string` | - | New state (open or closed). |
| `--milestone`, `-m` | `string` | - | New milestone title, or its number (e.g. 2026-11-05). |
| `--clear-milestone` | `boolean` | - | Remove milestone linkage from the issue. |
| `--add-label` | `string` | - | Taxonomy label to attach (repeatable). |
| `--remove-label` | `string` | - | Taxonomy label to detach (repeatable). |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh issue close`

**Close an open issue with its reason, completed or not planned. With --comment-file, the command posts the comment first, then closes the issue, so a failed close leaves the comment. It refuses a pull request and an issue that is already closed, because GitHub ignores a reason unless the state changes.**

```bash
devops gh issue close [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Number of the issue to close. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--reason` | `choice (completed|not-planned)` | - | Why the issue closes: completed, or not-planned for a rejected or superseded issue. |
| `--comment-file` | `filename` | - | File with the comment to post before the close, such as the evidence for a not-planned close. Give - to read it from standard input. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Make no request: print the requests a run makes, in order. |

### `devops gh issue comment`

**Post a comment on a GitHub issue.**

```bash
devops gh issue comment [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Number of the issue to comment on. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--body`, `-b` | `string` | - | Comment text to post. |
| `--body-file`, `-F` | `string` | - | Read comment text from a file (or - for stdin). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh run`

```bash
devops gh run COMMAND [ARGS]...
```

### `devops gh run list`

**List recent workflow runs for the repository or branch.**

```bash
devops gh run list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--limit`, `-n` | `integer` | `10` | Maximum number of items to return or display. |
| `--branch`, `-b` | `string` | - | Filter by branch |
| `--repo`, `-R` | `string` | - | Target repository |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh run view`

**View details and failure logs of a specific workflow run.**

```bash
devops gh run view [OPTIONS] <run_id>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<run_id>` | `integer` | Yes | Workflow run database ID. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--log-failed` | `boolean` | - | Display logs for failed jobs or steps in the workflow run. |
| `--log` | `boolean` | - | Display full execution logs for the workflow run. |
| `--job`, `-j` | `string` | - | Filter workflow run logs to a specific job ID. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh branch-protection`

**Manage classic branch protection policies; does not cover rulesets.**

```bash
devops gh branch-protection COMMAND [ARGS]...
```

### `devops gh branch-protection audit`

**Audit repository classic branch protection against declarative policy specification.**

```bash
devops gh branch-protection audit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--branch`, `-b` | `string` | - | Target specific branch for protection audit or synchronization. |
| `--policy-file`, `-f` | `path` | `.github/branch-protection.yml` | Path to declarative branch protection policy YAML file. |
| `--format` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Output findings or metrics as JSON. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh branch-protection sync`

**Synchronize repository classic branch protection against declarative policy specification.**

```bash
devops gh branch-protection sync [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--branch`, `-b` | `string` | - | Target specific branch for protection audit or synchronization. |
| `--policy-file`, `-f` | `path` | `.github/branch-protection.yml` | Path to declarative branch protection policy YAML file. |
| `--dry-run` | `boolean` | - | Preview branch protection synchronization without applying mutations |

---

## `devops gh secret`

**Seal GitHub Actions secrets into a repository or one of its environments, and list the repository secrets.**

```bash
devops gh secret COMMAND [ARGS]...
```

### `devops gh secret sync`

**Seal secrets from the OS keyring, HashiCorp Vault or a file with libsodium, and put them into the repository or, with --env, into one environment of it. No value shows in the output.**

```bash
devops gh secret sync [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--secret-names`, `-n` | `string` | - | Comma-separated list of secret names to synchronize. |
| `--repo`, `-R` | `string` | - | Target repository |
| `--env` | `string` | - | Put the secrets into this GitHub Actions environment of the repository, not into the repository secrets. |
| `--source`, `-s` | `string` | `keyring` | Source store for secrets to synchronize (keyring or vault). |
| `--from-file` | `filename` | - | Read the value of the one secret of --secret-names from this file, or from stdin to its end when the path is -. Every line and the last newline stay as the input has them. |
| `--vault-path` | `string` | `secret/devops` | Vault KV-v2 secret path when source is vault (default: secret/devops). |
| `--dry-run` | `boolean` | - | Preview secret synchronization without mutations |

### `devops gh secret list`

**List Actions secrets configured in the repository (names only, values are hidden).**

```bash
devops gh secret list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops gh pr`

```bash
devops gh pr COMMAND [ARGS]...
```

### `devops gh pr list`

**List pull requests with base targeting and review status.**

```bash
devops gh pr list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--state`, `-s` | `string` | `open` | Filter by state (open, closed, merged, all). |
| `--limit`, `-n` | `integer` | `30` | Maximum number of items to return or display. |
| `--search`, `-S` | `string` | - | Filter pull requests with search query. |
| `--head`, `-H` | `string` | - | Filter pull requests by head branch. |
| `--base`, `-B` | `string` | - | Filter pull requests by base branch. |
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr view`

**View details of a pull request.**

```bash
devops gh pr view [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--comments`, `-c` | `boolean` | - | View pull request comments. |
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr status`

**Show status of relevant pull requests.**

```bash
devops gh pr status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr checks`

**Check remote CI quality gate status on a pull request.**

```bash
devops gh pr checks [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr evidence`

**Post the check results of a pull request as one comment: the head commit, a table of the checks with their conclusion and link, the fail-to-pass run of a fix, and the skipped checks. Every number comes from GitHub. A new head commit updates the comment.**

```bash
devops gh pr evidence [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--attribution` | `string` | - | A paragraph for the end of the comment. Repeat the option for more. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr wait`

**Wait until the checks of a PR settle, then name every blocker of its merge.**

Wait until the checks of a PR settle, then name every blocker of its merge.

While a check runs or a Copilot review is active, it waits. Then it reports the blockers of
the merge-readiness verdict and of its review gate (requested changes, Copilot's review, an
approval of the head with --require-reviews). A merged or closed PR stops the wait at once.
Exit 0: ready, or merged; 1: a check failed or could not be read; 2: another blocker, or
closed without a merge; 3: the timeout passed first.

```bash
devops gh pr wait [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--interval`, `-i` | `integer` | `60` | Polling interval in seconds between check queries. |
| `--timeout`, `-t` | `integer` | `600` | Maximum time in seconds to wait for checks and reviews. |
| `--settle-timeout`, `-s` | `integer` | `60` | Grace period in seconds to allow Copilot review sessions to initialize. |
| `--require-reviews` / `--no-require-reviews` | `boolean` | `True` | Wait for active Copilot review sessions to conclude and check for unresolved threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr monitor`

**Wait until the checks of a PR settle, then name every blocker of its merge.**

Wait until the checks of a PR settle, then name every blocker of its merge.

While a check runs or a Copilot review is active, it waits. Then it reports the blockers of
the merge-readiness verdict and of its review gate (requested changes, Copilot's review, an
approval of the head with --require-reviews). A merged or closed PR stops the wait at once.
Exit 0: ready, or merged; 1: a check failed or could not be read; 2: another blocker, or
closed without a merge; 3: the timeout passed first.

```bash
devops gh pr monitor [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--interval`, `-i` | `integer` | `60` | Polling interval in seconds between check queries. |
| `--timeout`, `-t` | `integer` | `600` | Maximum time in seconds to wait for checks and reviews. |
| `--settle-timeout`, `-s` | `integer` | `60` | Grace period in seconds to allow Copilot review sessions to initialize. |
| `--require-reviews` / `--no-require-reviews` | `boolean` | `True` | Wait for active Copilot review sessions to conclude and check for unresolved threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr edit`

**Edit pull request base branch, title, body, or milestone.**

```bash
devops gh pr edit [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--base`, `-B` | `string` | - | Change the base branch for this pull request. |
| `--title`, `-t` | `string` | - | Set the new title. |
| `--body`, `-b` | `string` | - | Set the new body. |
| `--body-file`, `-F` | `filename` | - | Read the body text from file (or - for stdin). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--milestone`, `-m` | `string` | - | Set the milestone for this pull request. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr describe`

**Print the title and the body of the pull request that delivers an issue. The first line is the title, then a blank line, then the body.**

```bash
devops gh pr describe [OPTIONS] <issue>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<issue>` | `integer` | Yes | Number of the issue that the pull request closes. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--summary`, `-s` | `string` | - | Summary of the title, at most 60 characters (an emoji counts as two): what the change does. The command never cuts it. |
| `--why` | `string` | - | Text of the body: what the change does, and why. The section Why of the proposal when omitted. |
| `--attribution` | `string` | - | A paragraph for the end of the body, after the Change line. Repeat the option for more. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr create`

**Open a draft pull request, into the default branch unless --base names another.**

Open a draft pull request, into the default branch unless --base names another.

It opens the pull request from the branch of the checkout, or from the branch that --head
names. With --repo and --head, a checkout of one repository opens a pull request in another.
Every pull request opens as a draft. devops pr ready is the only way to mark it ready for
review. It sets the Status of the roadmap item the pull request closes to In Progress. It also
adds the labels that the Conventional Commit title gives, as intake does: fix(ai) gives type/bug
and scope/ai.

It opens nothing when the title or the body breaks the form of CONTRIBUTING.md section 4: a
Conventional Commit title with a summary of at most 60 characters (an emoji counts as two)
and a scope that .github/labels.yml declares, and a body that ends with Closes #\<issue\> and the
Change line, with at most 1,000 characters of text above Closes. devops pr describe builds a
title and a body in that form. The rules of the body apply where the base branch holds
openspec/config.yaml. In another repository, the command does not check the body.

```bash
devops gh pr create [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--title`, `-t` | `string` | - | Title for the item or entity. |
| `--body`, `-b` | `string` | - | Body or description text. |
| `--body-file`, `-F` | `filename` | - | Read the body text from file (or - for stdin). |
| `--base`, `-B` | `string` | - | Base branch of the pull request; the repository's default branch when omitted. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--head`, `-H` | `string` | - | Branch that holds the commits of the pull request; the branch of the checkout when omitted. Give it with --repo to open a pull request in another repository. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr ready`

**Mark a draft pull request as ready for review once draft readiness allows it.**

Mark a draft pull request as ready for review once draft readiness allows it.

It exits 1 for a refusal and 8 while a check runs. `gh pr checks` reads the checks. A head
commit with no check waits for one, unless the rules of the base branch require no check.
Then the command says so and marks the pull request ready with no --force. For an implement pull request, it names each unticked task
group. Every other blocker of the merge-readiness verdict prints as a warning. --force skips
the readiness check. It sets the Status of the roadmap item the pull request closes to In
Review.

```bash
devops gh pr ready [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--monitor`, `-m` | `boolean` | - | Automatically transition to monitoring checks and reviews after marking ready. |
| `--force`, `-f` | `boolean` | - | Bypass failing check verification and force ready status |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr diff`

**View diff of a pull request.**

```bash
devops gh pr diff [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--color` | `string` | `auto` | Whether to colorize diff (always, never, auto). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr close`

**Close a pull request.**

```bash
devops gh pr close [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--comment`, `-c` | `string` | - | Comment text to include when closing the pull request. |
| `--delete-branch`, `-d` | `boolean` | - | Delete remote topic branch upon closing. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr comment`

**Post a comment on a pull request.**

```bash
devops gh pr comment [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--body`, `-b` | `string` | - | Comment text to post. |
| `--body-file`, `-F` | `string` | - | Read comment text from a file (or - for stdin). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr check-readiness`

**Validate PR merge readiness: conflicts, draft state, checks, review threads, grounding
and draft readiness.**

Validate PR merge readiness: conflicts, draft state, checks, review threads, grounding
and draft readiness.

Grounding applies where the base holds openspec/changes/. The PR targets the default branch.
It closes exactly one issue, an open issue of its own repository that holds a priority/*
label: a roadmap item. GitHub closes that issue when the PR merges. The PR
adds openspec/changes/archive/\<date\>-\<issue\>-\<slug\>/, which uv run devops openspec archive
writes for that issue's change. Only that archive writes openspec/specs/ and
openspec/changes/archive/. An implement pull request must have every task group ticked.

```bash
devops gh pr check-readiness [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | PR number to verify (defaults to current branch PR) |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--allow-draft` | `boolean` | - | Report a draft pull request as ready; GitHub still refuses to merge one. |
| `--allow-pending-checks` | `boolean` | - | Treat checks that are still running as acceptable rather than blocking. |
| `--allow-blocked-state` | `boolean` | - | Allow mergeable_state 'blocked' (e.g. when executing within CI while checks/approvals are pending) |
| `--auto-resolve` | `boolean` | - | Automatically resolve review discussion threads that have received a reply from someone other than the thread opener. |
| `--allow-replied-threads` | `boolean` | - | Treat review discussion threads that have received a reply from someone other than the thread opener as addressed rather than blocking. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr update`

**Merge the base branch into a pull request only when a required check failed on its head.**

```bash
devops gh pr update [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Number of the pull request to update. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--expected-head-sha` | `string` | - | Expected SHA of the pull request's HEAD ref for optimistic locking. |
| `--dispatch-ci` | `boolean` | - | Dispatch the ci.yml workflow on the head branch after updating. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr hardening-report`

**Audit merged defect pull requests for guardrail additions to declared hardening surfaces.**

```bash
devops gh pr hardening-report [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--pr` | `integer` | - | Audit a specific pull request by number. |
| `--fail-on-missing` | `boolean` | - | Exit with non-zero exit code if hardening is missing on any audited defect pull request. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--limit`, `-n` | `integer` | `100` | Maximum number of merged PRs to inspect |
| `--format`, `-f` | `string` | `table` | Output format (table, json) |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops gh pr threads`

```bash
devops gh pr threads COMMAND [ARGS]...
```

#### `devops gh pr threads list`

**List PR review discussion threads, file locations, and comments.**

```bash
devops gh pr threads list [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--unresolved-only`, `-u` | `boolean` | - | Filter to display only unresolved review discussion threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

#### `devops gh pr threads reply`

**Post an in-thread reply to a PR review discussion thread.**

```bash
devops gh pr threads reply [OPTIONS] <thread_id> <body>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_id>` | `string` | Yes | Review thread GraphQL ID (e.g. PRRT_...). |
| `<body>` | `string` | Yes | Reply message text to append directly to the review thread. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

#### `devops gh pr threads resolve`

**Programmatically mark one or more PR review discussion threads as resolved.**

```bash
devops gh pr threads resolve [OPTIONS] <thread_ids>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_ids>` | `string` | Yes | One or more review thread GraphQL IDs to resolve. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--without-reply`, `-w` | `boolean` | - | Force resolution of review threads even if they lack a reply from someone other than the thread opener. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

#### `devops gh pr threads unresolve`

**Reopen a previously resolved PR review discussion thread.**

```bash
devops gh pr threads unresolve [OPTIONS] <thread_id>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_id>` | `string` | Yes | Review thread GraphQL ID (e.g. PRRT_...). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

#### `devops gh pr threads resolve-all`

**Resolve all or replied review discussion threads for a pull request.**

```bash
devops gh pr threads resolve-all [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--only-replied` / `--all` | `boolean` | `True` | Only resolve threads that have received a reply from someone other than the thread opener. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---
