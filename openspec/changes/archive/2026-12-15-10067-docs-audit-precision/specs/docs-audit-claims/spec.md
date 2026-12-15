## ADDED Requirements

### Requirement: Path claims skip negative clauses, spec scenarios, globs, cross-repo paths, and frozen ADRs
`collect_claim_groups` SHALL skip `missing-path-claim` findings for frozen accepted ADRs (`docs/adr/NNNN-*.md`), glob patterns containing `*` or `?`, lines inside OpenSpec `#### Scenario:` blocks, paths governed by negative or absence clauses (such as `SHALL NOT`, `MUST NOT`, `is deleted`, `does not exist`, or `no longer`), and paths explicitly qualified as belonging to another repository, caller repository, or upstream reference.

#### Scenario: Non-actionable path claims produce zero findings while normative claims still report
- **WHEN** a repository holds a spec with a negative deletion requirement, a glob pattern, a normative missing path, and a synthetic scenario fixture path, plus a README with cross-repo references and a local missing path, plus an accepted ADR with a historical missing path
- **THEN** `collect_claim_groups` reports only the normative missing path in the spec and the local missing path in the README
