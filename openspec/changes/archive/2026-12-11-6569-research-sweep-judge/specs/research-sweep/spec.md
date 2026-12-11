## ADDED Requirements

### Requirement: Rule first
The research sweep SHALL send each actionable finding that no issue carries to intake before it calls the judge.

#### Scenario: Actionable finding with no issue
- **WHEN** the collectors return one actionable finding that no issue carries and no other new record
- **THEN** intake records one candidate and the judge model records zero calls

### Requirement: Second sweep on the same records
The research sweep SHALL make no judge call when no record is new.

#### Scenario: Second sweep on the same records
- **WHEN** a second sweep runs on the same records with the cache Valkey available
- **THEN** the judge model records zero calls

### Requirement: Changed text
The research sweep SHALL judge a record again when its id is known and its text changed.

#### Scenario: Changed text for a known id
- **WHEN** the collectors return a record whose id the sweep judged before with different text
- **THEN** the judge model records one call for that record

### Requirement: Judge new records
The research sweep SHALL give each new record that the rule does not file to `judge_records`.

#### Scenario: New records under the limit
- **WHEN** the collectors return N new records, N is less than `research.judge.record_limit`, and the rule files none
- **THEN** the judge model records N calls

### Requirement: Record limit
The research sweep SHALL stop the judge at `research.judge.record_limit` records in one sweep and SHALL report each record that it did not read.

#### Scenario: New records over the limit
- **WHEN** the collectors return more new records than `research.judge.record_limit`
- **THEN** the judge model records exactly `research.judge.record_limit` calls and the digest names the count of unread records and `research.judge.record_limit`

### Requirement: Sweep corpus
The research sweep SHALL give `judge_records` a read-only corpus that holds the records of the run, the component inventory and the code search of the RAG index.

#### Scenario: Judge reads the corpus
- **WHEN** the judge asks the sweep corpus for a record of the run and for a component pin
- **THEN** the corpus returns the record from the run data and the pin from the inventory

### Requirement: Citation check accepts
The research sweep SHALL send a judged `yes` finding that passes the citation check to intake through the same intake call that files the candidates of the rule.

#### Scenario: Judged yes with a valid citation
- **WHEN** the judge marks a finding `yes` and the finding cites a record of the run
- **THEN** intake records one candidate and the digest gives its issue number

### Requirement: Citation check drops
The research sweep SHALL send no judged finding to intake when the citation check does not find its cited record in the corpus.

#### Scenario: Judged yes with an unknown citation
- **WHEN** the judge marks a finding `yes` and the finding cites an id outside the corpus
- **THEN** intake records no candidate and the report counts the drop

### Requirement: Daily token limit
The research sweep SHALL count the judge tokens of all runs of one day against `research.judge.daily_token_limit`.

#### Scenario: Second sweep on the same day
- **WHEN** a second sweep runs on the same day after the first sweep spent tokens, and the cache Valkey holds the count of the first sweep
- **THEN** the sweep stops at `research.judge.daily_token_limit` and the count includes the tokens of the first sweep

### Requirement: Cache failure
The research sweep SHALL finish and judge no more than `research.judge.record_limit` records when it cannot read the cache Valkey.

#### Scenario: Cache Valkey unavailable
- **WHEN** the cache Valkey fails on each read and the collectors return new records
- **THEN** the sweep finishes with no error and the judge model records no more than `research.judge.record_limit` calls

### Requirement: Judged record expiry
The research sweep SHALL store each judged record in the cache Valkey with an expiry of 30 days.

#### Scenario: Expiry of a judged record
- **WHEN** a sweep stores a judged record in the cache Valkey
- **THEN** the cache holds the key with a TTL of 30 days

### Requirement: Cache key prefix
The research sweep SHALL store the judged record keys under `valkey:threat_intel:research:v1` and no other prefix.

#### Scenario: Key prefix on write
- **WHEN** a sweep stores a judged record in the cache Valkey
- **THEN** the cache receives keys under `valkey:threat_intel:research:v1` and no other prefix

### Requirement: Digest line
The research sweep digest SHALL give one line for each judged record with its record id, its verdict, its reason and its issue number when intake filed one.

#### Scenario: Judged record digest
- **WHEN** the judge returns a verdict for a record and intake files a candidate
- **THEN** the digest holds one line with the record id, the verdict, the reason and the issue number

### Requirement: Shared candidate limit
The research sweep SHALL count each judged `yes` finding against `research.max_candidates_per_sweep` with the rule candidates of the same run.

#### Scenario: Candidate limit with rule and judged candidates
- **WHEN** `research.max_candidates_per_sweep` is 2, the rule files two candidates, and the judge marks one finding `yes`
- **THEN** intake records the two rule candidates and the report defers the judged finding

### Requirement: Deferred judged finding
The research sweep SHALL not store a judged `yes` finding that the candidate limit defers as judged.

#### Scenario: Next run after a deferred judged finding
- **WHEN** a judged `yes` finding is deferred by the candidate limit and a next sweep runs on the same record
- **THEN** the judge model records one call for that record and the finding can file

### Requirement: CronJob keys and egress
The `research-sweep` CronJob SHALL keep the existing cache Valkey password and SHALL add the read-only Qdrant API key, and SHALL use the existing default egress.

#### Scenario: CronJob manifest validation
- **WHEN** `kubeconform` and `kube-linter` validate `k8s/devops/cronjob-research-sweep.yaml`
- **THEN** both commands exit 0

### Requirement: Pending an agent after the release
After the release, an agent SHALL read the logs of two runs of CronJob `research-sweep` to prove the judge step runs and then skips judged records.

#### Scenario: Two scheduled runs after the release
- **WHEN** the release is live and two runs of CronJob `research-sweep` have completed, and the agent runs `kubectl logs job/<job-name> -n devops` for each run within 24 hours of the release
- **THEN** the logs of the first run hold judge digest lines with record ids and the logs of the second run hold no judge line for a record id that the first run judged
