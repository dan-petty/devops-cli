# Spec Delta

## ADDED Requirements

### Requirement: Each part of the hero prompt shows after the one-time intro

When the reader allows motion and each animation of the hero prompt has ended, the typed command SHALL have no clipped part, and the cursor and the output line SHALL be opaque. The animation of the output line SHALL put its jump at the start of the step.

#### Scenario: The output line is opaque after the intro in Google Chrome

- **WHEN** Google Chrome loads a page with the stylesheet and a hero prompt with motion allowed, and each animation of the page has finished
- **THEN** the computed opacity of `.phosphor-hero__output` and of `.phosphor-hero__cursor` is `1`, and the clip path of `.phosphor-hero__typed` is `inset(0px 0% 0px 0px)`

#### Scenario: The prompt shows with reduced motion

- **WHEN** Google Chrome loads the same page with reduced motion
- **THEN** the two opacities are `1` and the typed command has no clip path
