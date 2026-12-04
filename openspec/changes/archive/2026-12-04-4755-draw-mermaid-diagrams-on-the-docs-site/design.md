# Design

## Decisions

- **Use Zensical's native Mermaid renderer with `--md-mermaid-*` CSS variables in `docs/assets/css/site/theme.css`.** `zensical.toml` already configures `pymdownx.superfences` for `mermaid`, and Zensical's bundle draws each `<pre class="mermaid">` into a shadow root whose styles read `--md-mermaid-*` custom properties. Mapping `--md-mermaid-node-bg-color: var(--color-surface)`, `--md-mermaid-node-fg-color: var(--color-border-strong)`, `--md-mermaid-label-bg-color: var(--color-bg)`, `--md-mermaid-label-fg-color: var(--color-fg)`, `--md-mermaid-edge-color: var(--color-fg-muted)`, `--md-mermaid-font-family: var(--font-family-sans)`, and high-contrast sequence token mappings directly inside `[data-md-color-scheme="default"], [data-md-color-scheme="slate"]` satisfies both `test_design_spec.py` (`var_reference` single token requirement) and live light/dark switching without custom JavaScript.
- **Keep `--md-mermaid-*` mappings cascading dynamically across theme switches.** Because CSS custom properties inherit into shadow DOM boundaries, changing `data-md-color-scheme` between `default` and `slate` immediately updates computed fills inside rendered Mermaid SVGs.
- **Instrument closed shadow roots in `.github/scripts/docs_theme_check.py` via `add_init_script`.** Zensical attaches closed shadow roots (`attachShadow({mode: "closed"})`) for diagram isolation. A test-only init script on the Playwright context captures shadow roots in a `WeakMap` (`__testShadowRoot`) so headless Chrome verification can assert SVG presence, absence of unrendered `<pre class="mermaid">`, computed node fill matching `--color-surface`, and theme toggle updates from `default` to `slate` across every built page with Mermaid blocks.
- **Emit `flowchart` instead of `graph` in `src/devops_cli/ai/diagram.py` and tracked Markdown.** Replace all 23 tracked ```` ```mermaid\s+graph\b ```` blocks and update `generate_architecture_diagram` (`flowchart TD`) and `generate_threat_diagram` (`flowchart LR`).
- **Use local `pygrep` with `args: [--multiline]` in `.pre-commit-config.yaml`.** `pre-commit` runs `pygrep` line-by-line unless `--multiline` is supplied; `--multiline` enables `re.MULTILINE | re.DOTALL` so `(?m)^```mermaid\s+graph\b` rejects `graph` headers across the newline boundary.

## Rejected alternatives

- **Load Mermaid from jsDelivr with custom JS `mermaid.initialize` / `themeVariables`.** Duplicates Zensical's built-in Mermaid pipeline and adds external CDN pinning and custom JavaScript to maintain.
- **Reference `--md-mermaid-node-bg-color` indirectly or use fallback font lists in `theme.css`.** Fails `tests/design/test_design_spec.py`, which requires every `--*` custom property under the scheme selector to be a single `var(--<declared-token>)`.
- **Use `pygrep` without `--multiline`.** Reads line-by-line and never matches ```` ```mermaid\ngraph ```` split across two lines.
