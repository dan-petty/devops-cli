# Design: Adopt the Labels workflow (#8871)

## Context

`dan-petty/github-workflows` added `.github/workflows/labels.yml` running `crazy-max/ghaction-github-labeler` with `skip-delete: true`, and Renovate updated `.copier-answers.yml` to `v0.19.0` which rendered `.github/workflows/labels.yml`. No `copier update` or code change is required.

## Decisions

- Keep `.github/workflows/labels.yml` unchanged as rendered by the template.
- Keep `devops repos onboard` row 8 creating missing labels for repositories without the caller.
- Edit ADR 0041 section 4 in place because ADR 0041 has status `proposed`.
- Trigger `.github/workflows/labels.yml` via `workflow_dispatch` after merge to verify live `scope/spec` color and description.
