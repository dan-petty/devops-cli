## ADDED Requirements

### Requirement: Remove a file of an old baseline
Row 9 SHALL remove from `ci/repository-template` each file absent from both the default branch and the new baseline, and keep or restore default-branch text for files outside the new baseline.

#### Scenario: Open template pull request with a dropped file
- **WHEN** `ci/repository-template` holds `version.txt`, the default branch holds every new baseline file, and `version.txt` is not in the new baseline
- **THEN** confirming row 9 removes `version.txt` from the branch tree and records `remove version.txt`, while planning lists `remove version.txt` without writing

### Requirement: Keep a file of the default branch
Row 9 SHALL preserve each path held by the default branch outside the new baseline with the default branch's text on `ci/repository-template`.

#### Scenario: Default branch file differs on the template branch
- **WHEN** `ci/repository-template` holds `README.md` with stale text while the default branch holds `README.md` with current text outside the baseline
- **THEN** confirming row 9 restores `README.md` to the default branch text and records no `remove README.md`
