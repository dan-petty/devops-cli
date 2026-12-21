# Spec Delta

## ADDED Requirements

### Requirement: The gaps of a link card and of a step follow the concept

`phosphor.css` SHALL give the mode of a link-card path a right margin of `space.1`, and the title of a link card and the title of a step a bottom margin of `space.4`. The title of a card that is not a link card SHALL keep a bottom margin of `space.3`.

#### Scenario: The four declarations hold the token values

- **WHEN** the test reads the declarations of `.phosphor-card h3`, `.phosphor-link-card h3`, `.phosphor-steps h3` and `.phosphor-link-card__mode`
- **THEN** the margins are `0 0 var(--space-3)`, `var(--space-4)`, `0 0 var(--space-4)` and `var(--space-1)`

#### Scenario: A long path stays on one line

- **WHEN** Google Chrome draws a link card whose path `drwxr-xr-x retric-ai/github-actions/` has a box of 36.58 ch
- **THEN** the path is one line high, the gap after the mode is 4 px and the title has 16 px below it
