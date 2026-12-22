## MODIFIED Requirements

### Requirement: Hosted service UI bundles for Argo CD and Gitea
`make design-tokens` SHALL build light (`:root`), dark (`:root`), and auto (class) bundles for `argocd`, and one override bundle for `gitea` scoped to `gitea-light`, `gitea-dark`, and `gitea-auto`, under `src/devops_cli/design/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundle (`"light"`, `"dark"`, `"auto"` for `argocd`; `"auto"` only for `gitea`, raising `ValidationError` otherwise).

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")` and `hosted_css("gitea", "auto")`
- **THEN** `argocd` contains base/light `:root` tokens, `:root:has(.theme-dark)` overrides, no `prefers-color-scheme`, and its map; and `gitea` contains base tokens, light/dark/auto `html[data-theme=...]` token rules, and its scoped map with no `@import` or `--is-dark-theme`

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains `-light.css`, `-dark.css`, and `.css` for `argocd`, and only `gitea.css` for `gitea` (no `gitea-light.css` or `gitea-dark.css`)

#### Scenario: Gitea rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("gitea", "light")` or `hosted_css("gitea", "dark")`
- **THEN** `hosted_css` raises `ValidationError`

## ADDED Requirements

### Requirement: Argo CD bundle follows the theme class
The bundle `argocd.css` SHALL take its dark tokens and its `color-scheme` from the class `theme-dark` that Argo CD sets on an element of the page, and SHALL NOT read the system theme. A page with no theme class SHALL be light. `argocd-light.css` and `argocd-dark.css` SHALL keep one theme and one `color-scheme`, whatever the class and the system theme are. The icon of an item of the sidebar SHALL have the color of the item.

#### Scenario: Argo CD page has the opposite system theme
- **WHEN** a browser test loads a page inside the layout of Argo CD with each pair of system theme and theme class
- **THEN** the page has `color.bg`, `color.fg` and the color scheme of the theme class, and the page text, the link, the field text, the items of the sidebar and the button have 4.5:1 or more
- **AND** the icon of each item of the sidebar, also of the open page, has the color of the item and 3:1 or more

#### Scenario: Error page has no theme class
- **WHEN** a browser test loads the error page of Argo CD with no theme class and with the dark background that the layout leaves in the style attribute of the body
- **THEN** the text and the link have 4.5:1 or more

#### Scenario: Standalone Argo CD bundle ignores the signals
- **WHEN** a browser test loads `argocd-light.css` and `argocd-dark.css` with each system theme and each theme class
- **THEN** the login panel has `color.bg` and the page has the color scheme of the theme that the file names

### Requirement: Argo CD login page has one ground in each theme
The Argo CD map SHALL give `color.bg` to the panel of the login page and to the word between the two login ways. The fields SHALL be transparent, so that the panel is their ground. Each text of the panel MUST have a WCAG 2.x contrast of 4.5:1 or more in both themes, also under the pointer and with the focus. Each rule SHALL win against the styles of Argo CD that load before the bundle and after it.

#### Scenario: Login page in each pair of themes
- **WHEN** a browser test loads the upstream markup of the login page with each system theme, with the class `theme-light`, `theme-dark` and no class, and with the bundle before, between and after the styles of Argo CD
- **THEN** the panel, the separator word and the fields are on `color.bg` of the theme class, the labels, the field text, the error, the buttons and the links have 4.5:1 or more, and the fields have the color scheme of the theme class
- **AND** the labels and the separator word have `color.fg-muted`, and the line of the separator has `color.border`

#### Scenario: Theme changes after the browser filled the fields
- **WHEN** a browser test forces the state `:autofill` on the fields and then changes the theme class immediately, in each direction
- **THEN** each field is on `color.bg` of the new theme, and its text has 4.5:1 or more

### Requirement: Argo CD login page shows the pointer and the keyboard focus
A button of the login page under the pointer SHALL have `color.bg` on `color.fg`. A link or a button with the keyboard focus SHALL have an outline with 3:1 or more on the panel.

#### Scenario: Pointer and keyboard focus on the login page
- **WHEN** the browser test puts the pointer on each button and the focus on each link and button of the login page
- **THEN** the button under the pointer has `color.bg` on `color.fg`, and the focused element has an outline of 2 px or more with 3:1 or more on the panel
