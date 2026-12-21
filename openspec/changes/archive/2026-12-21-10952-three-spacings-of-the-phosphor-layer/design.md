# Design: #10952

The gap after the mode is `space.1` (4 px), the token nearest to the `0.5ch` of the concept (4.2 px at 14 px). The title of a link card gets its own `margin-bottom`, after the rule of `.phosphor-card h3` in the file, so that the title of a card with no link keeps `space.3`.

The browser test gives the path box a width in `ch` (36.58), not in px. Each monospace font of the stack (8.4 px for a character at 14 px) then gives the same number of lines: the path is on one line when 0.58 of a character is 4 px or more. The gap and the title margin in the same assert do not depend on the font.

## Rejected alternatives

- **`margin-right: 0.5ch`, as in the concept.** Rejected: the stylesheet reads sizes from tokens only, and the test of the stylesheet refuses a literal size.
- **`space.4` below the title of each card.** Rejected: the concept puts the title of a card with no link in a head row with `space.3` below it.
- **A browser test with a grid of three cards at 1280 px.** Rejected: the line has 0.9 px to spare with Source Code Pro, and a runner with another monospace font gives another result.
