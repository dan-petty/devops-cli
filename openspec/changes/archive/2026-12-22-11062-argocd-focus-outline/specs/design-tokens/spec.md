## ADDED Requirements

### Requirement: Argo CD layout pages show keyboard focus and readable form labels

The Argo CD map `src/devops_cli/design/css/hosted/argocd.css` SHALL give each focused link and button (`a:focus-visible`, `button:focus-visible`) a solid `color.focus` outline of `var(--border-width-focus)` with positive offset using `!important`, and SHALL give `.argo-form-row label` the token `color.fg-muted` on themed pages regardless of stylesheet load order.

#### Scenario: Focus outline and form-row label in the Argo CD layout
- **WHEN** a browser test loads the upstream layout markup of Argo CD with each pair of system theme and theme class
- **THEN** each focused link and button (`.sidebar__nav-item`, `.sidebar__nav-item--active`, `#text a`, `.argo-button--base`) has a solid outline of 2 px or more with offset of 1 px or more and contrast of 3:1 or more against its surrounding ground
- **AND** `label[for="name"]` inside `.argo-form-row` has `color.fg-muted` and contrast of 4.5:1 or more in both themes
