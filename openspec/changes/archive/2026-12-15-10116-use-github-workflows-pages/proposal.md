# Proposal: Publish devops-cli Pages via github-workflows pages.yml

## Why
`dan-petty/devops-cli/.github/workflows/pages.yml` still duplicates an inline Zensical build-and-deploy workflow instead of calling the standardized reusable Vue 3, Hummingbird, and OpenUI GitHub Pages workflow in `dan-petty/github-workflows` (`v0.21.0`) (`#10116`).

## What Changes
- Replace the inline build and deploy jobs in `.github/workflows/pages.yml` with a call to `dan-petty/github-workflows/.github/workflows/pages.yml@3666d836fc476f6254fce01f99dd80b90a3b8b5e # v0.21.0`, passing `deploy: true` and `project-review-url: ${{ vars.PROJECT_REVIEW_URL }}`.
- `skip_specs: true`: CI deployment workflow consolidation; alters no CLI or library specification.

This change fits one pull request.

## Feasibility
Confirmed against `dan-petty/github-workflows` `v0.21.0` (`3666d836fc476f6254fce01f99dd80b90a3b8b5e`), `devops docs site build --renderer vue --strict` (built 173 pages cleanly), `actionlint`, and `zizmor --offline`.

## Existing Tool Considered
Calls `dan-petty/github-workflows/.github/workflows/pages.yml` directly and removes 70 lines of duplicate inline GitHub Pages workflow YAML.
