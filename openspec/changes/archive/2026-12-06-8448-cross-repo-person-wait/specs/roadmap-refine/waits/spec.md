## MODIFIED Requirements

### Requirement: A wait on a person ends when a cause that its text names ends
Without `--item`, `devops roadmap refine` SHALL re-evaluate a person-waiting item when an own issue, a `service.repos` qualified `owner/name#<n>` issue (recorded in `refine.wait_refs`), or a tracked file ends after wait start. `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` SHALL count own and cross-repo issues together. Prior closes, non-`service.repos` refs (with zero store reads), cross-repo link bare numbers, and the item itself SHALL end no wait. `Dependencies` cross-repo refs name no blocker.

#### Scenario: A named issue closes after the comment
- **WHEN** an item waits on a person, an open question of its refine section asks about #12, and #12 closes after refine's last comment
- **THEN** the next round refines the item again

#### Scenario: A named issue of another service repository closes after the wait start
- **WHEN** an item waits on a person, its wait text names `<owner>/<other>#12` with `<owner>/<other>` in `service.repos`, and that issue closes after `refine.read_at`
- **THEN** a refine round without `--item` records `<owner>/<other>#12` in `refine.wait_refs` and refines the item again after the close

#### Scenario: A repository outside service.repos ends no wait
- **WHEN** an item's wait text names `<owner>/<outside>#12` with `<owner>/<outside>` absent from `service.repos`
- **THEN** the round drops the reference, sends zero requests to `<owner>/<outside>`, and keeps the wait

#### Scenario: Combined issue limit across repositories
- **WHEN** a wait text names 6 total issues across own `#<n>` and `service.repos` `owner/name#<n>` references
- **THEN** `refine.wait_refs` keeps only the first 5 issues together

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
- **WHEN** a wait text for `dan-petty/homelab` contains `blocked by ansible/ansible-lint#5240`, `needs owner/other#9` (with `owner/other` in `service.repos`), or `needs dan-petty/homelab#61`
- **THEN** the wait-reference reader drops `ansible/ansible-lint#5240` and retains `owner/other#9` and `#61`
