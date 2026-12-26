## MODIFIED Requirements

### Requirement: The job record of a run
The job SHALL keep `implement.sha` (the commit it ended on), `implement.branch`, `implement.pr`, `implement.plan_summary`, `implement.checked_sha`, `implement.published_sha`, `implement.stopped`, `implement.result`, `implement.spend`, `implement.tools`, `implement.brain` and `implement.repair_rounds` in the job record of the item. The spend SHALL be the sum of the model requests and tokens of every Job of the item that reached `publish`. `publish` SHALL write the record when the run ends.

#### Scenario: Spend
- **WHEN** an earlier Job spent 3 requests and the run of this Job spends 4
- **THEN** the record of the spend holds 7 requests

#### Scenario: The branch
- **WHEN** the job takes a Staged item and a Planned item to a draft pull request
- **THEN** the record of each holds its branch and its pull request

#### Scenario: A record of an older version
- **WHEN** the spend of a record holds keys that this version does not read
- **THEN** the record loads and the spend adds

#### Scenario: The project brain
- **WHEN** a run of a public repository got a digest with two entries
- **THEN** `implement.brain` holds the arm, the ids of the two public entries and the counts, and no text of an entry
