## REMOVED Requirements

### Requirement: Signed issues deliveries update the item hash
**Reason**: The router built the hash from `IssueRecord` fields that the payload does not carry, so
each such field of the item was empty or 0 after a delivery (#11307). The requirement "Signed issues
deliveries remove the item hash" replaces it.
**Migration**: None. A delivery removes the hash, and the next listing round writes it again.

## ADDED Requirements

### Requirement: Signed issues deliveries remove the item hash
The webhook router MUST remove the item hash `roadmap:v1:item:<owner>/<name>:<n>` from
`roadmap_state_tier()` for each signed `issues` delivery that carries an issue with no pull request
marker, with no GitHub request, and MUST NOT write a hash record from the payload. A delivery of an
issue that left the repository MUST also take the number out of the open set. The open set MUST
keep the number of each other delivery, and the next listing round MUST write the hash again.

#### Scenario: A labeled delivery removes the item hash
- **WHEN** the read model holds a complete item hash of an open item, with a milestone, a parent, a
  creation time and a sub-issue count, and a signed `issues` `labeled` delivery arrives for that
  item
- **THEN** the item hash holds no field, the open set holds the number, and no GitHub request is
  sent

#### Scenario: An own-write delivery removes the item hash
- **WHEN** the read model holds a complete item hash of an open item, and a signed `issues`
  `labeled` delivery whose sender is the bot of the App arrives for that item
- **THEN** the item hash holds no field, the open set holds the number, the route answers 200 with
  no Workflow, and no GitHub request is sent

#### Scenario: A deleted delivery takes the number out of the open set
- **WHEN** the read model holds the item hash and the open number of an item, and a signed `issues`
  `deleted` delivery arrives for that item
- **THEN** the item hash and the number in the open set are gone

#### Scenario: A listing round after a delivery writes the item again
- **WHEN** a delivery removed the item hash and the next listing round writes the open items
- **THEN** the item hash holds the fields of the listing record of that item, with a TTL of 86400 s

#### Scenario: A delivery of a pull request
- **WHEN** a signed `issues` delivery arrives whose issue carries a pull request marker
- **THEN** the read model keeps each key
