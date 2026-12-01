# roadmap-consolidate-shortlist Specification

## Purpose
The shortlists of the consolidation job of the roadmap: for each open item, the other open items that may share its root cause, with the evidence for each, found by tools before any model call. It also covers the one nearest-item function that intake and the job share, and the cache of embeddings.

## Requirements

### Requirement: Intake and the job share one nearest-item function
The roadmap SHALL rank items by the cosine similarity of their embeddings in one function, `nearest`, and intake SHALL call it to build its shortlist.

#### Scenario: The closest vectors come first
- **WHEN** `nearest` ranks three vectors against a query and a limit of 2
- **THEN** it returns the keys of the two closest vectors, closest first
- **AND** keys with an equal score keep the order of the input

#### Scenario: Intake shortlists as before
- **WHEN** intake decides a candidate against a set of items
- **THEN** the shortlist that the model sees holds the same items in the same order as before the change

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

### Requirement: An item is in one group at most
The job SHALL place each item in one group at most, as the anchor or as a member. When two anchors both shortlist one item, the item SHALL join the anchor with the stronger evidence, and on equal evidence the anchor with the lower number. A member SHALL NOT anchor a group, and the job SHALL make no transitive join of shortlists.

#### Scenario: The stronger evidence wins
- **WHEN** anchor 9 shares a path and an identifier with an item, and anchor 4 only has the item among its nearest items
- **THEN** the item joins anchor 9

#### Scenario: A tie goes to the lower number
- **WHEN** two anchors have the same evidence for an item
- **THEN** the item joins the lower number

#### Scenario: A nearer embedding rank is stronger
- **WHEN** two anchors have only an embedding rank for an item, rank 3 and rank 1
- **THEN** the item joins the anchor with rank 1

#### Scenario: A pair is one group
- **WHEN** item A lists item B and item B lists item A with the same evidence
- **THEN** one group holds A as the anchor and B as a member
- **AND** B anchors no group

#### Scenario: No transitive join
- **WHEN** item B is in the shortlist of A, and item C is in the shortlist of B only
- **THEN** C is not in the group of A

#### Scenario: Equal input gives equal groups
- **WHEN** the same issues are listed in another order
- **THEN** the groups are the same

### Requirement: Embeddings are cached by the hash of the text
The job SHALL embed through `EmbeddingsEngine` with its memory, Valkey and disk tiers, and SHALL keep no embedding file of its own. The text of an item SHALL be its title and its body outside the sections of the refine job and the alternatives job, and each distinct text SHALL go to the embedder once in a run.

#### Scenario: An unchanged board embeds nothing
- **WHEN** the job runs twice over the same open items, each run with a new engine, and the configured Valkey refuses each connection
- **THEN** the second run sends no request to the embedding model, and `devops_cli_embedding_cache_lookups_total` counts a disk hit for each text of the second run

#### Scenario: An edit embeds one item
- **WHEN** a person edits the body of one item between two runs
- **THEN** the second run sends the text of that one item to the embedding model

#### Scenario: A section of a job is no edit
- **WHEN** the refine job writes its section into the body of an item
- **THEN** the text that the job embeds for that item does not change

#### Scenario: A different model
- **WHEN** the model name of the embedding task changes between two runs
- **THEN** the second run sends the text of every item to the embedding model again

#### Scenario: Items with the same text
- **WHEN** two open items have the same title and the same text of a person
- **THEN** the embedder gets that text once, and both items get its vector

#### Scenario: No file of its own
- **WHEN** a run ends
- **THEN** the folder of the job under the data directory holds the plan and no embedding file

### Requirement: The store reads blocked-by links
The roadmap store SHALL return the numbers of the issues that block an issue, and the listing of issues SHALL carry the count of those blockers.

#### Scenario: The GitHub store reads the endpoint
- **WHEN** issue 3 is blocked by issue 1
- **THEN** `blocked_by(3)` returns `[1]` for the GitHub store and for the in-memory store
- **AND** the record of issue 3 in the issue listing holds a count of 1

#### Scenario: An issue with no blocker
- **WHEN** an issue has no blocker
- **THEN** the store answers `[]`, and the job makes no request for that issue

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
