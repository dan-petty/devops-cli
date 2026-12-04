# Tasks

## 1. Diagram Generator and Theme CSS Tokens

Kind: behavior. Reads: `src/devops_cli/ai/diagram.py`, `tests/ai/test_ai_diagram.py`, `docs/assets/css/site/theme.css`, `tests/design/test_design_spec.py`. Changes: `src/devops_cli/ai/diagram.py`, `tests/ai/test_ai_diagram.py`, `docs/assets/css/site/theme.css`, `tests/design/test_design_spec.py`.

- [x] 1.1 Update `tests/ai/test_ai_diagram.py` and `tests/design/test_design_spec.py` first so `test_ai_diagram.py` expects `flowchart TD`/`flowchart LR` headers and `test_design_spec.py` verifies `--md-mermaid-node-bg-color: var(--color-surface)` in `docs/assets/css/site/theme.css`
  - Verification: `$ uv run pytest tests/ai/test_ai_diagram.py tests/design/test_design_spec.py` fails before implementation
- [x] 1.2 Update `src/devops_cli/ai/diagram.py` to emit `flowchart TD` and `flowchart LR`, and map `--md-mermaid-*` token variables in `docs/assets/css/site/theme.css`
  - Verification: `$ uv run pytest tests/ai/test_ai_diagram.py tests/design/` passes

## 2. Markdown Migration and Pre-commit Hook

Kind: behavior. Reads: `.pre-commit-config.yaml`, `docs/DEVCONTAINER_USAGE.md`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/`. Changes: `.pre-commit-config.yaml`, `docs/DEVCONTAINER_USAGE.md`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/*.md`, `src/devops_cli/ai/knowledge_base/it_domains/topics/*.md`, `docs/DESIGN.md`.

- [x] 2.1 Migrate all 23 tracked Markdown Mermaid `graph` headers to `flowchart`, add local hook `pygrep-mermaid-graph` with `--multiline` in `.pre-commit-config.yaml`, and mark `#4755 (done)` in `docs/DESIGN.md`
  - Verification: `$ uv run pre-commit run pygrep-mermaid-graph --all-files` exits 0, and running against a temporary `graph TD` Markdown file exits nonzero

## 3. Headless Docs Site Mermaid Check and Docs Verification

Kind: behavior. Reads: `.github/scripts/docs_theme_check.py`, `tests/docs/test_site.py`. Changes: `.github/scripts/docs_theme_check.py`, `tests/docs/test_docs_theme_check.py` (new).

- [x] 3.1 Write `tests/docs/test_docs_theme_check.py` testing Mermaid page discovery and SVG/fill assertions in `.github/scripts/docs_theme_check.py` (initially failing), then update `.github/scripts/docs_theme_check.py` to discover all Mermaid pages in the built site, verify SVG rendering and node fill `--color-surface` in light and dark schemes, and verify theme-toggle redraw/fill update
  - Verification: `$ uv run pytest tests/docs/` and `$ uv run devops docs site build --strict` and `$ uv run devops ci docs` pass
