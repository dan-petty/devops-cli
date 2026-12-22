# Design

## Decisions

### 1. The selector is `:root:has(.theme-dark)`
The class is on an element in the page, not on `html` or `body`. The body and the login page are outside that element, and they need the tokens. `:has()` lets the root read the class, so each element gets one set of tokens. The selector is stronger than `:root`, so the order of the two token blocks has no effect. A browser with no `:has()` shows the light tokens.

### 2. `color-scheme` is a token of the two Argo CD configs
The three bundles share one map, but each needs its own color scheme. The key `tokens` of the Style Dictionary config adds `--color-scheme: light` or `dark` to the same rule as the colors. The map holds one line, `color-scheme: var(--color-scheme)`, so the two cannot disagree. The shared token files do not change, because only Argo CD needs the token.

### 3. The login page has the ground `color.bg`
Issue #11045 asks for one ground for the panel and the fields. `color.bg` keeps the white panel in the light theme and the line under each field, as upstream draws it. The field line is `color.border-strong`, and it is `color.focus` with the focus, because Argo CD removes the outline of a field.

### 4. Selectors win, not the order
The rules of the login page start with `.login`, which makes each one stronger than the upstream rule. The tests load the bundle before, between and after the styles of Argo CD.

### 5. One `!important`
The layout of Argo CD writes the body background into the style attribute and never removes it. The error page of Argo CD has no theme class, so its tokens are light. With no `!important`, its text is dark on the dark background that stays. No selector wins against a style attribute.

## Rejected alternatives

- **Tokens on `.theme-dark` only.** The login page and the body are outside that element, so they stay light, and the login page does not follow the setting of the reader.
- **A light login page in each theme.** It needs a second copy of the light tokens on `.login`, and the native controls of that page then need a second signal.
- **`color.surface` for the panel.** The fields then have a second ground, and the light panel changes from white to grey for no gain.
- **`color-scheme` in the shared token files.** Each page of the docs site, the report and the web UI sets it with its own rule, so a token there has no reader.
- **Three small CSS files for `color-scheme`.** They add three files and three parts of `cat` in the `Makefile` for one word each.

## Limits

- The label of a form row inside the light layout keeps the upstream color `#6D7F8B`, which has 4.15:1 on white. The issue covers the login page.
- Between the first paint and the first theme class, a page of the dark theme is light.
