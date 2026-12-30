# Design

## Context

A study read technoscaper at 5604def and found 78 patterns. A second reader checked each one against the source: 28 confirmed, 48 corrected, 2 used only once and none refuted. A survey listed the surfaces of all dan-petty repositories, with the patterns that help and that harm each one.

## Goals / Non-Goals

**Goals:**

- Write the patterns that hold outside a 3D page as short, numbered rules.
- Tell for each surface if it has a drawing.
- Give a value with no reading a state of its own.

**Non-Goals:**

- Change a page, a README, a dashboard or a check of another repository.
- Change a token, a chart rule for measured values or the page frame.
- Copy the patterns that only a 3D page needs, such as the camera, touch and the drawing budget.

## Decisions

- **Rules by family.** D, F and P join C and T, so a review can name a rule by its number.
- **The limit of 15 boxes stays.** Technoscaper permits 16, but its data has 14 or fewer.
- **A dash has one meaning in a drawing and another one in a chart.** C7 uses the dash as the sign of a series. D8 says that it does not apply to charts.
- **Estimates stay out of C10.** C10 shows measured intervals only. F4 holds the form of an own estimate, and C10 points to it.
- **One `style` line is permitted.** `stroke-dasharray` has no color, GitHub draws it, and technoscaper makes the dashed frame from it.
- **A picture is taken at 800 x 420 px with a scale of 1.5.** The names of its boxes then have 19.5 px in a file of 1200 x 630 px, so they keep 12 px on a column of 800 px.
- **A palette of 256 colors.** The hook `check-added-large-files` refuses a file of more than 500 KiB, and a dark picture has 574 KiB to 652 KiB.
- **"Not known" is neutral.** It has the color of Info and another shape, because the shape and the word carry the state.
- **The hash is a `sha256sum` file.** A standard command checks it, so the rule needs no code.

## Rejected alternatives

- **A second design system for the look of technoscaper.** Its frame is for one large drawing with a panel. The survey found that depth makes dashboards, tables, logs and the resume harder to read. ADR 0083 has the options for the tool.
- **A change of C10 to permit estimates.** C10 shows measured intervals only, and a reader cannot tell a measured band from an estimated one.
- **`==>` for the main flow.** Technoscaper draws it thinner than `-->`, and its 90 diagrams use it zero times.
- **WebP pictures.** They have 42 KiB to 79 KiB, but the upload form for the preview card of a GitHub repository takes PNG, JPG or GIF. One format serves each surface.

## Risks / Trade-offs

- A rule with no check can be forgotten. The numbers of the rules and the chroma of the grounds have a test. The limits D4 and D5 get their check with the item of the Mermaid diagrams.
- A picture in a README stops the build of a docs site until the Vue renderer accepts it. The section "Make a picture" says so, and the follow-up item removes the limit.
