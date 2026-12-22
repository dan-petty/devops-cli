# Design: Document Vue GitHub Pages build

`.github/workflows/pages.yml` already matches the inputs of `src/devops_cli/docs/vue_pages.py`: `docs/**`, the root Markdown documents, `.nav.yml`, `zensical.toml` (`repo_url` and `site_name`), `pyproject.toml` (version), `site.py`, `vue_pages.py`, `src/devops_cli/roadmap/project_review/assets/ui/**`, and `.github/workflows/pages.yml`. Only `docs/SDLC.md` and a small regression test need updates.
