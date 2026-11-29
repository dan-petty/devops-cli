# Design: Run OpenSSF Scorecard each week and restrict workflow permissions

## Context

Issue #7228 closes the supply-chain measurement gap identified on 2026-11-25 by adding a weekly OpenSSF Scorecard workflow and setting `permissions: {}` at the top level of the four workflows that lacked an explicit workflow-level token restriction.

## Decisions

1. **Top-level `permissions: {}` on the four existing workflows**:
   - Chosen: Set `permissions: {}` at the workflow root while keeping each job's explicit minimal `permissions:` block unchanged.
   - Rejected: Setting `permissions: read-all` at the top level (grants more scope than jobs require) or relying on the repository default (no explicit block for future jobs).
2. **Publish OpenSSF Scorecard results and upload SARIF**:
   - Chosen: Run `ossf/scorecard-action` pinned to its `v2.6.0` commit SHA with `publish_results: true` and `github/codeql-action/upload-sarif`, using `id-token: write`, `security-events: write`, and `contents: read`.
   - Rejected: Uploading SARIF without `publish_results: true` (leaves the public Scorecard score and badge unset).
3. **Renovate maintenance**:
   - Chosen: Pin `ossf/scorecard-action` by full commit SHA and let Renovate update the digest automatically.
   - Rejected: Pinning to a mutable release tag (rejected by `zizmor` `unpinned-uses`).
