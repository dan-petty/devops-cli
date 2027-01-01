# Spec Delta

## MODIFIED Requirements

### Requirement: Deploy-path discovery and read selection
The step SHALL count a workflow as a deploy workflow when its file holds `actions/deploy-pages` or its top level or one of its jobs grants `pages: write`. It SHALL return one `pages:deploy-paths` group naming the owner action only when `build_type` is `legacy` and a deploy workflow exists, read `pages/builds` only for `legacy`, read workflow runs only when a deploy workflow exists, and never `PATCH repos/{owner}/{repo}/pages`.

#### Scenario: Legacy, workflow, and dual deploy histories
- **WHEN** fixtures use `workflow` with `.github/workflows/site.yml`, `legacy` with no deploy workflow, or `legacy` with `.github/workflows/pages.yml`
- **THEN** planned requests exclude `pages/builds` for `workflow`, exclude workflow runs for `legacy`-only, include both for dual deploy paths with `pages:deploy-paths`, and never include `PATCH repos/{owner}/{repo}/pages`

#### Scenario: A caller workflow with a path filter gives no stale finding
- **WHEN** A repository has `build_type: workflow` and a caller workflow with `pages: write` in its job and a path filter, and the newest commit of the default branch changes no path of the filter
- **THEN** the step returns no `stale-pages-deploy` finding

## ADDED Requirements

### Requirement: A caller workflow with a new site commit gives a stale finding
The step SHALL compare the live build time with the newest commit of the path filter of each recognised caller workflow.

#### Scenario: A stale caller workflow gives a stale finding
- **WHEN** A repository has a caller workflow with `pages: write` and its newest commit in the path filter is more than 24 hours after the live build
- **THEN** the step returns a `pages:deploy` group with one `stale-pages-deploy` finding

### Requirement: A failed run of a caller workflow gives a finding
The step SHALL report a `failed-deploy-workflow` finding when the latest run of a recognised caller workflow failed.

#### Scenario: A failed caller workflow run gives a finding
- **WHEN** A repository has a caller workflow with `pages: write` and its latest workflow run has conclusion `failure`
- **THEN** the step returns a `pages:deploy` group with a `failed-deploy-workflow` finding at the path of that workflow

### Requirement: A workflow build type gives no stale finding without a deploy workflow
The step SHALL ignore the `source` field of the Pages settings when `build_type` is `workflow`.

#### Scenario: No recognised deploy workflow under build type workflow gives no stale finding
- **WHEN** A repository has `build_type: workflow`, no recognised deploy workflow, and a `source` of branch `main` and path `/` with a newer commit on `main`
- **THEN** the step returns no `stale-pages-deploy` finding

### Requirement: A legacy build type still uses the source branch
The step SHALL use the `source` branch of the Pages settings when `build_type` is `legacy` and no recognised deploy workflow exists.

#### Scenario: A legacy build type reads commits of the source branch
- **WHEN** A repository has `build_type: legacy`, no recognised deploy workflow, and a `source` of branch `main` and path `/`
- **THEN** the step reads the commits of branch `main` and returns a `stale-pages-deploy` finding when they are more than 24 hours after the live build
