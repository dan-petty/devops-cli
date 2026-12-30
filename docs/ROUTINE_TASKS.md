# Routine tasks, order, frequency & methodology — devops-cli

This document serves as the authoritative operational manual for developers, maintainers, and AI agents contributing to `devops-cli`. It defines the exact **order of operations**, **execution frequency**, and **engineering methodology** across all routine maintenance, development and security workflows. The shared release workflow (`release.yml`) enables auto-merge on the release pull request unless `hold-release` is set, or a person merges it: [`RELEASE_CYCLE.md`](../RELEASE_CYCLE.md) tells how.

---

## 1. engineering principles & methodology

All routine operations in `devops-cli` adhere to six core engineering tenets:
1. **Deterministic Execution**: Workflows run through standardized CLI commands (`pre-commit`, `make`, `devops docs`, `uv`) to guarantee reproducible outcomes across local DevContainers and GitHub Actions CI.
2. **Zero-Plaintext Credentials**: No token is stored in git, configuration or logs. Tokens (GitHub, OpenAI, Claude, Grafana, ArgoCD) come from a secret store. Examples are the OS Keyring (`devops config set`, Python `keyring`), the credential store of the owning tool and a Kubernetes Secret in the cluster.
3. **Strict Quality Assurance**: Changes must pass every hook of `.pre-commit-config.yaml` and every test before merging ([`SDLC.md`](SDLC.md), Phase 4, lists them).
4. **Target Branch & Non-Merge Policy**: Every topic PR targets `main`, and nobody pushes to `main`. Only a person merges a pull request ([`AGENTS.md`](../AGENTS.md)).
5. **Dynamic Documentation Freshness**: Command matrices, CLI reference guides, and FastMCP schemas are generated dynamically through code introspection (`devops docs generate`) and verified in CI (`devops docs check`).
6. **Mandatory Defect Incident Tracking (Zero Unrecorded CLI Errors/Warnings)**: Whenever a CLI command produces an unhandled error, subcommand failure, crash, diagnostic warning, or unexpected behavior, agents and maintainers must first search the open issues (`devops gh api "search/issues?q=repo:<owner>/<repo>+is:issue+is:open+<check or error text>"`) and, when one covers the defect, comment there with the new evidence and file nothing. Else they must promptly file it as a candidate (`devops roadmap intake --title "fix(<scope>): …" --body-file <file> --confirm`), in the shape of the standardized bug report template. Intake checks it for a duplicate, labels its type, Status, Value, Effort and Priority, and puts it in the backlog; adjust labels or set a milestone with `devops gh issue edit` afterward if needed. [`SDLC.md`](SDLC.md), Phase 1, Roadmap & Backlog Synchronization, gives the rules of a filed candidate.


---

## 2. master routine tasks matrix

The following matrix categorizes all project routine tasks by operational layer, defining their exact sequence, cadence, and verification criteria:

| Operational Cadence | Routine Task | Sequence Order | Primary Command(s) | Methodology & Scope | Success Verification Gate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Inner Loop (Daily / Per Edit)** | Task Grounding | Step 1 | `devops gh issue triage` && `devops roadmap intake` | Verify the labels of the issue, or file the work through intake | Task grounded in an open issue with a `priority/*` label |
| **Inner Loop (Daily / Per Edit)** | Dependency Synchronization | Step 2 | `uv sync` | Synchronizes virtual environment with `uv.lock` | Clean exit; all dependencies resolved |
| **Inner Loop (Daily / Per Edit)** | Constant & Config Placement | Step 3 | Manual / Refactor | Put each table beside its one owner, and in `config/` once a second package imports it; put messages in `lang/en/` | No hardcoded string literals in command code |
| **Inner Loop (Daily / Per Edit)** | Targeted Linting & Formatting | Step 4 | `uv run ruff check --fix <file>` | Fast focused linting on modified files | `ruff check` reports 0 errors |
| **Inner Loop (Daily / Per Edit)** | Targeted Type Checking | Step 5 | `uv run mypy --strict <file>` | Strict type validation on modified modules | 0 type errors across modified files |
| **Inner Loop (Daily / Per Edit)** | Targeted Unit Testing | Step 6 | `uv run pytest -n 4 <test-file>` | Fast isolated testing of active features/fixes | Targeted tests pass |
| **Inner Loop (Daily / Per Edit)** | Telemetry, Log & CLI Output Review | Step 7 | `devops telemetry status` / log inspection | Inspect CLI command outputs, `.data/logs/`, metrics, and tracing spans for performance bottlenecks, misconfigurations, and warnings | Clean logs, no warnings, nominal latencies |
| **Final Pre-Commit / Pre-PR** | Documentation Sync | Step 1 | `uv run devops docs generate` | CLI introspection, the command group pages, the command matrix of `docs/CLI_REFERENCE.md`, and code-span path verification across hand-written docs | `uv run devops docs check` passes |
| **Final Pre-Commit / Pre-PR** | Full Parallel Test Suite | Step 2 | `uv run pytest` | Complete parallel test run (`addopts`' `-n logical --dist worksteal`) | All tests pass |
| **Final Pre-Commit / Pre-PR** | Full CI Validation Suite | Step 3 | `make lint` and `make test` | Runs the hooks and the tests by hand, when you want them before the push. The required checks of CI gate the merge | Each hook and each test passes |
| **Final Pre-Commit / Pre-PR** | Observability, Log & Trace Audit | Step 4 | `devops telemetry status` / `.data/logs/` | Audit CLI command outputs, application logs, metrics, and OpenTelemetry tracing data for performance issues and misconfigurations | Zero unhandled exceptions or warnings in logs/spans |
| **Feature / PR Lifecycle** | Branch Creation | Step 1 | `devops repos worktrees add <issue> --type <type> --slug <slug>` | Dedicated worktree and topic branch off the fetched `origin/main`, named as [CONTRIBUTING.md](../CONTRIBUTING.md#5-naming) says; the command takes over a staged branch that the App pushed for the issue, and refuses an issue that a worktree or any other pushed branch already holds | Clean worktree based on `origin/main` |
| **Feature / PR Lifecycle** | PR Submission | Step 2 | `devops pr create --title "<type>(<scope>): <summary>"` | Opens a draft PR into `main` per [CONTRIBUTING.md](../CONTRIBUTING.md#pull-request-life-cycle); the title becomes the changelog line | Draft PR opened with Conventional Commit title |
| **Feature / PR Lifecycle** | Taxonomy Linking | Step 3 | `devops gh label audit` | Audits open PRs for mandatory `type/*` and `scope/*` labels | Zero taxonomy audit findings |
| **Feature / PR Lifecycle** | PR Monitoring & Review Resolution | Step 4 | `devops pr monitor --allow-draft --no-require-reviews <pr_number>`, then `devops pr ready <pr_number>` | Monitors checks, resolves trusted review threads, and marks ready per [CONTRIBUTING.md](../CONTRIBUTING.md#pull-request-life-cycle) | Done: ready, `devops pr monitor` exits 0, no open review threads |
| **Feature / PR Lifecycle** | AI Code Review | Step 5 | `devops ai review branch <name> --dry-run` | Automated review and group analysis | Findings inspected in `.data/reviews/` |
| **Feature / PR Lifecycle** | Human Squash Merge | Step 6 | GitHub web UI (a person) | Maintainer squash-merges the approved PR into `main` | PR merged and topic branch deleted |
| **Feature / PR Lifecycle** | Remote Branch Audit & Pruning | Step 7 | `git fetch --prune origin` | Prunes merged, closed, or superseded remote tracking branches | Zero orphan remote branches on origin |
| **Release (automatic)** | Release Pull Request Merge | On push to `main` | `release.yml`, or a person in the GitHub web UI | The shared release workflow enables auto-merge on the release-please pull request unless `hold-release` is set; `Tests on Main` checks `release_files`; a person can merge it at any time or hold it with `hold-release`. `release.yml` then publishes. Agents have no step ([`RELEASE_CYCLE.md`](../RELEASE_CYCLE.md)) | GitHub release, tag, packages and images published |
| **Security & Audits** | Dependency Security Audit | Weekly | `uv run pre-commit run uv-audit --hook-stage manual --all-files` and `uv run pre-commit run osv-scanner --hook-stage manual --all-files` | Scans installed packages, the root `package-lock.json` of the Node tools and `web/docs-site/package-lock.json` for known vulnerabilities | 0 known vulnerabilities |
| **Security & Audits** | Ignore Entry Renewal | Daily / Pre-PR | `uv run devops scan report` | Lists ignore entries ending within 3 days (`Ignore entries ending soon`), exits `1` when an entry ends within 1 UTC day or has ended, and renews or drops each before its end date, as [SECURITY.md](../SECURITY.md#a-finding-with-no-fix) says | No entry is past its date; the image scans and the audit pass |
| **Security & Audits** | Sandbox Exception Review | On or after each `Reviewed` date | Inspect `SECURITY.md` control table and comment on the tracking issue | On or after the `Reviewed` date of a row in [SECURITY.md](../SECURITY.md#dedicated-development-resources-and-sandboxes), an agent re-checks the evidence, comments on the tracking issue with the row, the date, and the owner decision (renew to a named date or remove the exception), and does not renew the exception itself | Every due row has a fresh owner-decision comment on its tracking issue; no agent renews a `Reviewed` date |
| **Security & Audits** | Static Security Scan (SAST) | Commit / Weekly | `uv run ruff check --config pyproject.toml .` and `uv run devops scan report` | Static security scan for code vulnerabilities | 0 Ruff `S` issues; `devops scan report` shows 0 Bandit medium/high issues and no warning about `bandit` |
| **Security & Audits** | Kubernetes Manifest Scans | Per Manifest Change | `devops k8s lint k8s/devops` / `devops k8s check-deprecated k8s/devops` / `devops scan trivy <dir> --type config` | Validates manifests against K8s security best practices (cluster health: `devops k8s audit`) | Zero deprecated APIs or misconfigurations |
| **Security & Audits** | Codebase Deduplication & Invariant Audit | Weekly / Pre-PR | `uv run ruff check --config pyproject.toml .` && `uv run pytest -n 4 tests/invariants/test_architectural_invariants.py tests/commands/test_ruff_complexity_cap.py` | Ruff `C901` and `PLR1702` enforce complexity and nesting caps from `pyproject.toml` ([Quality limits](../CONTRIBUTING.md#quality-limits)); the tests hold their configuration, the `C901` marker ceiling and shared helper adoption | Zero invariant violations |
| **Observability & Diagnostics** | Command Output, Logs, Metrics & Trace Audit | Continuous / On Execution | `devops telemetry status` / `devops telemetry logfire` | Comprehensive review of command outputs, application logs (`.data/logs/`), metrics, and tracing spans for latency, misconfigurations, and warnings | Nominal latencies, zero unhandled errors/warnings |
| **Observability & Diagnostics** | Daily Gateway Failure Rollup | Daily (`15 1 * * *`) | `devops ai gateway rollup` / `devops store ls gateway-failures` | Roll up daily LiteLLM gateway deployment failures by model group and error class into `s3://reports-private/gateway-failures/` ([`gateway-rollup.md`](runbooks/gateway-rollup.md)) | Daily object present at `gateway-failures/dt=<YYYY-MM-DD>/rows.json` |
| **Workspace & Sync** | DevContainer Lifecycle Hooks | Daily / On Start | `devops devcontainer run-lifecycle --post-start` | Cross-platform container initialization tasks | All lifecycle tasks complete successfully |
| **Workspace & Sync** | Multi-Repo Synchronization | Daily / On Demand | `devops repos sync` / `devops repos list` | Pulls upstream changes across all managed repos | All repositories up to date |
| **Workspace & Sync** | GitHub Pages Publishing & Readiness Audit | Pre-PR | `devops gh pages status` / `devops gh pages verify` | Inspects live publishing health, HTTPS enforcement, and validates `zensical.toml`, the site settings that the site build reads, and `docs/` | Clean verification; HTTPS strictly enforced |
| **Workspace & Sync** | GitHub Issues Lifecycle & Triage Audit | Daily / Pre-PR | `devops gh issue triage` / `devops gh issue status` | Audits open issues for mandatory taxonomy labels (`type/*`, `scope/*`) and a `priority/*` label, and reports those with no `priority/*` label as awaiting intake | Zero untriaged open issues; `devops roadmap intake` clears those awaiting intake |
| **Workspace & Sync** | SSH Keys & Host Audit | On Demand | `devops ssh status` / `devops ssh audit` | Validates ED25519 keys, permissions, and GitHub keys | No keys past rotation_days |
| **Workspace & Sync** | Roadmap Implement Job (Service) | Every 7 minutes (row `implement`) | `kubectl -n devops get jobs -l implement-repo` / `devops roadmap implement --repo <owner/name> --item <number> --confirm` | The Service makes one runner Job per repository at a time for a Staged or Planned item, reports each Job that ended on its item, and sets Blocked on an item whose Job left it eligible, then clears that stop on a retry or on a continuation of a Job with no result, and clears a stop at the plan pull request when the plan merges | No Job ends without a comment on its item; no item runs twice after a failed Job until a person comments `implement: retry`, or the Service continues a Job with no result (at most `roadmap.implement.continuations_per_item` times) |
| **Process** | Standards Pass | After a batch of decided workflow changes | `devops pr create` (one documents pull request) | Put each rule that people and agents can follow now in its owning document ([`AGENTS.md`](../AGENTS.md), Where to look). Text about a feature that is not built goes into the pull request of that feature. Each tracker gets one comment that lists the documents that its children must change | Each rule is in one document, and no document states a feature that `main` does not have |
| **Process** | Weekly Decision Routine | Weekly | `devops roadmap intake` / `devops brain gate` / `devops roadmap eval grades --window 7d` | An agent files each unrecorded owner decision claim, lists the open decision conflicts and files the planned items of curate. It also keeps the conditional items of tracker #4624. [Cadence F](#cadence-f-weekly-decision-routine) gives the steps | Each claim has a docs item or stays local. The weekly counts are in one comment on #4624. No run files more than 2 items a day |
| **Process** | [Review Rounds Task (Service)](../.github/recurring-tasks/review-rounds.md) | Weekly, Monday 05:20 UTC | `devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/recurring-tasks.yml/dispatches -f ref=main -f 'inputs[task]=review-rounds'` | The workflow `recurring-tasks.yml` creates a `type/task` item, and the [task job](roadmap/task.md) counts the extra review rounds of the last 7 days and gives their causes | The evidence comment has the count of each cause, and at most one new issue |
| **Process** | [Repairs After Review Task (Service)](../.github/recurring-tasks/repairs-after-review.md) | Weekly, Monday 05:20 UTC | `devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/recurring-tasks.yml/dispatches -f ref=main -f 'inputs[task]=repairs-after-review'` | The same workflow and job list the repairs of pull requests that merged with a clean verdict, and what the reviews missed | The evidence comment has one row for each repair, and at most one new issue |
| **Process** | [Models and Tools Task (Service)](../.github/recurring-tasks/models-and-tools.md) | Monthly, day 1 at 05:40 UTC | `devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/recurring-tasks.yml/dispatches -f ref=main -f 'inputs[task]=models-and-tools'` | The same workflow and job look for new models and maintained tools that are worth a trial. The task runs no model | The evidence comment names at most two trials, and no new issue |


---

## 3. detailed Workflow methodologies

### Cadence a: inner loop (Test-First iterative feature development)

The Inner Development Loop follows a strict **Test-First Development (TDD)** methodology. Author tests first as living specifications of intended functionality before writing implementation code. Run targeted tests and linters for immediate feedback; do NOT run the full test suite during this inner loop.

```mermaid
flowchart TD
    A[Requirement / Feature Goal] --> B[1. Project Planning & Task State Setup]
    B --> C[2. uv sync Dependencies]
    C --> D[3. Place Constants & Defaults]
    D --> E[4. Write Tests First in tests/test_*.py]
    E --> F[5. Implement Feature Code in src/]
    F --> G[6. ruff check & format modified files]
    G --> H[7. mypy target files]
    H --> I[8. pytest target test file]
```

#### Step-by-Step order:
1. **GitHub Project Bootstrap, Issue Grounding & Task State Setup**:
   - **Inspect the Triage Queue**: Read the triage queue with `devops gh issue triage` (or FastMCP `gh_issue_triage`). The labels of each issue hold its state, so this step does not read the project board.
   - **Ground Requirement in a GitHub Issue**: Every feature, bug fix, or refactor must map to an open issue that is a roadmap item: it holds a `priority/*` label.
     - If a matching issue exists: link the task to it and verify its taxonomy labels.
     - Without a matching issue: **FILE THE TASK AS A CANDIDATE** (`devops roadmap intake --title "<conventional title>" --body-file <file> --confirm` or FastMCP `roadmap_intake` with `mode="confirm"`). Intake files it (including possible duplicates for an agent or a person to close with `devops gh issue close`), labels its type, Status, Priority, Value and Effort, and puts it in the backlog; update labels or assign a milestone with `devops gh issue edit` afterward if needed.
   - Plan the item as an OpenSpec change, `openspec/changes/<issue>-<slug>/` ([`openspec/config.yaml`](../openspec/config.yaml)). The labels of the issue hold the Status of the item, and the change folder holds none.
2. **Sync Dependencies (`uv sync`)**: Always ensure `.venv` is aligned with `uv.lock` before starting work.
3. **Place Constants, Config & Defaults**:
   - Put configuration options and environment variable schemas in [`src/devops_cli/config/settings.py`](../src/devops_cli/config/settings.py).
   - Put a constant, regex, protocol string, timeout or numeric default beside its one owner. Move it to [`src/devops_cli/config/constants.py`](../src/devops_cli/config/constants.py) or [`src/devops_cli/config/defaults.py`](../src/devops_cli/config/defaults.py) only when a second package imports it ([CONTRIBUTING.md](../CONTRIBUTING.md), "Closed Lists and Standard Parsers").
   - Put user-facing messages, summaries, and error logs in [`src/devops_cli/lang/en/`](../src/devops_cli/lang/en/).
4. **Leverage Shared Domain Helpers & Declarative Frameworks**:
   - Before writing ad-hoc subprocess calls, path containment checks, binary verification, or secret sanitization, always leverage the shared helper ecosystem:
     - `devops_cli.core.binaries.check_binary` / `require_binary` for external tool checks.
     - `devops_cli.core.paths.safe_resolve_subpath` for filesystem containment and traversal prevention.
     - `devops_cli.core.process.run_subprocess` and `devops_cli.core.serialization.extract_json_block` for robust JSON subprocess handling.
     - `devops_cli.security.sanitizer.mask_secrets` for credential masking.
     - `devops_cli.dry_run.decorator.dry_run_command` for state-mutating command dry-runs.
     - `devops_cli.security.base.BaseSecurityScanner` for security linters.
5. **Write Tests First (Living Functional Specification)**:
   - Write the tests that state the intended behaviour, edge cases and error conditions before the code, following [`docs/TESTING.md`](TESTING.md) for where they go, what they may double and what they assert.
6. **Implement Feature Logic**:
   - Author clean, concise, domain-driven implementation code in `src/` specifically to satisfy the pre-written tests with zero extraneous boilerplate.
7. **Format & Lint Target Files**:
   ```bash
   uv run ruff check --fix <modified_paths>
   uv run ruff format <modified_paths>
   ```
8. **Verify Static Types for Target Files**:
   ```bash
   uv run mypy --strict <modified_paths>
   ```
9. **Run Targeted Unit Tests**:
   ```bash
   uv run pytest -n 4 tests/test_<feature>.py -k <test_name>
   ```
10. **Review CLI Command Outputs, Application Logs, Metrics & Tracing Data**:
   - Actively inspect terminal command outputs, application logs (under `.data/logs/`), metrics, and distributed tracing spans (`@trace_span` / Logfire / OpenTelemetry) emitted during execution.
   - Check for performance regressions, latency bottlenecks, misconfigurations, unhandled exceptions, and deprecation or diagnostic warnings.
   - If any error or warning is discovered, immediately file a tracking issue per Tenet 6 and resolve before proceeding.

---

### Cadence a (final stage): Pre-Commit / Pre-PR validation

Executed at the final stage of work after all iterative feature modifications and targeted tests pass:

1. **Regenerate Documentation & Check Freshness**:
   ```bash
   uv run devops docs generate
   uv run devops docs check
   ```
2. **Optional: Run the Full Local CI Validation Suite by Hand**: The pre-push hook runs only the fast static checks, and the required checks of CI gate the merge ([`docs/SDLC.md`](SDLC.md), Phase 4).
   ```bash
   make lint
   make test
   ```
3. **Audit Observability, Telemetry & Application Logs**:
   - Review execution durations, OpenTelemetry spans, metric gauges, and application log output generated during test runs and CLI executions.
   - Verify absence of performance bottlenecks, resource leaks, configuration warnings, or suppressed exceptions.
4. **Validate GitHub Governance, Pages Readiness & Issues Triage**:
   - Verify the syntax and the required keys of `zensical.toml`, the one file of site settings that the site build reads, and that `docs/` holds Markdown pages, with `devops gh pages verify`. Build the site with `devops docs site build --strict`.
   - Audit open issues for mandatory taxonomy labels (`type/*`, `scope/*`) and a `priority/*` label via `devops gh issue triage`, and run `devops roadmap intake` for those it reports as awaiting intake.
   - Inspect issue portfolio distribution via `devops gh issue status`.


---

### Cadence b: feature & pull request lifecycle

Executed for every new feature, bug fix, refactor, or documentation update.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Agent
    participant Git as Git Repo
    participant Hub as GitHub (main)
    participant CI as GitHub Actions
    actor Maintainer as Human Maintainer

    Dev->>Git: devops repos worktrees add <issue> --type <type> --slug <slug>
    Dev->>Git: Code, Test, Format, make lint
    Dev->>Hub: git push -u origin <branch>
    Dev->>Hub: devops pr create (opens a draft into main)
    Hub->>CI: Trigger CI Validation
    CI-->>Hub: CI Checks Pass (Green)
    Dev->>Hub: Push additional fixes if needed (git push)
    Dev->>Hub: devops pr ready <pr_number>
    Maintainer->>Hub: Review & squash-merge in the web UI
```

#### Rules & methodology:
[`CONTRIBUTING.md`](../CONTRIBUTING.md#pull-request-life-cycle) owns the full pull request life cycle (draft, monitor, ready, done, and final report), and sections 4 and 5 hold the title, body, commits, and names. [`docs/SDLC.md`](SDLC.md), Phase 6, holds the branch, required-check, release, and `tuicr` review rules. This cadence does not repeat them.

---

### Cadence c: releases (a scheduled merge)

release-please opens and updates the release pull request, and the shared release workflow (`release.yml`) enables auto-merge unless a person holds it with `hold-release`. [`RELEASE_CYCLE.md`](../RELEASE_CYCLE.md) is the procedure, and this cadence does not repeat it.

---

### Cadence d: security, vulnerability & dependency audits

Executed weekly, or when dependencies are updated.

#### 1. dependency vulnerability audit (`uv audit`, `osv-scanner`)
- **Frequency**: Weekly & in every CI run.
- **Methodology**: Scans packages in `uv.lock` against Open Source Vulnerabilities (OSV) database, and the root `package-lock.json` of the Node tools and `web/docs-site/package-lock.json` of the docs site against the OSV database via `osv-scanner`, without installing them.
- **Command**: `uv run pre-commit run uv-audit --hook-stage manual --all-files`, or `uv audit` and `osv-scanner scan source --lockfile package-lock.json --lockfile web/docs-site/package-lock.json`.
- **Ignore entries**: An entry in an ignore file (`.trivyignore.yaml`, `osv-scanner.toml`) expires by itself, and the scan fails on its expiry date. Before the date, renew or drop the entry as [SECURITY.md](../SECURITY.md#a-finding-with-no-fix) says. This document does not repeat that rule.

#### 2. static application security testing (SAST - Ruff `S` and `devops scan report`)
- **Frequency**: Pre-commit (`ruff-check`) and on demand (`devops scan report`).
- **Methodology**: Analyzes AST for common security pitfalls (unsafe subshell calls, hardcoded passwords, weak crypto).
- **Scope**: Ruff `S` rules (plus explicit preview import rules `S401`-`S403`, `S405`-`S409`, `S411`-`S413`, and `S415`) run on `src/` and `tests/` at commit time (#11113). `S404` and `S603` are ignored repo-wide, `S105` is ignored in `src/devops_cli/lang/en/*.py`, and Bandit's low-severity rules are ignored in `tests/**`. `devops scan report` still reads `.bandit` and honors `# nosec` markers.
- **Command**: `uv run ruff check --config pyproject.toml .`, or `uv run devops scan report`.
- **Result**: With no finding, `devops scan report` names the scanners that ran. It warns about each scanner that failed, is not installed or has a coverage gap. When no scanner ran, it says that nothing was checked. None of these texts changes the exit code: `--fail-on` and the ignore entries decide it.

#### 3. Kubernetes & IaC security scans
- **Frequency**: Whenever `k8s/devops/` manifests are modified. dan-petty/homelab scans the manifests of its environment tree in its own CI.
- **Methodology**: Uses Kube-linter, Pluto (deprecated API versions), Polaris (cluster best practices), and Trivy (misconfigurations and vulnerabilities).
- **Commands**:
  ```bash
  devops k8s lint k8s/devops
  devops k8s check-deprecated k8s/devops
  devops scan trivy k8s/devops --type config
  ```
- **Result**: `devops k8s lint` and `devops k8s check-deprecated` exit `1` on a finding, when their tool did not run, and when it found no Kubernetes object.

#### 4. SSRF guardrails & OS keyring audit
- **Methodology**: Every HTTP client is built by `devops_cli.http.entry` and checked at the connect: untrusted URLs at the public level, configured services at loopback (private once `ai.allow_private_network` is set), internal infrastructure at private. Kept pre-flight checks (Qdrant, kubectl manifest apply, container engine endpoint, config init wizard) call `vet_addresses` directly at their level. Cloud metadata endpoints are always rejected; other link-local addresses only at the public and loopback levels.

#### 5. AI code review verification, feedback export & Self-Improvement loop
- **Frequency**: After running AI code reviews or before PR approval.
- **Methodology**:
  1. Inspect structured review findings across sessions:
     ```bash
     devops ai review findings --session <session-id>
     ```
  2. Record evaluation verdicts:
     - An automated review pipeline verifies no finding of its own; an agent evaluating findings or a person verifies or invalidates each finding with specific rationale:
     ```bash
     devops ai review verify <session-id> --index 1 --status INVALIDATED --reason "False positive on valid exception tuple"
     ```
  3. Append the verdicts to the feedback dataset for prompt tuning, DPO alignment, and model calibration:
     ```bash
     devops ai review export-feedback --status ALL
     ```
  4. Continuous Self-Improvement Loop:
     - Regularly analyze the feedback dataset, `.data/feedback_dataset.jsonl` (`data.feedback_dataset_path`), to identify recurring false positives; record each as a `[[suppressions]]` entry in `.devops/review.toml` with a reason and an expiry, or refine the persona domain prompts (`devsecops`, `architect`, `auditor`, `pm`, `qa`).

---

### Cadence e: workspace & infrastructure synchronization

Executed on workspace initialization (DevContainer startup) or on-demand.

#### 1. DevContainer lifecycle hooks
- **Frequency**: On container creation (`postCreateCommand`) and container startup (`postStartCommand`).
- **Methodology**: Runs the Python lifecycle engine: bootstraps missing tools and the keyring, configures shell history/completion, git defaults and SSH commit signing, kubeconfig, and pre-commit hooks.
- **Commands**:
  ```bash
  devops devcontainer run-lifecycle --post-create
  devops devcontainer run-lifecycle --post-start
  ```

#### 2. Multi-Repository synchronization
- **Frequency**: Daily or before multi-repo reviews.
- **Methodology**: Discovers all configured git repositories in workspace, pulls latest commits from tracked remotes, and reports branch statuses.
- **Commands**:
  ```bash
  devops repos sync
  devops repos list
  ```

#### 3. SSH key & host security audit
- **Frequency**: On-demand / Monthly.
- **Methodology**: Lists the managed SSH keys of the project prefix with age and rotation status (`devops ssh audit`/`list`, or `--all` for the keys of all projects) and shows the active key and days until rotation (`devops ssh status`). The `agent` container of the runner Jobs of the infra rows reads the infra SSH key of Secret `devops/infra-ssh-key` at `/home/devops/.ssh/id_ed25519`, through `ANSIBLE_SSH_PRIVATE_KEY_FILE`, and no other container or row mounts it (#9286).
- **Commands**:
  ```bash
  devops ssh status
  devops ssh audit
  ```

#### 4. GitHub governance, pages & issues auditing
- **Frequency**: Pre-PR or On-Demand.
- **Methodology**:
  - Validates GitHub Pages deployment health and verifies local publishing assets (`zensical.toml` and `docs/`).
  - Audits live open issues for missing taxonomy labels (`type/*`, `scope/*`) or a missing `priority/*` label. See [`SDLC.md`](SDLC.md), Phase 1, Status Lives on GitHub.
- **Commands**:
  ```bash
  devops gh pages status
  devops gh pages verify
  devops gh issue triage
  devops gh issue status
  ```

#### 5. Roadmap implement Job (Runner)
- **Frequency**: Continuous. The Service's row `implement` is due every 7 minutes ([docs/CLUSTER.md](CLUSTER.md#roadmap-service), Roadmap service step 16).
- **Methodology**: The Service makes one runner Job for the first Staged or Planned item of a repository, and makes no second Job while one runs. [docs/CLUSTER.md](CLUSTER.md#runner-jobs), Runner Jobs, gives the image, the size, the deadline, the Role and the guarantees. [ROADMAP_WORKFLOW.md](ROADMAP_WORKFLOW.md), The stop and retry path, gives the stops and the retries.
- **Commands**:
  ```bash
  kubectl -n devops get jobs -l implement-repo
  kubectl -n devops logs job/<name> --all-containers --prefix
  kubectl -n devops logs -f job/<name> -c agent
  devops roadmap implement --repo <owner/name> --item <number> --dry-run
  devops roadmap implement --repo <owner/name> --item <number> --confirm
  ```
  A runner Job has the containers `prepare`, `agent` and `publish` (#3700), and `logs` with no `-c` reads only `publish`: name the phase with `-c`, or read each container with `--all-containers --prefix`. The last command makes the same Job by hand with the code of `devops k8s run-job --template runner <args>`, follows its log, and refuses a claimed item, an item that is neither Ready nor Planned, and a repository that has a runner Job that has not ended.

#### 6. scheduled docs audit & pages health Workflows
- **Frequency**: Daily at `05:00 UTC` (`CronWorkflow` `roadmap-pages-health`) and weekly on Sundays at `04:00 UTC` (`CronWorkflow` `roadmap-docs-audit`), plus push-triggered `docs-audit` runs when default-branch commits modify files matching `DOCS_AUDIT_GLOBS`.
- **Methodology**: WorkflowTemplate `roadmap-docs` reads `service.repos` with `devops config get service.repos --json` and fans out one pod per repository using `devops roadmap step <job> --repo <item> --confirm --skip-if-paused`, so a scheduled run stops with exit 0 while the maintenance pause `roadmap:pause` is in force (#8979). The GitHub App webhook router also launches a scoped `devops-cli-runner` Job (`ServiceRow.DOCS_AUDIT`) when a default-branch `push` edits docs globs. That Job runs without `--confirm` and writes nothing, because its container `publish` holds no model key (#10418). Because the Job name depends on the repository alone (`#9523`), the webhook starts a Job only when no docs-audit Job of the repository exists; the weekly CronWorkflow `roadmap-docs-audit` files the findings. The row mode (`roadmap.docs_audit.mode`, `roadmap.pages_health.mode`) decides whether a run writes: mode `plan` writes nothing with `--confirm` (#8889). Each container of the Job runs one phase (#9270): `prepare` clones the repository, `agent` runs the checks with no GitHub credential, and `publish` reconciles the finding issues. A check tool that fails stops the run, and the run exits 1. `reconcile_finding_issues` emits `devops_cli_docs_findings_total`. Each repository run, or the `publish` phase, writes one result line with `job=docs_audit` or `job=pages_health` ([job success](roadmap/job-success.md)). The pages-health step reads GitHub with the token set `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, which holds `pages: read`, so a private repository with no Pages site ends with no finding, and `pull_requests: read` for the intake duplicate check. The docs-audit run and its `publish` phase mint tokens with `row_token_permissions(ServiceRow.DOCS_AUDIT)` (`actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read`, `pull_requests: read`), and its `prepare` phase mints tokens with `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` (#9536).
- **Commands**:
  ```bash
  devops config get service.repos --json
  devops roadmap step pages-health --repo <owner/name> --dry-run
  devops roadmap step docs-audit --repo <owner/name> --dry-run
  kubectl -n devops logs job/<name> --all-containers --prefix
  ```

#### 7. Renovate lockfile conflict resolution
- **Frequency**: On demand when a pull request of `dan-petty-renovate[bot]` fails `renovate/artifacts` or `uv sync --locked` on `uv.lock`, or when a Python update does not come.
- **Methodology**:
  1. A Python update that `uv` cannot lock opens no pull request: the `pep621` rule of the shared preset `renovate/base.json` of github-workflows sets `prCreation` to `status-success`. Renovate keeps the branch as it is. It tries again with a new version, after a conflict with `main`, or when a person deletes the branch. The end of the cap alone gives no new try. Add no `allowedVersions` rule to skip a release or to cap a package for such a cap.
  2. To see a held update, read the Dependency Dashboard issue (a branch with no pull request), or run `uv lock` on a temporary copy of `pyproject.toml` and `uv.lock` with the new pin. The `uv` error names the package that caps it.
  3. Do not push commits to a `renovate/*` branch and do not downgrade a runtime pin on `main` to satisfy an upstream cap, unless a security fix or critical bug requires that downgrade.
  4. When a pull request fails `renovate/artifacts` in spite of the rule, classify the conflict:
     - **Missing co-update or prerelease tag**: Group the coupled packages in `.github/renovate.json` (`groupName`), and set `"ignoreUnstable": false` on `0.x` beta packages that move with `1.x` releases.
     - **A manager other than `pep621`** (for example `pip-compile`): Check that the rule of step 1 covers it, or file an issue that adds it.
  5. File a separate issue with `devops roadmap intake`, scaffold its OpenSpec change with `devops openspec new`, update `.github/renovate.json` and `openspec/specs/renovate-service/spec.md`, validate the rules, archive the change, and deliver the fix in its own pull request targeting `main`.
- **Commands**:
  ```bash
  npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json
  uv lock --check
  ```

### Cadence f: weekly decision routine

An agent runs this routine each week. It puts the owner decisions of agent memory notes on GitHub, and it keeps the brain items of tracker #4624. A decision entry of the brain is a claim, never a rule. A person decision binds only from its GitHub record: a docs line, an ADR, `AGENTS.md` or a skill ([ADR 0047](adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md), rule 1). Decisions 3 and 9 of the [design of #9643](../openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md) give the routine its steps.

#### 1. backlog of agent memory notes
- **Frequency**: One time, on a workstation, after the privacy gate exists. Only a workstation reads the local memory folder. The Service runner pod cannot do this step.
- **Methodology**:
  1. Back up the memory folder outside git ([`AGENTS.md`](../AGENTS.md), rule 12). Keep each census script in `.data/agent/scratch/`.
  2. List each note with an owner decision marker (`owner YYYY-MM-DD`) or with tool picks. Include the notes with `type: user`.
  3. Give each note one disposition: recorded, filed, private, security or not a decision.
  4. A note with personal profile data stays local. Copy its text into no issue, no comment, no pull request and no file.
  5. Treat each other note as a claim, and go on with step 2 of [Unrecorded Decision Claims](#2-unrecorded-decision-claims).

#### 2. unrecorded decision claims
- **Frequency**: Weekly.
- **Methodology**:
  1. Find the unrecorded decision claims. A claim is a decision entry of the brain with no `recorded_in`. Run `devops brain status` in the checkout. `unrecorded_decisions` gives the number of the active claims of the client in the repository and in the owner scope. With 0, go to step 10. `unknown` is no 0: the endpoint did not give the number. To read the claims, run `devops brain export` in the checkout of a private repository, because each claim of a memory note is private. It prints the kind and the `recorded_in` of each entry. The header of the [brain digest of a session](DEVCONTAINER_USAGE.md#the-brain-digest-of-a-session) gives the number too.
  2. Look for a GitHub record of each claim: a docs line, an ADR, `AGENTS.md` or a skill. Run `git grep` for the quote and the date. A claim with a record gets the disposition "recorded". Write down the path of the record.
  3. Write one draft for each claim with no record. Pipe it to `devops brain gate --stdin --origin workstation --json`. On a refusal, fix the draft.
  4. File a draft only when `refused` is null, `private_rules` is empty, `security` is false and `public_allowed` is true. A private claim stays unrecorded in this repository, and a docs line of dan-petty/homelab can hold it. A security claim is never filed ([SECURITY.md](../SECURITY.md#reporting-a-vulnerability)).
  5. File the public claims with `devops roadmap intake --title "<title>" --body-file <draft> --confirm`. Each item is a docs item of this repository. Put at most 5 claims in an item. File at most 2 items a day.
  6. The item body holds one checklist line for each claim. Each line gives the quote and the target document, and it starts with this fixed text:
     ```text
     - [ ] Claimed by an agent memory note of YYYY-MM-DD. No GitHub record. The person who merges confirms or removes this line.
     ```
  7. The pull request that builds the item copies these lines into its body. The person who merges the pull request confirms or removes each line.
  8. The merged text of each confirmed claim has this fixed form. The quote is the owner statement, word for word. The text goes into the document that owns the topic ([`AGENTS.md`](../AGENTS.md), Where to look):
     ```text
     Owner decision YYYY-MM-DD (#<item>): "<quote>"
     ```
  9. A second agent checks each draft against its note. It also checks the coverage: each note of the census has one disposition. It posts one comment on the item. The retry limit is 1 ([SECURITY.md](../SECURITY.md#agent-steps)).
  10. After each merge, find each confirmed claim that the brain holds as a decision entry. `devops brain list --own-ids` prints a row with `decision` and `no` for each unrecorded one. Run `devops brain update <identifier> --recorded-in path:<file of the docs line>`, with `--owner-scope` for a row of the scope `owner`. The accept step then sets `recorded_in`, and `unrecorded_decisions` goes down. `devops brain memory push` and the accept step bring the decision entries into the brain. With no such entry, this step has no work.
- **Commands**:
  ```bash
  devops brain status
  cat <draft> | devops brain gate --stdin --origin workstation --json
  devops roadmap intake --title "<title>" --body-file <draft> --confirm
  devops gh issue view <n> --json body --jq .body
  devops brain list --own-ids
  devops brain update <identifier> --recorded-in path:<file of the docs line> --owner-scope
  ```
  Check the cap of an item with `devops gh issue view <n> --json body --jq .body | grep -c "Claimed by an agent memory note"`. The count is 5 or less.

#### 3. Open decision conflicts
- **Frequency**: Weekly.
- **Methodology**: List each open decision conflict for a GitHub record. A conflict is two decision entries of one topic that disagree. The digests show the entry with the newer `valid_from` as current, and they mark the older entry "possibly replaced". No brain run retires, replaces or merges a decision entry, so only a GitHub record settles a conflict. Treat each side with no record as an unrecorded claim of step 2.

#### 4. curate planned Items
- **Frequency**: Weekly.
- **Methodology**: The weekly brain run `brain-weekly` (#4693) runs in mode `plan`. Its task curate writes its planned items to the run log. Read them from that log. File each with `devops roadmap intake`, under the hard caps and the intake judge.

#### 5. conditional Items of tracker #4624
- **Frequency**: Weekly.
- **Methodology**:
  1. Read the section "Conditional items (not filed)" of [#4624](https://github.com/dan-petty/devops-cli/issues/4624).
  2. Read the weekly counts of the plan runs of `brain_daily` and `brain_weekly` from `devops roadmap eval grades --window 7d`. Post them in one comment on #4624.
  3. When the conditions of a row hold and no open item comes from that row, file the item. The item is S24 for the daily row, S24 for the weekly row, or S3b. Use the command below.
  4. Write the new issue number in the State column of that row, so the next week does not file the item again.
- **Commands**:
  ```bash
  devops roadmap eval grades --window 7d
  devops roadmap intake --title "<title>" --body-file <file> --source https://github.com/dan-petty/devops-cli/issues/4624 --confirm
  ```

---

## 4. failure recovery and troubleshooting matrix

| Failure Scenario | Root Cause | Remediation Procedure |
| :--- | :--- | :--- |
| Hook `ruff-format` fails | Unformatted code or non-compliant line lengths | Run `uv run ruff format .` and re-run the hook. |
| Hook `ruff-check` fails | Unused imports, bad syntax, or sorting violations | Run `uv run ruff check --fix .` and resolve manual warnings. |
| Hook `mypy` fails | Missing type annotations or strict type mismatch | Run `uv run mypy --strict src` to pinpoint offending line and type. |
| Hook `docs-check` fails | CLI commands or flags changed without updating docs | Run `uv run devops docs generate` and verify with `devops docs check`. |
| `pytest` intermittent test failures | Non-deterministic test ordering in multi-threaded code | Ensure assertions use order-independent checks (`any(...)` or sets) rather than fixed array indices. |
| `uv audit` reports vulnerability | A dependency has a known security advisory | Run `uv lock --upgrade-package <name>` and verify compatibility. When no release holds the fix, add an entry to `[tool.uv.audit]` of `pyproject.toml` ([A Finding with No Fix](../SECURITY.md#a-finding-with-no-fix)). |
| `osv-scanner` reports vulnerability | A package in the root `package-lock.json` or in `web/docs-site/package-lock.json` has a known security advisory | Bump the package in the `package.json` beside the lockfile and run `npm install --package-lock-only --ignore-scripts` in that folder. When no release holds the fix, add an entry to `osv-scanner.toml` ([A Finding with No Fix](../SECURITY.md#a-finding-with-no-fix)). |
| Hook `uv-audit` or `osv-scanner` says an audit could not run | The registry is unreachable, network failed or binary missing; uv exits 2, osv-scanner exits with non-zero status other than 1 | Read the output above the verdict, restore the network or tool installation and re-run. |
| Agent PR targeting error | Topic PR opened against a base other than `main` | Update PR base branch via `devops pr edit <id> --base main`. |
| Renovate PR fails `renovate/artifacts` on `uv.lock` | Missing prerelease co-update, a manager that the hold rule does not cover, or an incompatible pin against `main` (a package cap alone opens no pull request) | Follow [Renovate Lockfile Conflict Resolution](#7-renovate-lockfile-conflict-resolution): isolate and group in `.github/renovate.json` via a separate issue and PR. |

---

## Move a repository to another owner

Use this runbook to transfer a repository from `dan-petty` to `retric-ai`. Run the seven steps in order.

### Move rules

- Never create a repository or a fork at an old name, because GitHub deletes the redirects for all time.
- The move of `devops-cli` is one-way.

### 1. preflight

**Actor**: An agent (reads only).

1. Run the three GitHub API read checks:
   ```bash
   uv run devops gh api repos/<owner>/<repo>
   uv run devops gh api orgs/retric-ai
   uv run devops gh api orgs/retric-ai/installation
   ```
   Also read the installation of `devops-settings-reader` on both accounts and inspect its repository selection (`uv run devops gh api repos/<owner>/<repo>/installation`).
2. Confirm that the target root `tf/github/<new-owner>` *(target)* exists on `main` of `dan-petty/infra` and that `uv run devops tf plan tf/github/<new-owner>` exits 0.
3. Run `git grep -n '<owner>/<repo>'` in each repository that names the repository.
4. Save the "before" reads: rulesets, environments with their secret names and variables, Actions variables, webhooks, deploy keys, the Pages site and the packages.
5. Stop when any read fails.

### 2. pause the Service for the repository

**Actor**: An agent.

1. Open a pull request in `dan-petty/homelab` that removes the repository from `service.repos`.
2. Wait for Argo CD to sync the merged change. The webhook route then refuses deliveries of the repository, and the rounds skip the repository.
3. Wait until no Job of the repository runs:
   ```bash
   kubectl -n devops get jobs -l app.kubernetes.io/name=devops-cli-job
   ```

### 3. transfer

**Actor**: The owner only.

The owner sends the transfer request:

```bash
uv run devops gh api -X POST repos/<owner>/<repo>/transfer -f new_owner=retric-ai
```

`devops gh api` refuses this call for an agent. The owner is the only caller.

### 4. stack move

**Actors**: An agent opens the pull request and converges the source root; a person merges the pull request and runs the target apply when the target root is not in `CONST_TF_CONVERGE_ROOTS`.

1. Open one pull request in `dan-petty/infra` that moves the repository entry from `tf/github/dan-petty/repositories.yaml` to `tf/github/retric-ai/repositories.yaml`. The import blocks of the target root import the repository.
2. A person merges the pull request.
3. An agent forgets the moved module instance from the source state and converges the source root to 0 changes:
   ```bash
   uv run devops tf state tf/github/dan-petty rm 'module.repository["<repo>"]'
   uv run devops tf converge tf/github/dan-petty
   ```
4. Apply the target root. Its plan must show imports only:
   - When `CONST_TF_CONVERGE_ROOTS` holds `tf/github/retric-ai`, an agent runs:
     ```bash
     uv run devops tf converge tf/github/retric-ai
     ```
   - Otherwise, a person runs:
     ```bash
     uv run devops tf apply tf/github/retric-ai
     ```
     `devops tf apply` refuses an agent.

### 5. verify

**Actors**: An agent runs drift and reads; a second agent reviews; a person enters any missing environment secret.

1. Check drift on both OpenTofu roots; both commands must exit 0:
   ```bash
   uv run devops tf drift tf/github/dan-petty
   uv run devops tf drift tf/github/retric-ai
   ```
2. Read the "after" values (rulesets, environments with their secret names and variables, Actions variables, webhooks, deploy keys, the Pages site and the packages) and compare each "after" read with its "before" read from step 1.
3. Have a second agent review the drift output and the read comparison.
4. A person enters each missing environment secret again, because an agent never sees a secret value.

### 6. package visibility

**Actors**: The owner sets visibility; an agent checks public access.

1. After the first release under the new owner, the owner opens the package settings page of each new container package on GitHub and sets its visibility to public before the merge that points the cluster at the new image path. GitHub creates new packages as private, and runner Jobs refuse an image pull secret.
2. An agent checks each published package without credentials; each run must exit 0:
   ```bash
   skopeo inspect --no-creds docker://ghcr.io/<new-owner>/<repo>/<package>:<tag>
   ```

### 7. resume

**Actor**: An agent.

1. Open a pull request in `dan-petty/homelab` that adds `retric-ai/<repo>` to `service.repos` and adds the installation of `retric-ai` to `service.github_app.installation_ids`.
2. Wait for Argo CD to sync the merged change. For `devops-cli`, `dan-petty/homelab#297` and `dan-petty/devops-cli#5332` track this step.

### What a transfer keeps

| Item | Behavior on transfer | Source |
| :--- | :--- | :--- |
| Issues and pull requests | Moved with the repository | [GitHub Docs: Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository) |
| Wiki, stars and watchers | Moved with the repository | [GitHub Docs: Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository) |
| Webhooks, services, secrets and deploy keys | Stay with the repository | [GitHub Docs: Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository) |
| Web and git URLs | Redirected until a new repository or fork takes the old name | [GitHub Docs: Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository) |
| GitHub Pages | Not redirected | [GitHub Docs: Transferring a repository](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository) |
| Rulesets | Compare before and after reads | not documented: compare the reads of steps 1 and 5 |
| Environments, environment secrets and environment variables | Compare before and after reads | not documented: compare the reads of steps 1 and 5 |
| Actions variables | Compare before and after reads | not documented: compare the reads of steps 1 and 5 |
| Discussions | Compare before and after reads | not documented: compare the reads of steps 1 and 5 |
| Container packages | Compare before and after reads | not documented: compare the reads of steps 1 and 5 |
