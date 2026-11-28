---
applies_to:
  - "python>=3.14"
sources:
  - "https://cli.github.com/manual"
  - "https://docs.github.com/en/issues/planning-and-tracking-with-projects"
  - "https://docs.github.com/en/rest/pages"
reviewed: "2026-11-25"
tags:
  - "tasks"
  - "github"
---

# Knowledge Base Task: GitHub Project Governance, Views, Milestones, Issues & Pages

## 1. Overview & Purpose

GitHub project governance in `devops-cli` standardizes repository metadata across six foundational pillars:
1. **GitHub Pages Publishing**: Inspection of deployment status, build type, custom domain status and HTTPS enforcement, a manual deploy with the `pages.yml` workflow, and readiness verification of `zensical.toml`, the one file of site settings that the site build reads, and `docs/`.
2. **GitHub Issues Lifecycle & Triage**: Intake (`devops roadmap intake`), the one way new work becomes an item, taxonomy label enforcement (`type/*`, `scope/*`, `priority/*`), and proactive triage auditing to guarantee zero unclassified open issues; a backlog item has no milestone. The labels of an item hold its Status, Priority, Value and Effort (`status/*`, `priority/*`, `value/*`, `effort/*`; ADR 0016), and no roadmap job reads or writes a project board.
3. **GitHub Projects v2 Lifecycle**: Board creation, multi-board listing, reconciliation of Status and Priority on the board's cards from issue and pull request state and labels, and automated drift auditing against standardized template schemas.
4. **Standardized Projects v2 Views**: Continuous auditing and synchronization of the 4 canonical views (`Sprint Kanban`, `Roadmap Timeline`, `Triage & Quality Table`, and `Value vs Effort Priority Matrix`) ensuring full alignment across `https://github.com/dan-petty/devops-cli/projects` and `https://github.com/dan-petty/devops-cli/issues/views`.
5. **Roadmap Milestones**: GitHub is the roadmap's source of truth (ADR 0001). A milestone is a planning bucket with issue completion ratios and health metrics. A milestone never names a version, and no release reads one.
6. **Declarative Label Taxonomy & PR Auditing**: Repository label synchronization from two sources. The package declares the workflow labels that the roadmap code reads or writes (`type/*`, `status/*`, `priority/*`, `value/*`, `effort/*`, `owner/*`, `verdict/mergeable`, `verdict/fix-plan`, `verdict/discard-plan`, `verdict/issue-changed`, `verdict/fix-implementation`, `verdict/discard-implementation`, `needs-split` and `source/agent`, in `roadmap/workflow_labels.py`). `.github/labels.yml` declares the labels of the repository, such as `scope/*`.

---

## 2. Architecture & Governance Lifecycle

```mermaid
graph TD
    A[Declarative Schemas<br/>.github/labels.yml & project-template.json] -->|devops gh label sync| B[Remote GitHub Labels]
    E[Issues placed by devops roadmap intake] -->|devops gh project sync| F[GitHub Projects v2 Items]
    G[zensical.toml] -->|"pages.yml: devops docs site build --strict"| H[GitHub Pages Deployment]
    I[Open Issues Queue] -->|devops gh issue triage| J[Triage Audit & Taxonomies]
    B --> K[devops gh label audit]
    D[Remote GitHub Milestones<br/>planning buckets] --> L[devops gh milestones list]
    F --> M[Standardized Views Engine]
    M --> N[Sprint Kanban]
    M --> O[Roadmap Timeline]
    M --> P[Triage & Quality Table]
    M --> Q[Value vs Effort Matrix]
```

### The 4 Standardized Projects v2 Views

| View Name | Layout | Group By | Purpose & Filtering |
| :--- | :--- | :--- | :--- |
| **Sprint Kanban** | Board | `Status` | Active sprint tracking (`New`, `Ready`, `In Progress`, `In Review`, `Done`, `Blocked`). Filtered to current milestone. |
| **Roadmap Timeline** | Roadmap | `Milestone` | Milestones (planning buckets) in the order of their due dates, with status health. |
| **Triage & Quality Table** | Table | None | Priority-ordered queue (`P0` to `P3`) filtering open defects (`type/bug`, `status/blocked`, `status/new`). |
| **Value vs Effort Priority Matrix** | Table | `Value` | Items grouped by Value and sorted by Value, then Effort. |

---

## 3. Useful Usage Information & Common Commands

### GitHub Pages Commands
```bash
# Inspect GitHub Pages deployment status, URL, custom domain, and HTTPS enforcement
devops gh pages status

# Deploy the site again: run the pages.yml workflow on main
devops gh api -X POST 'repos/{owner}/{repo}/actions/workflows/pages.yml/dispatches' -f ref=main

# Verify local repository readiness (checks zensical.toml and the docs/ directory)
devops gh pages verify

# Build the docs site with Zensical into .data/site-src/site/, and fail on a broken link
devops docs site build --strict
```

### Issue Management & Triage Commands
```bash
# List repository issues filtered by state, milestone, or label
devops gh issue list --state open --milestone "<milestone>" --limit 30

# Preview a candidate: --plan reads GitHub and calls the model and writes nothing; --dry-run makes no request; --confirm files it
devops roadmap intake --title "feat(rag): vector index optimization" --body-file candidate.md --plan

# Audit open issues for taxonomy compliance and label counts; issues with no priority/* label are reported as awaiting intake
devops gh issue triage

# Show status of relevant issues via gh issue status
devops gh issue status
```

### Project & Views Inspection Commands
```bash
# List available GitHub Projects v2 boards for user or organization
devops gh project list

# Display project template summary, custom fields, and views
devops gh project status

# Audit project board health and alignment against standardized template
devops gh project audit

# Provision fields, link the board, and reconcile Status and Priority on its cards (adds no card)
devops gh project sync

# Describe a sync without making any request
devops gh project sync --dry-run

# List the Status and Priority changes reconcile would make, making none
devops gh project reconcile --plan

# Link an existing project board to the repository
devops gh project link 1

# Inspect all 4 standardized project views in Rich table format
devops gh views list

# Audit remote project views against standardized view template specifications
devops gh views audit

# Output JSON specification for GitHub Projects v2 views
devops gh views spec
```

### Label & Milestone Management Commands
```bash
# List all labels defined in the remote repository
devops gh label list

# Synchronize labels with the workflow labels and the declarative schema (.github/labels.yml)
devops gh label sync

# Audit open pull requests for mandatory type/ and scope/ taxonomy labels
devops gh label audit

# List the milestones and their issue progress rates
devops gh milestones list
```

---

## 4. Best Practice Guidance

1. **GitHub Pages Deployment Readiness**:
   - Before you push a documentation change, run `devops gh pages verify` to check `zensical.toml` (its TOML syntax and its `site_name`, `site_url` and `repo_url` settings) and to confirm that `docs/` holds Markdown pages, and run `devops docs site build --strict`. The `pages.yml` workflow builds the site with Zensical and deploys it: the Pages source of the repository is GitHub Actions. `devops docs site build` reads `zensical.toml` only, so put every site setting in that file.
   - Verify that HTTPS is strictly enforced (`https_enforced: true`) and custom domains have valid SSL certificates via `devops gh pages status`.
2. **Issue Triage & Zero-Untracked Defect Policy**:
   - Every open issue must have at least one `type/*` label, at least one `scope/*` label, and one `priority/*` label.
   - New feature or defect issues enter through intake (`devops roadmap intake --title … --body-file … --confirm`), which sets their default `priority/*` label and puts them in the backlog; update labels or assign milestones with `devops gh issue edit` when needed.
   - Regularly execute `devops gh issue triage` to catch issues missing labels, and `devops roadmap intake` for those awaiting intake.
3. **Task-to-Issue Grounding**:
   - Ground every user task to a corresponding GitHub issue that is a roadmap item: it holds a `priority/*` label.
   - If an open issue exists: verify its taxonomy labels. `devops gh project sync` moves the card to In Progress when a draft pull request is open.
    - Without a matching issue: file the task as a candidate with `devops roadmap intake --title … --body-file … --confirm` (or FastMCP `roadmap_intake` with `mode="confirm"`); intake files it, names a possible duplicate for an agent or a person to close with `devops gh issue close`, gives it its type, Priority, Value and Effort, and puts it in the backlog.
4. **Projects v2 Board Linkage & Real-Time Card Lifecycle Transitions**:
   - Ensure the project board is linked to the repository via `devops gh project link <number>`, surfacing the project board under `https://github.com/dan-petty/devops-cli/projects` and its 4 canonical views under `https://github.com/dan-petty/devops-cli/issues/views`.
   - Issue cards on the board progress across canonical lifecycle states (the `status/*` label of the issue holds the Status per ADR 0001 and ADR 0016, and the board shows it through label filters; an OpenSpec change folder carries no status, and only the delivering PR writes and archives it):
     - `Backlog`: Queued items not yet assigned to a milestone.
     - `Ready`: Scoped items with concrete acceptance criteria and tests designed.
     - `In Progress (WIP)`: Active implementation. `devops gh project sync` sets it when a draft pull request is open.
     - `In Review`: Pull Request opened with automated review and CI checks running.
     - `Done`: PR squash-merged, remote CI checks green, and issue closed.
   - Run `devops gh project audit` and `devops gh views audit` to detect missing fields, invalid options, or misconfigured view filters.
5. **Custom Field Reconciliation (`devops gh project sync`, `devops gh project reconcile`)**:
   - The board owns Status: reconcile sets it only when it is unset (from an exact `status/*` label, otherwise New) or when issue or pull request state forces Done, In Review or In Progress, so manual triage is never reverted.
   - The `priority/*` label holds Priority, and intake sets it; no roadmap job reads or writes the board. The board mirrors the issue's milestone itself, so reconcile never writes it, and Value and Effort are never inferred; they stay as set by hand.
   - Reconcile and sync add no card: a person or the board's own workflows add the cards, and a pull request gets no card, its progress showing on its issue's card.
   - `devops gh project reconcile --plan` lists every change with its old and new value and the source that decided it; `--dry-run` makes no request and lists the requests a run makes. A planned value the board's field has no option for is refused before any write, naming the value and the options. A run that stops early (mutation budget, GraphQL quota or a failed write) says why and how many planned changes remain, and exits 1; running it again continues from there, after the reset for a quota stop and once the cause is fixed for a failed write.
   - Run `devops gh project sync` (or FastMCP `gh_project_sync`) after creating issues, pushing branches, or opening PRs to keep the cards' fields up to date.
6. **Strict Remote Branch Lifecycle & PR Governance**:
   - **Sequential PR Processing**: Process pull requests as [`docs/SDLC.md`](../../../../../../docs/SDLC.md), Phase 6, says.
   - Every remote topic branch on `origin` must have an associated open PR targeting `main`, which `devops pr create` opens as a draft.
   - Remote branches must be deleted immediately upon PR merge or supersession (`git push origin --delete <branch>` and `git fetch --prune origin`).
   - Orphan remote branches are strictly prohibited.
7. **Mandatory Defect & Incident Tracking on CLI Errors/Warnings**:
   - Whenever an AI agent or developer encounters an unhandled error, subcommand failure, crash, diagnostic warning, or unexpected behavior while executing `devops` CLI commands, they must immediately file it as a candidate with `devops roadmap intake --title … --body-file … --confirm`, written in the shape of `.github/ISSUE_TEMPLATE/bug_report.yml`.
   - Title follows Conventional Commits: `fix(<scope>): <concise description>`. Cite the commit that introduced a regression, or the failed Actions run, so intake can verify it.
   - Intake gives it its type (`type/bug`), its `status/new` and default `priority/*` labels, and puts it in the backlog, so it appears in the *Triage & Quality Table*; adjust labels or set a milestone with `devops gh issue edit` when needed.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Zero-Plaintext Credentials**: On a workstation, the GitHub token is gh's own login, which `gh auth token` returns once per process (`GH_TOKEN` overrides it); devops-cli keeps no copy, and never hardcodes or logs it. In the cluster, the roadmap acts as GitHub App `devops-cli-service`, whose private key reaches the pod from Secret `devops/devops-cli` (ADR 0015).
- **Granular Token Scopes**:
  - Labels, Milestones, Issues, and Pages require standard `repo` scope.
  - Projects v2 mutations require `project` or `read:project` scopes. When scopes are restricted, `devops gh` falls back gracefully with clear instructions (`gh auth refresh -s project,read:project`) and preserves read-only/offline functionality.
- **Dry-Run Mode for Mutations**: `devops gh project sync --dry-run` and `devops gh project reconcile --dry-run` make no request at all; `reconcile --plan` reads, and writes nothing.

---

## 6. FastMCP Tool & Dynamic Resource Integration

AI coding agents have native access to GitHub project management through the FastMCP `gh_*` tools (including those listed below) and the server's resources:

### Registered FastMCP Tools
- **Pages**: `gh_pages_status`, `gh_pages_verify`
- **Issues**: `gh_issue_list`, `gh_issue_view`, `gh_issue_create`, `gh_issue_edit`, `gh_issue_triage`, `gh_issue_status`
- **Projects**: `gh_project_list`, `gh_project_status`, `gh_project_audit`, `gh_project_sync`, `gh_project_reconcile` (`mode="plan"` by default; `"write"` makes the changes and `"dry-run"` makes no request)
- **Views**: `gh_views_audit`, `gh_views_sync`, `gh_views_spec`
- **Milestones**: `gh_milestones_list`, `gh_milestones_close`, `gh_milestones_edit`.
- **Roadmap**: `roadmap_intake` (`"confirm"` writes): its `mode` default, `"plan"`, reads GitHub and writes nothing, and its `"dry-run"` makes no request. An agent files a new issue through `roadmap_intake`, not `gh_issue_create`.
- **Labels**: `gh_label_list`, `gh_label_sync`

### Registered Dynamic System Resources
- `resource://gh/pages/status`: Real-time GitHub Pages publishing status, build type and custom domain.
- `resource://gh/issue/triage`: Live issue taxonomy audit and distribution across priorities, types, and milestones.
- `resource://gh/project/status`: GitHub Projects v2 board configuration and field definitions.
- `resource://gh/views/status`: Remote project views synchronization and schema audit status.

---

## 7. Official References & Published Artifacts

- **GitHub CLI Documentation**: [cli.github.com/manual](https://cli.github.com/manual)
- **GitHub Projects v2 API & Views**: [docs.github.com/en/issues/planning-and-tracking-with-projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects)
- **GitHub Pages API**: [docs.github.com/en/rest/pages](https://docs.github.com/en/rest/pages)
- **DevOps CLI GitHub Subsystem**: [src/devops_cli/commands/gh.py](../../../../commands/gh.py)
- **GitHub Pages Engine**: [src/devops_cli/github/pages.py](../../../../github/pages.py)
- **GitHub Issues Engine**: [src/devops_cli/github/issues.py](../../../../github/issues.py)
- **Projects & Views Engine**: [src/devops_cli/github/projects.py](../../../../github/projects.py)
- **Milestone Engine**: [src/devops_cli/github/milestones.py](../../../../github/milestones.py)
- **Declarative Label Engine**: [src/devops_cli/github/labels.py](../../../../github/labels.py)
