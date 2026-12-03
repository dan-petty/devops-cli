## MODIFIED Requirements

### Requirement: Owner-only classes and owner-decision index
`OWNER_ONLY_CLASSES` SHALL define the eight owner-only classes (`merges`, `secret values`, `hardware`, `config edits`, `releases`, `spend caps`, `thresholds`, `private data`) with non-empty quotes from `AGENTS.md:11`, `AGENTS.md:16`, `AGENTS.md:21`, `CONTRIBUTING.md`, ADR 0013, or ADR 0048, and the owner-decision index SHALL read ADR 0038 first followed by dated owner-decision comments with exact quotes and no job markers while ignoring bare `OWNER` author associations.

#### Scenario: Owner index excludes bare association
- **WHEN** the index inspects ADR 0038 plus a dated owner-decision comment and a plain `OWNER` comment without a dated line or quote
- **THEN** ADR 0038 and the dated owner-decision comment are indexed while the plain `OWNER` comment is excluded.

### Requirement: Owner-only quotes come from sources in force
Each quote of `OWNER_ONLY_CLASSES` SHALL be in the text of its source, on the line that the source path names when it names one, and no later record SHALL supersede that source.

#### Scenario: The spend caps class cites the record in force
- **WHEN** ADR 0047, ADR 0048 and ADR 0049 supersede ADR 0021
- **THEN** the class `spend caps` quotes ADR 0048, and its quote is in the text of ADR 0048

## ADDED Requirements

### Requirement: An agent step is no owner question
`classify_question` SHALL NOT give the class `OWNER` to a question about a step that `SECURITY.md` (Agent Steps) gives to an agent: the rotation of a credential whose value no agent sees, a repository setting that `devops tf converge` applies, or a homelab node that `devops infra` changes. It SHALL give the class `OWNER` to a question about a secret value that an agent would see, an exposed credential, hardware or an edit of `config.yaml`.

#### Scenario: A rotation, a ruleset and a node
- **WHEN** `classify_question` reads a question about `devops config set --generate --rotate`, a ruleset that `devops tf converge` applies, or a host that `devops infra node` restarts
- **THEN** the class is not `OWNER`

#### Scenario: A secret value and an edit of config.yaml
- **WHEN** `classify_question` reads a question about the secret value of a key, an exposed token, a GPU node to buy or a setting to add to `config.yaml`
- **THEN** the class is `OWNER`, with the owner class `secret values`, `hardware` or `config edits`
