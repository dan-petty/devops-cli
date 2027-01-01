# Spec Delta

## MODIFIED Requirements

### Requirement: An issue reference under Dependencies names a blocker
Refine SHALL read each `#N` under the Dependencies heading of the body as a dependency of the proposal, also in a sentence of prose, unless the requirement "A link under Dependencies names no blocker" leaves it out. It SHALL keep this dependency when the proposal of the model leaves it out. Only an edit of the body or the close of the issue SHALL end this dependency.

#### Scenario: A blocker list item, a line of references and a Merge first line
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the list item `- #4989`, the paragraph `#5134, #5135` and the paragraph `Merge first: #5136`
- **THEN** `body_dependencies` returns `[4989, 5134, 5135, 5136]` in the order of the section

#### Scenario: A paragraph that opens with references and goes on in prose
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `#4884, #4889, #3917. The scheduled reindex waits for #4566.`
- **THEN** `body_dependencies` returns `[4884, 4889, 3917, 4566]`

#### Scenario: A Depends on line
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraph `Depends on #5356. The acceptance needs the running server.` and then the paragraph `It does not wait for #5343.`
- **THEN** `body_dependencies` returns `[5356]`

#### Scenario: A blocker in a sentence that opens with other words
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds the paragraphs `#5421 (merged first).` and `Open the pull request after the pull request of #5234 merges.`
- **THEN** `body_dependencies` returns `[5421, 5234]`

#### Scenario: The hold line of the freeze
- **WHEN** `body_dependencies` reads a body whose Dependencies section holds as its first item `- #6521 (hold: incremental work on the stage, implement and fix-checks jobs waits for the re-architecture of #6519)`
- **THEN** `body_dependencies` returns `[6521]`

#### Scenario: A number that the proposal leaves out
- **WHEN** the Dependencies section of a person holds `Start this item after #N.`, `#N` is an open item, and the proposal names no dependency
- **THEN** the item has the next step `blocked` with `#N`, and the refine section lists `#N` under Dependencies

#### Scenario: A dependency that only an earlier round named
- **WHEN** the body has no Dependencies section of a person, the section of refine lists `#N`, and the new proposal names no dependency
- **THEN** the validated proposal holds no dependency

### Requirement: A dependency cycle gives a person step that names it
`devops roadmap refine` SHALL decide the cycle step from the open blockers of its new proposal against the round's graph, giving `person` when a dependency leads back, naming the cycle in the detail and under Suspected block, and recording no open blocker.

#### Scenario: Two items in a cycle
- **WHEN** a refine round reads a store where the record of A names B and the Dependencies section of B names A, and each proposal keeps its dependency
- **THEN** the step of A and of B is `person`, each detail names its cycle, no open issue is a blocker of either, and each refine section names the cycle under its Suspected block heading

#### Scenario: Reply removes the last edge
- **WHEN** a person reply removes the last edge of a cycle, no body names this edge, the model proposal names no dependency, and `uv run pytest tests/roadmap/refine/test_roadmap_refine_cycle.py -k reply_removes_edge` runs
- **THEN** the test asserts that the same round gives the item no `person` cycle step and sets its Status to Ready
