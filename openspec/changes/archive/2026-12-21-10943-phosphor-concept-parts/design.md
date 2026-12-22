# Design: #10943

Each part follows the rules of the layer: a class name that starts with `phosphor-`, a part with `__`, a variant with `--`, and each length as a token variable or a `calc()` of token variables.

- **28 px and 68 px.** The card icon, the logo mark and the mark of an 88x31 button are `calc(var(--space-6) + var(--space-1))`. The text of an 88x31 button is `calc(var(--space-16) + var(--space-1))` at most. The file gives the 88 px and the 31 px of the button in the same form.
- **Box of the button parts.** The concept and the site set `box-sizing: border-box` on each element. The layer sets no style on a bare element, so the mark and the text of the button get the declaration. Without it, the mark is 36 px and the text is 76 px.
- **Hero heading.** The largest width is `calc(var(--font-size-3xl) * 9)`, and from 75rem `calc(var(--font-size-3xl) * 1.6 * 9)`. A zero of Source Sans 3 is 0.497 of the font size wide, so 18 characters are 8.95 times the font size. The width follows the font size token, not the font that the browser loads.
- **Steps.** The variant `--total` has its own `content`. If the rule of each steps list read `--phosphor-steps-total`, a list on a page that sets no total had an invalid `content` and lost its counter. The page gives the total as a CSS string, such as `"03"`, because `content` cannot make a number with a leading zero from a custom property.
- **Line art.** The parts are parts of `phosphor-hero`, the block that holds `__art`. A stroke with no part keeps the phosphor color. `__grid`, `__muted` and `__accent` give the three other stroke colors, and `__face`, `__dot` and `__led` give a fill with no stroke. With the amber color of a LED, these are the five colors of the concept.
- **Logo.** `__logo` is the slot of the mark: its size, no fill and the line-art glow. `__accent` gives the accent color to a part of the brand name.

## Differences from the concept that stay

- The `h1` of the hero and of the 404 page do not grow with the page width (`5vw`, `9vw`). The rule "Display heading" of `docs/DESIGN.md` gives one step, at 75rem and at 40rem, and a viewport unit has no token. The hero heading is thus smaller than in the concept between 720 px and 1200 px.
- The hero `h1` has no `letter-spacing: -0.01em`: the base has no token for a letter space.
- The largest width of the hero `h1` is 518.4 px and 324 px (515.2 px and 322.0 px in the concept).
- A stroke of the line art is 1.5 px (`chart.stroke.data`). The concept draws the pods and the link at 1.25 px.
- The drawing of the logo, the blink of its cursor, the dash pattern of a link and the fade of the filled shapes stay with the site: the layer gives only the slot, the colors and the glow.

## Rejected alternatives

- **A token `size.hero-measure` of `18ch`.** Rejected: a dimension of the DTCG format 2025.10 has the unit `px` or `rem` only. Style Dictionary builds the value, but the token files then do not obey their `$schema`.
- **Tokens for 28 px and 68 px (`size.card-icon`, `size.button-88x31-mark`, `size.button-88x31-text`).** Rejected: the spacing tokens give the two values, as they give the 88 px and the 31 px. Three tokens with one use each make the token set larger for no new value.
- **A logo mark of `space.6` (24 px).** Rejected: the mark of the concept is 28 px.
- **`-webkit-line-clamp: 2` on the text of an 88x31 button.** Rejected: the concept has no clamp. The height of the button and `overflow: hidden` limit the text.
- **A block `phosphor-art` or custom properties `--phosphor-art-1` to `--phosphor-art-5`.** Rejected: a twelfth block is a twelfth component, and the line art is a part of the hero frame. A property with a number gives no meaning to a color.
- **The total of the steps in the rule of each list.** Rejected: see "Steps".
- **Fluid sizes with `clamp()` and `vw`.** Rejected: see "Differences from the concept that stay".
