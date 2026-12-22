# Design

## Decisions

### 1. The meter is a `<meter>` element
The browser gives the role, the value and the limits to a screen reader. It draws the length from the attribute `value` and the color from `low`, `high` and `optimum`. Thus a page with a strict `style-src` needs no style attribute, and no class repeats the state. Chromium and WebKit have one pseudo-element for each region, and Firefox has one pseudo-element and a pseudo-class for each region. An unknown pseudo-element makes a selector list invalid, so each engine has its own rules.

Chromium sets `top` on the track for a track of half height. `position: static` puts the track into its box, and the browser test compares the two.

### 2. The text gives the value and the state of a meter
Light warn and error are close for a reader with deuteranopia (`docs/DESIGN.md`, "Palette"). Thus the text above the meter gives the value, and a value in a higher region also has a status mark.

### 3. The status mark has the form of the reports
The box, the text and the four colors are the declarations of `.status-mark` in `report.css`, and a test compares them. The shapes are the shapes of `report.html.j2`, and `docs/DESIGN.md` gives them, because a stylesheet cannot give an inline SVG. The word sets the baseline of the mark. In the reports, the shape sets it, and the word is 3 px higher than the text of its row.

### 4. An error text is a status mark
The alert box of the start page has a border and a tint, but no shape. The status mark gives the shape, the word and the color that T6 asks for, so one more part has no purpose.

### 5. The status takes the place of the number
`__status` has the place of `__id`, as on the live start page, so the marks of a grid are in one column. A card has a number or a status. A long status goes to a second line and is not cut, because a cut status loses its cause.

### 6. A metric value has the color of the text
The start page shows the values in `color.phosphor`. The token table gives that color to prompts, hot keys and tags, and a green value beside a red status can look like a good state. Thus the value has `color.fg`. The label has 14 px, because 12 px is only for chart ticks.

### 7. The selected state is the ARIA attribute
`aria-pressed` is for a button and `aria-current` is for a link. The attribute is necessary for a screen reader, so a second class can only disagree with it.

### 8. System colors only with forced colors
In this mode the browser removes each background, so the selected item and the value of a meter disappear. System colors are not color literals, and the rule `css-color-literal` accepts them.

## Rejected alternatives

- **A `div` with `role="meter"`.** The value needs a style attribute, which a strict `style-src` blocks, or a script. The page must also write `aria-valuenow`, `aria-valuemin` and `aria-valuemax`.
- **`<progress>`.** It is for the progress of a task. It has no limits, so the state needs a class.
- **A class for each state of the meter.** The attributes `low`, `high` and `optimum` give the state already.
- **The shape as a CSS mask.** `docs/DESIGN.md` asks for an inline SVG, and a data URL in the stylesheet is a second copy of each shape.
- **A mono face for each row header.** T3 asks for Source Sans 3. Only an identifier has the mono face, with `__name`.
- **`overflow-wrap: anywhere` on the word of a status.** At 400 px, a table column then breaks "Fail" after the letter "i".

## Limits

- Browsers do not agree on a value that is equal to a limit: with `low="70"`, 70 is OK in Chromium and WebKit, and Warn in Firefox.
- WebKit has no forced colors mode, and the test covers Google Chrome. The renders of Firefox and WebKit are a manual check.
