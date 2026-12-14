# Design: Remove the dead release-now urgent-fix rule

## Context

`dan-petty/github-workflows` turns on GitHub auto-merge for every release pull request, so the old urgent-fix label rule (`release-now`) is dead and its living-spec requirement fails against `RELEASE_CYCLE.md`.

## Decisions

1. Remove `release-now` through `copier update --vcs-ref=:current: --skip-answered --defaults --data-file` so `.copier-answers.yml` and `.github/labels.yml` stay template-rendered.
2. Delete the dead requirement from `release-urgent-merge` via a `REMOVED` delta while keeping the remaining auto-merge requirements.
3. Keep ADR 0038's body unchanged and record the deletion in its Status History per `docs/adr/README.md`. ADR 0050 is already superseded by ADR 0067.
4. Delete the live `release-now` GitHub label after this pull request merges via `devops gh api -X DELETE repos/dan-petty/devops-cli/labels/release-now`.
