# Proposal: #10943

## Why
The phosphor layer omits eight parts of the concept that it follows (#10943). The first site that uses the layer (retric-ai/retric.ai) holds a rule of its own for each part. Each other site of the owner must then copy the rules, and the copies can become different.

## What Changes
- `src/devops_cli/design/css/phosphor.css` gets these parts and variants:
  1. Card: `phosphor-card__head` and `phosphor-card__icon`.
  2. Section rule: the variant `phosphor-rule--center`.
  3. Brand of the menu bar: `phosphor-menu__logo` and `phosphor-menu__accent`.
  4. Steps: the variant `phosphor-steps--total`, which reads the number of steps from `--phosphor-steps-total`.
  5. 88x31 button: a mark of 28 px and a text of 68 px at most, each with `box-sizing: border-box`.
  6. Hero `h1`: a largest width of 9 times its font size, which is 18 characters.
  7. 404 page: `padding-block: var(--space-12)` on the screen panel.
  8. Line art: `phosphor-hero__grid`, `__muted`, `__accent`, `__face`, `__dot` and `__led`.
- `tests/design/test_phosphor.py`: six tests of the declarations, with one test that compares the parts and the variants of the stylesheet with the table "Components", and one browser test.
- `docs/DESIGN.md`: the table "Components", the paragraph of the hero frame and the rules "Display heading" and "Sizes" name the parts and the sizes.

## Capabilities
- Modified: `design-tokens`.

## Impact
A page that uses the classes of the layer today changes in three places. The hero `h1` is 324 px wide at most below 75rem and 518.4 px from 75rem (640 px before). The mark of an 88x31 button is 28 px wide at least (32 px before on a page that sets no `box-sizing`), and its text is 68 px wide at most, so the text `view source` of the docs site goes onto two lines, as in the concept. The panel of a 404 page has 48 px above and below its text (24 px before). A site that holds a copy of the layer gets the parts when it runs `devops design export` again. The export writes the same five files. No token changes, so the token counts stay.

## Feasibility
- `phosphor.css` on `origin/main` (`e80361566`) holds none of the eight parts: a search for `__head`, `__icon`, `--center`, `__logo`, `__accent`, `--total`, `__grid`, `__face`, `__dot` and `__led` finds no rule, the hero `h1` has `max-width: var(--size-measure)`, and no rule sets the padding of the panel of the 404 page.
- The site rules of retric-ai/retric.ai (`assets/site.css`, block "Parts of the concept that the design base does not have") give each part with token variables only, but the `18ch`, the `5vw` and the `-0.01em` of the hero `h1`.
- In Chromium 159, `18ch` of the concept heading is 515.2 px at 57.6 px and 322.0 px at 36 px with Source Sans 3. Nine times the font size is 518.4 px and 324 px.
- The DTCG schema `https://www.designtokens.org/schemas/2025.10/format.json` allows the units `px` and `rem` only for a dimension.

## Existing Tool Considered
No tool is necessary: the change is CSS rules in the stylesheet that the project owns, built from the tokens that Style Dictionary writes.
