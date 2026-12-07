# Delta Specification: roadmap-refine/waits

## MODIFIED Requirements

### Requirement: Refine records the paths that cause a block
When refine leaves an item New with a dependency or suspected block, it SHALL record `refine.block_paths` from valid `block_paths` in the commit tree: unique, without line numbers, up to five, and none outside the repository. If any entry is a missing repo path, refine SHALL fail `unknown_path` instead. It SHALL record no path with no block or dependency.

#### Scenario: A proposal cites paths that the checkout holds and paths that it does not hold
- **WHEN** one proposal has a suspected block and `block_paths` `src/sample.py:1`, `../CONTEXT.md`, `/etc/hosts`, `src/sample.py` and `CONTEXT.md` (with `src/sample.py` and `CONTEXT.md` tracked), and another proposal cites `src/missing.py`
- **THEN** the first records `refine.block_paths` `src/sample.py,CONTEXT.md`, and the second fails form check `unknown_path` with no `refine.block_paths`

#### Scenario: A proposal with no block
- **WHEN** the proposal of a New item gives `block_paths` `src/sample.py` and has no suspected block and no dependency
- **THEN** the job record holds no `refine.block_paths`
