# Proposal: #5154

## Why
GitHub Pages deployments for managed repositories can drift silently: a repository may leave `build_type: legacy` active alongside an `actions/deploy-pages` workflow (triggering duplicate deploys), fail or fall more than 24 hours behind the newest site-path commit, or serve 404 pages across `sitemap.xml` or internal links. No roadmap step currently audits Pages health or tracks these defects as deduplicated finding issues.

## What Changes
- Register `devops roadmap step pages-health --repo <owner/repo> [--confirm] [--dry-run]` in `src/devops_cli/commands/roadmap_step.py` with thin CLI adapter `src/devops_cli/commands/roadmap_step_pages_health.py` and help text in `src/devops_cli/lang/en/help.py`.
- Add `RoadmapPagesHealthConfig` (`roadmap.pages_health.mode: RowMode = "plan"`) in `src/devops_cli/config/defaults.py` and `src/devops_cli/config/settings.py`.
- Implement `src/devops_cli/roadmap/steps/pages_health.py` checking:
  - missing Pages site (`GET /repos/{owner}/{repo}/pages` returning 404 -> no findings);
  - duplicate deploy paths (`build_type == "legacy"` plus a `.github/workflows/*.yml` referencing `actions/deploy-pages` -> `pages:deploy-paths` group naming the owner action, never calling `PATCH /pages`);
  - failed or stale (> 24 h) deploys from selected deploy history (`pages/builds` for legacy, `actions/workflows/<file>/runs` for deploy workflow, or both when both exist) comparing `devops-build-commit` meta tag (fallback `Last-Modified` header) against newest site-path commit (`on.push.paths` or legacy `source.path`);
  - 404 pages via `require_binary("lychee")` over internal links from `sitemap.xml` (fallback home page internal links; external links excluded);
  - reconciling findings via `reconcile_finding_issues` under `off`/`plan`/`on` mode and `--dry-run`.

## Capabilities
- `github-pages`: Add `devops roadmap step pages-health` deploy-fault and internal 404 auditing backed by `roadmap.pages_health.mode`.

## Impact
- CLI command: `devops roadmap step pages-health`.
- Settings & generated docs: `roadmap.pages_health.mode`, `docs/CONFIGURATION.md`, `docs/commands/roadmap.md`, `docs/CLI_REFERENCE.md`.
- Finding issues reconciled cleanly via existing `src/devops_cli/roadmap/finding_issues.py` (#5153).

## Feasibility
Confirmed against `src/devops_cli/commands/roadmap_step.py`, `src/devops_cli/github/pages.py`, `src/devops_cli/roadmap/finding_issues.py`, `src/devops_cli/core/binaries.py`, `src/devops_cli/docs/site.py`, and `src/devops_cli/http/entry.py`.

## Existing Tool Considered
Uses `lychee` (via `require_binary("lychee")` and `run_subprocess`) for internal 404 checking, `src/devops_cli/roadmap/finding_issues.py` for deduplicated issue filing/editing/closing, and `src/devops_cli/github/pages.py` / `GitHubSession` / `http_client` for GitHub Pages and live-site inspection.
