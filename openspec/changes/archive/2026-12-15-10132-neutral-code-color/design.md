# Design: Neutral inline code color (#10132)

Override `--code-color` via `@theme` and `:root` in `web/src/styles.css` so Tailwind v4 drops `--color-pink-600` from the compiled stylesheet and every `<code>` element inherits neutral monochrome emphasis (`var(--text-color-emphasis)`). Inline `:not(pre) > code` receives a subtle `var(--exec-wash)` chip background; `pre code` resets padding and background.
