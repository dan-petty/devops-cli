# Proposal: #4755

## Why

The docs site uses Zensical's native `mermaid` custom fence (`zensical.toml`), which draws diagrams through `--md-mermaid-*` CSS custom properties, yet `docs/assets/css/site/theme.css` does not map those variables to the design tokens (Zensical's default `--md-mermaid-node-bg-color` uses `--md-accent-fg-color--transparent` instead of `--color-surface`), `.github/scripts/docs_theme_check.py` checks only three non-diagram pages with no SVG or theme-switch verification, 23 tracked Markdown blocks and `src/devops_cli/ai/diagram.py` still emit the deprecated `graph` header instead of `flowchart`, and no pre-commit hook stops new `graph` headers (#4755).

## What Changes

- Map Zensical's `--md-mermaid-*` CSS variables under `[data-md-color-scheme="default"], [data-md-color-scheme="slate"]` in `docs/assets/css/site/theme.css` to the token CSS variables (`--color-surface`, `--color-border-strong`, `--color-fg`, `--color-fg-muted`, `--color-bg`, `--font-family-sans`) so Mermaid diagrams follow both themes and update when the scheme switches.
- Extend `.github/scripts/docs_theme_check.py` (with offline unit tests in `tests/docs/test_docs_theme_check.py`) to discover every built site page containing a Mermaid block, wait for SVG rendering in light and dark schemes, verify computed node fills match `--color-surface`, and verify switching from light to dark redraws/re-colors the diagram with dark `--color-surface`.
- Change `src/devops_cli/ai/diagram.py` (`generate_architecture_diagram`, `generate_threat_diagram`) and `tests/ai/test_ai_diagram.py` from `graph TD`/`graph LR` to `flowchart TD`/`flowchart LR`.
- Migrate the 23 tracked Markdown Mermaid `graph` headers to `flowchart`, add a local `pygrep` hook (`pygrep-mermaid-graph` with `--multiline`) in `.pre-commit-config.yaml`, and mark `#4755 (done)` in `docs/DESIGN.md`.

## Capabilities

### New Capabilities

- `docs-site`: Mermaid diagram rendering, design-token theming across light and dark modes, `flowchart` migration, and pre-commit `graph` header guard.

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/ai/diagram.py`
- Stylesheets, CI scripts, hooks & docs: `docs/assets/css/site/theme.css`, `.github/scripts/docs_theme_check.py`, `.pre-commit-config.yaml`, `docs/DESIGN.md`, `docs/DEVCONTAINER_USAGE.md`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/**/*.md`
- Tests: `tests/ai/test_ai_diagram.py`, `tests/docs/test_docs_theme_check.py`, `tests/design/test_design_spec.py`

## Feasibility

- Verified `zensical==0.1.5` and `zensical-ui==0.0.44` via `uv sync --group docs` and `uv run devops docs site build --strict` (built 147 pages including all 7 docs-site pages containing Mermaid blocks).
- Verified in `zensical_ui`'s `main.5cb9f1ba.min.css` and `bundle.ef37db6d.min.js` that Zensical renders `<pre class="mermaid">` blocks into closed shadow roots using `--md-mermaid-*` CSS variables, which default to `--md-accent-fg-color--transparent` unless mapped in `docs/assets/css/site/theme.css`.
- Verified `tests/design/test_design_spec.py` requires every `--*` declaration under `[data-md-color-scheme="default"], [data-md-color-scheme="slate"]` in `theme.css` to use a single `var(--<token>)` declared in `tokens-base.css`, `tokens-light.css`, or `tokens-dark-docs.css`.
- Verified `pre-commit` 4.7.0 `language: pygrep` inspects line-by-line by default and requires `args: [--multiline]` to match multi-line ```` ```mermaid\ngraph ```` fences.

## Existing Tool Considered

Zensical (`zensical/zensical`, MIT, maintained) provides native Mermaid rendering via `pymdownx.superfences` and `--md-mermaid-*` CSS properties. Pre-commit (`pre-commit`, MIT, maintained) provides `language: pygrep` with `--multiline`. Existing `pytest`, `playwright`, and `tests/design/` enforce theme variables and contrast without introducing new runtime dependencies.
