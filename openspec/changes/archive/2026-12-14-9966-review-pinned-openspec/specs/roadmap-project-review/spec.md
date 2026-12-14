# roadmap-project-review Specification

## ADDED Requirements

### Requirement: The OpenSpec reader runs the pinned openspec
The `openspec` reader SHALL run the `openspec` on PATH, which the image pins. It SHALL run no `openspec` that the checkout of the reviewed repository holds.

#### Scenario: The checkout commits its own openspec
- **WHEN** the fixture repository commits an executable `node_modules/.bin/openspec`
- **THEN** each `openspec` run of the reader starts the program `openspec` on PATH
