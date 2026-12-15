# Design: Use github-workflows reusable pages.yml in devops-cli

## Decisions
- Pin `dan-petty/github-workflows/.github/workflows/pages.yml@3666d836fc476f6254fce01f99dd80b90a3b8b5e # v0.21.0` so Renovate manages future updates automatically.
- Keep `paths:` trigger filtering on `push` to `main` (adding `src/devops_cli/docs/vue_pages.py` and `src/devops_cli/roadmap/project_review/assets/ui/**`) and `workflow_dispatch`.
