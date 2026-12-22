# Proposal: #11045

## Why
The bundle `argocd.css` takes its dark colors from the system theme. Argo CD takes its theme from a setting of the reader, and its login page has a white panel in each theme. With a dark system theme, the fields of the login page are dark boxes on a white panel, and the labels are almost invisible (1.23:1). A page of the light Argo CD theme is also wrong with a dark system theme: the text of a field is dark on a dark ground.

## What Changes
- `design/sd/hosted/argocd-dark.json` builds the dark tokens of `argocd.css` on `:root:has(.theme-dark)` and not under `@media (prefers-color-scheme: dark)`.
- The two Argo CD configs hold one more token, `color-scheme`. The map reads it on `:root`, so the native controls follow the same signal in `argocd.css`, `argocd-light.css` and `argocd-dark.css`.
- The map gives the login panel and the separator word one ground, and makes the fields transparent. It gives the labels, the links, the buttons and the error a token color.
- The map gives each button of the login page a state under the pointer, and each link and button a visible keyboard focus.
- The icons of the sidebar take the color of their item, because the light sidebar now also shows with a dark system theme.
- The map sets the background of the body with `!important`, for the error page of Argo CD, which has no theme class.
- Browser tests load the upstream markup with the upstream rules. `docs/DESIGN.md` states the signal.

## Capabilities
- `design-tokens` (modified): the bundles of the hosted service UIs name the class signal, and three new requirements hold the theme signal, the login page and its states.

## Impact
A reader who sets the theme of Argo CD to light or dark gets that theme on each page. The setting `auto` gives the same result as before, because Argo CD writes the system theme into the class. The login page is dark when the theme is dark. A cluster gets the change when it copies the new `argocd.css`.

## Feasibility
Read in the source of Argo CD v3.6.6 on 2026-12-22:
- `ui/src/app/app.tsx`: `ThemeWrapper` always draws an element with the class `theme-light` or `theme-dark`, also on the login route. The login page is a sibling of this element.
- `ui/src/app/shared/components/layout/layout.tsx`: `Layout` draws the class on an element inside `#app`, and writes `#dee6eb` or `#100f0f` into the style attribute of the body.
- `ui/src/app/app.tsx`: the login page is a lazy chunk, and `style-loader` adds its styles when the chunk loads. `bootstrapAppSession` adds the link of `ui.cssurl` before that. So the styles of the login page come after the bundle.
- `ui/src/app/login/components/login.scss`: the panel and the separator word have the background `#fff`.
- `ui/src/app/sidebar/sidebar.scss`: an icon of the sidebar is white, and the icon of the open page is `#fe733f`.
- argo-ui `src/styles/elements/form-controls.scss`: a field in the state `:autofill` has a transition of its background of 5000 s.
- argo-ui also has the rule `body button, body a, body span, body input { outline: none !important }`.

## Existing Tool Considered
Style Dictionary builds the output with its built-in format `css/variables`: a selector and an inline token of the config are enough. The option `ui.cssurl` of Argo CD stays the only option that the change uses.
