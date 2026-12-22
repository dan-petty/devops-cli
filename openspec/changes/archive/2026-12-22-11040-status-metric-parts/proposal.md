# Proposal: #11040

## Why
The start page of dan-petty/homelab uses the phosphor layer, and the layer has no part for service status and metrics (#11040). The page puts the status into the slot for a number and the metrics into the slot for tags. It also holds its own rules for a status mark, a table, a meter, a field, a selected menu button and an error text. Each next page with service status must write these rules again, and the copies can become different.

## What Changes
- `src/devops_cli/design/css/phosphor.css` gets:
  1. Card: `phosphor-card__status` on the top border and `phosphor-card__metrics` for a `dl` of metrics.
  2. `phosphor-status` with `--ok`, `--warn`, `--fail` and `--info`, in the form of the status mark of the reports.
  3. `phosphor-meter`, the class of a `<meter>`.
  4. `phosphor-table` with `__box`, `__number` and `__name`, after the table rules T2 to T4 and T7.
  5. `phosphor-field`, the class of a text input or a search input.
  6. Menu item: no browser style on a button, one height for a link and a button, and the selected state from `aria-pressed` and `aria-current`.
  7. One `@media (forced-colors: active)` block for the selected item and the meter.
- An error text of a page gets no part. It is a status mark `--fail` with `role="alert"`.
- `docs/DESIGN.md` names each part, gives its markup and states the rules for a selected state and for forced colors.
- `tests/design/test_phosphor.py` gets the browser tests of the parts and the comparison with the reports.

The change fits one pull request.

## Capabilities
- Modified: `design-tokens`.

## Impact
No page changes with this pull request. The Vue docs site uses the menu item, and its pages are equal to the pixel before and after the change: the UI bundle of the site sets `box-sizing: border-box` already. On a page with no such reset, a menu link is 27.6 px high and not 32 px. The export writes the same five files, and no token changes. A page gets the parts when it runs `devops design export` again. The reports do not change (#11011 holds their faults).

## Feasibility
- The page rules are in dan-petty/homelab, `startpage-ui/src/styles.css`: `.status-mark`, `.alert`, `.meter`, `.table`, `.table-box`, `.filter input`, `button.phosphor-menu__item` and `.tile__metrics`. Its `src/design/phosphor.css` is equal to the file of this repository.
- `<meter>`: Chromium 159, Firefox 159 and WebKit 27.2 of the Playwright image draw the length and the three region colors from the attributes, on a page whose content security policy allows no style attribute.
- Forced colors: Firefox 159 with its accessibility colors shows no value of a `<meter>` when the stylesheet has no rule for this mode. With the rule, Chromium and Firefox show the value and the track.

## Existing Tool Considered
Hummingbird 1.4.1 (`@hummingbirdui/hummingbird`, MIT, [ADR 0075](../../../../docs/adr/0075-vue-hummingbird-and-openui-build-web-uis.md)) has a badge, a table, a progress bar and an input. It cannot give the parts to a page that loads only the five exported CSS files. Read in the installed package:
- `src/components/*.css` is source for Tailwind CSS: 33 of the 36 files hold `@utility` blocks, and the files of the badge, the table, the progress bar, the input and the button call `@apply` 54 times. A browser reads neither, so the page needs a Tailwind build.
- The built file `dist/hummingbird.css` needs no build. It has 295,038 bytes, against 28,962 for `phosphor.css` with the new parts. Its layer `base` resets bare elements (`*`, `html`, `table`, `button`), which the layer must not do, and its colors and its font are not the tokens.
- The forms are different: a badge is a pill with a ground, a table has 16 px of padding and no 2 px rule, and a progress bar gets its width from a style attribute.
- The package holds no `meter`, no `aria-pressed`, no `aria-current` and no `forced-colors` (0 matches in `src/components` and `dist/hummingbird.css`). It has no slot on a card border.

A page of the shared web UI bundle continues to use Hummingbird. The parts use the native elements `<meter>`, `<table>`, `<input>` and `<button>`, so the cost is CSS rules only: about 250 lines. The cost to build and to keep them is about 60,000 tokens and one day. This change deletes no internal code. The rules of the start page go with the homelab item.
