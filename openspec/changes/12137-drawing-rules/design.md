# Design

## Context

A study read technoscaper at 5604def and found 79 patterns. A second reader checked each one against the source: 0 refuted, 2 used once, and more than half corrected. A survey listed the surfaces of all dan-petty repositories, with the patterns that help and that harm each one.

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
- **"Not known" is neutral.** It has the color of Info and another shape, because the shape and the word carry the state.
- **The hash is a `sha256sum` file.** A standard command checks it, so the rule needs no code.

## Risks / Trade-offs

- A rule with no check can be forgotten. The numbers of the rules and the chroma of the grounds have a test. The limits D4 and D5 get their check with the item of the Mermaid diagrams.
- Published diagrams break D4 and D5 today. The rules of a target are in force when its item merges.
