# roadmap-refine/waits Spec Delta

## MODIFIED Requirements

### Requirement: A wait on a person ends when a cause that its text names ends
Without `--item`, `devops roadmap refine` SHALL re-evaluate an unchanged person-waiting item when an own-repository issue or tracked file named in the wait text closes or changes at or after the wait start. Prior closures, cross-repository links or qualified `owner/name#<n>` references, bare `#<n>` matching a cross-repo link number, and the item itself SHALL end no wait; own-repository `owner/name#<n>` SHALL count.

#### Scenario: A named issue closes after the comment
- **WHEN** an item waits on a person, an open question of its refine section asks about #12, and #12 closes after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: A named issue closed before the comment
- **WHEN** an open question of the refine section names #12 and #12 closed before refine's last comment
- **THEN** the item keeps waiting and the round makes no model call

#### Scenario: A named file changes with no recorded block path
- **WHEN** an item waits on a person with no `refine.block_paths`, an open question of its refine section names `src/sample.py`, and a commit on the default branch changes that file after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: A reply names the issue
- **WHEN** the refine section names no issue, a reply that the round read names #12, and #12 closes after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: Pull request of another project
- **WHEN** a wait text contains `an ansible-lint release with the fix of PR #5240` and `https://github.com/ansible/ansible-lint/pull/5240`
- **THEN** the wait-reference reader omits `#5240`

#### Scenario: Qualified reference of another or the own repository
- **WHEN** a wait text for `dan-petty/homelab` contains `blocked by ansible/ansible-lint#5240` or `needs dan-petty/homelab#61`
- **THEN** the wait-reference reader drops `ansible/ansible-lint#5240` and retains `#61`
