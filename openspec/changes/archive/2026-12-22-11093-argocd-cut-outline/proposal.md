# Proposal: #11093

## Why

The rule of #11062 puts the focus outline of each link outside the link. Argo CD hides the overflow of many parents of a link, so the page cuts the outline. The revision link in SYNC STATUS shows no side of it at a page width of 1100 px. A label of a form field has 3.08:1 in the light theme and 4.17:1 in the dark theme while its field has the focus.

## What Changes

- The outline of a focused link is inside the link, with the negative offset that upstream uses for its row links. One general rule does this, with no list of the parts that cut an outline.
- The outline of a focused button stays outside, and a focused button is above the next button. It also stays outside for a link that has the look of a button or holds a button or an image. The same applies to a link in a detail row.
- The label of a focused field has `color.accent` on each page. The source fields and the revision fields keep the upstream colors. One rule replaces the rule of the login page, and it also covers a text area.
- The browser tests read the pixels of the outline, and they read the label of a focused field.
- `docs/DESIGN.md` has the new state, and it states the effect of the limit of a filled field.

The change fits one pull request.

## Capabilities

- `design-tokens`: the reader sees the complete focus outline on the pages of Argo CD, and each form label is readable in each state.

## Impact

- `argocd.css`, `argocd-light.css` and `argocd-dark.css` change. A page with no focus looks the same.
- No command, API or manifest changes.

## Feasibility

Measured with the compiled styles of Argo CD v3.6.6 and the bundle of `main`, in Chromium 159, with the focus from the keyboard:

- The revision link shows 0 of 4 sides at 1100 px and 1 of 4 at 1400 px. The first breadcrumb has no left side. The row link of the virtual list has no left side and no right side.
- With an offset of -2 px, each of these links shows its four sides, in both themes.
- The upstream rule `.argo-field-container > .argo-field:focus + label.argo-label-placeholder` has the specificity (0,4,1). It wins against `body .theme-light .argo-form-row label` with (0,2,2).

## Existing Tool Considered

None applies. The change edits two rules of the map `argocd.css`, and Style Dictionary builds the bundles (`make design-tokens`). Cost: about 5,000 tokens and 1 hour with the tests.
