## ADDED Requirements

### Requirement: A bot family is found by its fingerprint
The consolidate shortlists SHALL give a `FINGERPRINT` to an open item that a trusted bot filed and whose body names a key: the first of a rule line, an alert line, a path line or the set of declared hardening surfaces. The digest holds the filer, that key and the title with its numbers and key values masked. Two items with one fingerprint SHALL be members of each other's shortlist, and that evidence SHALL be the strongest of the member.

#### Scenario: Two items of one bot family
- **WHEN** Two open items that the same bot login filed hold the same masked title template and the same first stable key.
- **THEN** Each is a member of the other's shortlist with the `FINGERPRINT` evidence, and that evidence is the strongest of the member.

#### Scenario: One Trivy rule in two files
- **WHEN** Two bot-filed items give the same rule id and different paths, and each title holds that rule id and that path.
- **THEN** The mask replaces each key value that the body names and the title holds, the rule id and the path included, both items carry one fingerprint, and they join one family.

#### Scenario: A key value inside another one
- **WHEN** The rule id of two bot-filed items is a part of the path that one title holds.
- **THEN** The mask replaces the whole path, and both items carry one fingerprint.

#### Scenario: An alert line and no rule line
- **WHEN** The bodies of two bot-filed items name one path, name no rule and name two different alerts.
- **THEN** The alert is the key, and the two fingerprints differ.

#### Scenario: A body with no key
- **WHEN** The body of a bot-filed item names no rule, no alert, no path and no declared hardening surface.
- **THEN** The item gets no `FINGERPRINT`.

### Requirement: The hardening-audit items form one family
The consolidate shortlists SHALL give the seventeen hardening-audit items one fingerprint, and SHALL put each of them on the shortlist of each other with the `FINGERPRINT` evidence.

#### Scenario: Seventeen hardening-audit bodies
- **WHEN** The shortlist runs over seventeen fixtures that `github-actions[bot]` filed, whose titles differ only by a number and whose bodies cite the same declared hardening surfaces.
- **THEN** All seventeen items hold one fingerprint, and each holds the other sixteen as members with the `FINGERPRINT` evidence.

### Requirement: The common-citation cut does not apply to a fingerprint
The consolidate shortlists SHALL NOT apply the common-citation cut to a family that a `FINGERPRINT` groups, because that cut reads only the citations of the text of a person.

#### Scenario: Family below the citation cut
- **WHEN** Two bot-filed items share a fingerprint and share fewer citations than the value-8 common-citation cut.
- **THEN** The shortlist keeps the family and its `FINGERPRINT` evidence.

### Requirement: A split part gets no fingerprint
The consolidate shortlists SHALL give no `FINGERPRINT` to an item whose body says that it split from another item.

#### Scenario: Two split siblings
- **WHEN** Two bot-filed items both say Split from #1234 and share a filer login and a title template.
- **THEN** Neither item gets a `FINGERPRINT` and the shortlist gives no family for the pair.

### Requirement: A tracker gets no fingerprint
The consolidate shortlists SHALL give no `FINGERPRINT` to an item that has sub-issues.

#### Scenario: A tracker with sub-issues
- **WHEN** A bot-filed item has at least one sub-issue.
- **THEN** The item gets no `FINGERPRINT`.

### Requirement: A person-filed item gets no fingerprint
The consolidate shortlists SHALL give no `FINGERPRINT` to an item that a person filed, and SHALL join it to no bot family.

#### Scenario: A person files a matching item
- **WHEN** A person files an item with a title template and a key that match a bot family.
- **THEN** The item gets no `FINGERPRINT` and joins no bot family.

### Requirement: The current shortlist tests pass
The consolidate shortlists SHALL keep the shortlist output of an item without a `FINGERPRINT` unchanged, and the current shortlist tests SHALL pass.

#### Scenario: Run the shortlist tests
- **WHEN** The shortlist test suite runs after the change.
- **THEN** Every test passes and no shortlist output changes for an item without a `FINGERPRINT`.

## MODIFIED Requirements

### Requirement: A shortlist is built from tools before any model call
For each open item as an anchor, the job SHALL list the other open items that cite the same path, cite the same identifier, link to the anchor, share a `FINGERPRINT` with the anchor, or are among its nearest items by embedding, and SHALL keep the evidence for each member. The build SHALL make no call to a language model. A shortlist SHALL hold at most `DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS` members that share no `FINGERPRINT`, and SHALL keep every member of a fingerprint family.

#### Scenario: A shared path
- **WHEN** two open item bodies both cite `src/devops_cli/roadmap/stores/store.py:100`
- **THEN** each is a member of the shortlist of the other, with the evidence "shared path"

#### Scenario: A shared path and a shared identifier
- **WHEN** two open items cite the same path and the same identifier in backticks
- **THEN** the evidence of the member is "shared path and identifier"

#### Scenario: A section that a job writes
- **WHEN** two open items cite the same path or identifier only inside the refine section or the alternatives block
- **THEN** that path or identifier makes no member

#### Scenario: A citation that many items share
- **WHEN** more open items than `DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION` cite one path
- **THEN** that path makes no member

#### Scenario: Links
- **WHEN** an item is blocked by another, is the sub-issue of another, or names another after "Depends on", "Related", "Split from", "Split off" or "Merged into"
- **THEN** the other item is a member of its shortlist, with the evidence "link"
- **AND** a number under a nested bullet of such a line counts too

#### Scenario: Only open items
- **WHEN** a body names a closed issue or a pull request
- **THEN** that number is no member

#### Scenario: The nearest items by embedding
- **WHEN** an item has no citation and no link in common with any other item
- **THEN** its shortlist holds its `DEFAULT_ROADMAP_INTAKE_SHORTLIST` nearest items by embedding, with the evidence "embedding rank" and the rank

#### Scenario: No model call
- **WHEN** the shortlists are built with a fake embedder and no language model
- **THEN** the only calls are to the embedder and the store reads

#### Scenario: The length of a shortlist
- **WHEN** an anchor has more members that share no `FINGERPRINT` than `DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS`
- **THEN** of those members, the shortlist keeps the ones with the strongest evidence, and a tie goes to the lower number

#### Scenario: A fingerprint family stays above the member cap
- **WHEN** Seventeen items share a fingerprint and the anchor cites ten other items that share no fingerprint.
- **THEN** The shortlist holds the other sixteen fingerprint members and at most `DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS` members without a fingerprint.
