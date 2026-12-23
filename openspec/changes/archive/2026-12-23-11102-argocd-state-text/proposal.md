# Proposal: #11102

## Why

The text of a plain link, a button or a menu item is hard to read in some states. In the dark theme, a link in a white box has 2.15:1 with the focus. A filled button has 2.49:1 with the focus and under the pointer, in both themes. The minimum is 4.5:1.

## What Changes

- An enabled button of the class `argo-button` has the colors of the login page on each page. With the focus it has `color.bg` on `color.accent`, and under the pointer `color.bg` on `color.fg`. One set of rules replaces the rules of the login page.
- An enabled split button and the clear buttons of the filters are filled buttons, also at rest.
- A ring of `color.bg` shows the focus outline of each half of a split button.
- A pod log toggle that is on, a regex button with an invalid pattern and a disabled split button keep the colors of `main`.
- A plain link keeps `color.accent` with the focus and under the pointer. The rule names each surface that holds plain links.
- A breadcrumb, the log out button and the links to an application have `color.accent` in each state.
- A menu has `color.bg`, its items have `color.fg` and a disabled item has `color.fg-muted`.
- The browser tests read the colors of each kind of link, button and menu item in each state.
- `docs/DESIGN.md` has the colors, and it states the texts that stay under 4.5:1.

The change fits one pull request.

## Capabilities

- `design-tokens`: a reader can read the text of the links, buttons and menus of Argo CD in each state.

## Impact

- `argocd.css`, `argocd-light.css` and `argocd-dark.css` change.
- At rest, a page changes only in the menus, breadcrumbs, split buttons, clear buttons, log out button and application links.
- No command, API or manifest changes.

## Feasibility

Measured with the compiled styles of Argo CD v3.6.6 and the bundle of `main`, in Chromium 159. The sample has 26 pages at 1400 px in both themes, with 592 links, buttons and menu items in 7 states. It holds the log toolbar with toggles that are on. The results are:

- The upstream rule `a:hover, a:focus` has the specificity (0,1,1) and wins against the rule `a` of the map.
- The upstream rules for a button in these states have the specificity (0,4,0). The rules of the login page win with (0,5,0).
- With the new rules, each text that the map colors has 5.21:1 or more in the light theme. In the dark theme, it has 6.60:1 or more.
- No text has a lower contrast than on `main`, except where both values are 4.5:1 or more.

## Existing Tool Considered

None applies. The change edits the map `argocd.css`, and Style Dictionary builds the bundles (`make design-tokens`). Cost: about 5,000 tokens and 1 hour with the tests.
