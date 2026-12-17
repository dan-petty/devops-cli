# Proposal: #5161

## Why

The scheduled docs-audit row runs in mode `plan`, so it files no finding issue. #5161 turns the row on when each check family with 5 or more findings has a precision of 90% or more.

## What Changes

- `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `roadmap.docs_audit.mode` to `on`.

## Capabilities

- `docs-audit-schedule`: both rows run in mode `on`.

## Impact

The weekly CronWorkflow files at most 3 finding issues for each repository in one run, and at most 10 in 7 days. It also edits its issues, and it closes an issue after 2 runs with no finding. The docs push Job writes nothing (#10418).

## Feasibility

The plan run `roadmap-docs-audit-j6gcg` of 2026-12-17 ran on runner v0.373.3. The precision was 96.2% for `claims` (25 of 26), 100% for `code-with-no-doc` (8 of 8) and 100% for a sample of `style` (20 of 20). `links` and `markdown-lint` had no finding. A second agent checked the labels of `claims` and `style`. The comment of 2026-12-17 on #5161 holds the counts.

## Existing Tool Considered

The change uses the row mode that the project has. It builds no code.
