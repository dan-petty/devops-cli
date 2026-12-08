# Spec Delta: roadmap-refine/waits

## MODIFIED Requirements

### Requirement: A wait on a person ends when a cause that its text names ends
Without `--item`, `devops roadmap refine` SHALL re-evaluate a person-waiting item when an own issue, a `service.repos` qualified `owner/name#<n>` issue (recorded in `refine.wait_refs`), or a tracked file ends after wait start. `CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS` SHALL count own and cross-repo issues together. Prior closes, non-`service.repos` refs (with zero store reads), cross-repo link bare numbers, and the item itself SHALL end no wait.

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

## ADDED Requirements

### Requirement: A qualified reference under Dependencies names a blocker of another service repository
The reader of the Dependencies section SHALL return a qualified `owner/name#<n>` reference as a blocker of the item, in the form `owner/name#<n>` and in the order of the section, when `owner/name` is in `service.repos`. A bare `#<n>` SHALL stay the number of an issue of this repository. A reference to a repository outside `service.repos` SHALL name no blocker, and the round SHALL send no request for it.

#### Scenario: A reference to a service repository
- **WHEN** a unit test gives the Dependencies reader a section that holds `dan-petty/infra#7`, and `dan-petty/infra` is in `service.repos`
- **THEN** the result holds `dan-petty/infra#7` and no bare `7`

#### Scenario: A reference to a repository outside service.repos
- **WHEN** the section holds `acme/other#9`, `acme/other` is absent from `service.repos`, and the round runs against a fake store that counts its calls
- **THEN** the result holds no blocker, and the fake store records no call for `acme/other`

#### Scenario: A bare reference stays an issue of this repository
- **WHEN** the section holds `#12`
- **THEN** the result holds the number `12` and no qualified reference

### Requirement: Refine gives an item with an open cross-repository blocker the blocked step
`devops roadmap refine` SHALL give an item the next step `blocked` when the Dependencies section of its body names an open issue of a `service.repos` repository, and SHALL NOT give it `person` for that blocker. It SHALL record that blocker in `refine.blocked_by` as `owner/name#<n>`, and a blocker of this repository SHALL stay a bare number in the record.

#### Scenario: An open blocker of another service repository
- **WHEN** a unit test refines an item whose body names `dan-petty/infra#7` under Dependencies, `dan-petty/infra` is in `service.repos`, and a fake store shows that issue open
- **THEN** the next step is `blocked`, `refine.blocked_by` holds `dan-petty/infra#7`, and no step is `person`

#### Scenario: An own-repository blocker stays a number
- **WHEN** the Dependencies section names the open issue `#12` of this repository
- **THEN** `refine.blocked_by` holds `12`

### Requirement: A recorded cross-repository blocker ends the block when it closes
A round SHALL keep an item blocked while a recorded `owner/name#<n>` blocker of a `service.repos` repository is open, and SHALL refine the item again after that issue closes. The round SHALL read the state of that blocker from the store of its repository. A recorded reference to a repository outside `service.repos` SHALL hold the item back never and SHALL send no request.

#### Scenario: The recorded cross-repository blocker closes
- **WHEN** an item waits with `refine.blocked_by` holding `dan-petty/infra#7`, the fake store of `dan-petty/infra` shows that issue open, and then that issue closes
- **THEN** the round before the close leaves the item waiting with no model call, and the round after the close refines the item again

#### Scenario: A recorded repository outside service.repos
- **WHEN** `refine.blocked_by` holds `acme/other#9`, and `acme/other` is absent from `service.repos`
- **THEN** the round counts no blocker, keeps no wait on it, and sends no request to `acme/other`
