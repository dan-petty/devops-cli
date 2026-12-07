# Design

## Decisions
- Build `tokens-homepage-light.css` under `:root` and `tokens-homepage-dark.css` under `html.dark` using Style Dictionary's `css/variables` format with `outputReferences: true` and `log.warnings: "error"`.
- Concatenate `tokens-base.css`, `tokens-homepage-light.css`, `tokens-homepage-dark.css`, and `css/hosted/homepage.css` into `src/devops_cli/design/hosted/homepage.css` because Homepage loads a single `custom.css` file.
- Restrict `hosted_css("homepage", mode)` to `mode == "auto"` so callers cannot request non-existent `homepage-light.css` or `homepage-dark.css` bundles.
- Keep Homepage's Tailwind `R G B` channel variables untouched (`color: stone` in `settings.yaml`) and override surface, text, link, border, status, and focus rules with `var(--...)` token variables.

## Rejected alternatives
- **Hand-written `custom.css` in `dan-petty/homelab`:** Rejected because it duplicates hex values from `design/tokens/*.tokens.json` and drifts on token updates (`AGENTS.md` rule 11).
- **Custom Style Dictionary format for Tailwind `R G B` channel variables (`--color-50`..`--color-900`):** Rejected because ADR 0024 restricts the token pipeline to built-in Style Dictionary formats (`css/variables`) and `tailwind.config.js` expects space-separated RGB channels.
