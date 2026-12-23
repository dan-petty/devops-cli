# Proposal: #11093

## Why

The rule of #11062 puts the focus outline of each link outside the link. Argo CD hides the overflow of many parents of a link, so the page cuts the outline. The revision link in SYNC STATUS shows no side of it at a page width of 1100 px. A label of a form field has 3.08:1 in the light theme and 4.17:1 in the dark theme while its field has the focus.

## What Changes

- The outline of a focused link or button stays outside. The rule for links and buttons no longer sets the offset, so the row links and the sidebar items get the inside outline of upstream.
- The outline is also inside for three groups of links that a parent cuts and that have no upstream offset. These are the breadcrumbs, the links of the status panel and the application links of the resources table.
- A focused button is above the next button.
- The label of a focused field has `color.accent` on each page. The source fields and the revision fields keep the upstream colors. One rule replaces the rule of the login page, and it also covers a text area.
- The browser tests read the pixels of the outline and of the content that it goes around. They also read the label of a focused field.
- `docs/DESIGN.md` has the new state, and it states the known limits of the outline and of a filled field.

The change fits one pull request.

## Capabilities

- `design-tokens`: the reader sees the focus outline of the cut links that #11093 names, and each form label is readable in each state.

## Impact

- `argocd.css`, `argocd-light.css` and `argocd-dark.css` change. A page with no focus looks the same.
- No command, API or manifest changes.

## Feasibility

Measured with the compiled styles of Argo CD v3.6.6 and the bundle of `main`, in Chromium 159, with the focus from the keyboard:

- The revision link shows 0 of 4 sides at 1100 px and 1 of 4 at 1400 px. The first breadcrumb has no left side. The row link of the virtual list has no left side and no right side.
- With an offset of -2 px, each of these links shows its four sides, in both themes. The offset of upstream does this for the row link.
- 463 stops on 23 pages, at 1100 px and 1400 px in both themes: no stop loses a side. No pixel of a page with no focus changes.
- The upstream rule `.argo-field-container > .argo-field:focus + label.argo-label-placeholder` has the specificity (0,4,1). It wins against `body .theme-light .argo-form-row label` with (0,2,2).

## Existing Tool Considered

None applies. The change edits two rules of the map `argocd.css`, and Style Dictionary builds the bundles (`make design-tokens`). Cost: about 5,000 tokens and 1 hour with the tests.
