## MODIFIED Requirements

### Requirement: Path claims skip negative clauses, spec scenarios, globs, cross-repo paths, and frozen ADRs
`collect_claim_groups` SHALL skip `missing-path-claim` findings for frozen accepted ADRs (`docs/adr/NNNN-*.md`), glob patterns containing `*` or `?`, lines inside OpenSpec `#### Scenario:` blocks, paths governed by negative or absence clauses (such as `SHALL NOT`, `MUST NOT`, `is deleted`, `does not exist`, `no longer`, or `lacks`), and paths explicitly qualified as belonging to another repository, caller repository, or upstream reference (such as `via ref` or `through the ref`).

#### Scenario: Non-actionable path claims produce zero findings while normative claims still report
- **WHEN** a repository holds a spec with a negative deletion requirement, a glob pattern, a normative missing path, and a synthetic scenario fixture path, plus a README with cross-repo references and a local missing path, plus an accepted ADR with a historical missing path
- **THEN** `collect_claim_groups` reports only the normative missing path in the spec and the local missing path in the README

#### Scenario: A sentence says what happens when a repository lacks a file
- **WHEN** a spec holds the sentence "When a managed repository listed in `service.repos` lacks `.github/roadmap.toml`, `service_job` SHALL raise a `ConfigurationError` specifying the missing path." and the tracked tree holds `.github/workflows/ci.yml` and `pyproject.toml` and no `.github/roadmap.toml`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `.github/roadmap.toml`

#### Scenario: A product path that Argo CD reads through a ref
- **WHEN** a README holds the item "Application `prometheus` reads the product rules `k8s/devops/monitoring/prometheus-rules-values.yaml` through the ref `product`." and the tracked tree holds `k8s/base.yaml` and no such file
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for that path

## ADDED Requirements

### Requirement: Path claims skip a path that a commit pins
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span when the words after it, up to the next code span or the end of its sentence, hold `at commit` and a hash of 7 to 40 hexadecimal digits that has at least one decimal digit. A span that has no such words keeps its finding, also when a later span of the same sentence has them.

#### Scenario: A permalink of a file that a later change removed
- **WHEN** a spec holds the sentence "The header of the shipped `catalog.yaml` SHALL cite the permalink of the Queries of `docs/SRE.md` at commit 6eae498088b2ff86a06883638e50b1a4fe3ad11a (SRE Q1 to Q16) and of `docs/K8S_PERFORMANCE.md` of PR #5492 at commit d0f6e42d117badb5f5b68d47eb25a74e33f01609 (Kubernetes Q2 to Q22)." and the tracked tree holds `docs/other.md` and neither file
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `docs/SRE.md` or `docs/K8S_PERFORMANCE.md`

#### Scenario: A span with no pin keeps its finding
- **WHEN** a spec holds the sentence "The header SHALL cite `docs/GONE.md` and `docs/SRE.md` at commit 6eae498088b2ff86a06883638e50b1a4fe3ad11a." and the tracked tree holds `docs/other.md` and neither file
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `docs/GONE.md`

### Requirement: Path claims skip a path that the words after it give to another repository
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span when the words after it, up to the next code span, start with `of`, `in`, `from` or `on`, a determiner, and a caller, a consumer, or a repository that a qualifier names (`caller`, `calling`, `consumer`, `environment`, `target`, `another`, `other`, `upstream`, `product`, `service`, `infra`, `homelab` or `stack`).

#### Scenario: A file of the caller
- **WHEN** a README holds the sentence "`.github/workflows/labels.yml` (`on: workflow_call`) syncs the labels of the file `.github/labels.yml` of the caller with the labels of the template." and the tracked tree holds `.github/workflows/labels.yml` and no `.github/labels.yml`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `.github/labels.yml`

#### Scenario: A path of the repository itself keeps its finding
- **WHEN** a README holds the sentence "A services entry is one YAML file in the folder `k8s/gone/` of the repository." and the tracked tree holds `k8s/base.yaml` and no `k8s/gone/`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `k8s/gone/`

### Requirement: Path claims skip a path that the words after it give to an upstream product
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span when the words after it start with `of` or `from` and a capitalized name, and the phrase ends after the name. A code span after the name, as in `of Application` and `backup`, keeps the finding, because the name is a kind of object.

#### Scenario: A path of an upstream product
- **WHEN** a README holds the sentence "It reads the update settings from the annotations of each Application (`docs/configuration/applications.md` of Image Updater)." and the tracked tree holds `docs/index.md` and no `docs/configuration/applications.md`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `docs/configuration/applications.md`

#### Scenario: A named object of the repository keeps its finding
- **WHEN** a spec holds the sentence "The lint builds the path source `k8s/gone/` of Application `backup`." and the tracked tree holds `k8s/base.yaml` and no `k8s/gone/`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `k8s/gone/`

### Requirement: Path claims skip a table column that holds the files of a caller
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span in a table cell when the header of its column holds `of`, `in`, `from` or `for`, a determiner, and `caller` or `consumer`. The cells of the other columns of the table keep their findings.

#### Scenario: A table column that holds the config files of the caller
- **WHEN** a README holds a table with the headers "Linter", "Files" and "Config file of the caller", and the row "actionlint", "The workflows of `.github/workflows/`" and "`.github/actionlint.yaml`", and the tracked tree holds `.github/workflows/ci.yml` and no `.github/actionlint.yaml`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `.github/actionlint.yaml`

#### Scenario: Only the column of the caller is skipped
- **WHEN** the same table holds the row "actionlint", "The workflows of `.github/gone/`" and "`.github/actionlint.yaml`"
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `.github/gone/`

### Requirement: Path claims skip a path that a caller names in its own file
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span when its sentence starts with a caller or a consumer as its subject and the words before the span end with `in`. A span in such a sentence with no `in` before it keeps its finding, because it is the object of the caller.

#### Scenario: A caller names a setting in its own file
- **WHEN** a README holds the sentence "A caller that writes the label of its own runner in a workflow names it in `.github/actionlint.yaml` (`self-hosted-runner.labels`)." and the tracked tree holds `.github/workflows/ci.yml` and no `.github/actionlint.yaml`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `.github/actionlint.yaml`

#### Scenario: A path that a caller uses is a path of this repository
- **WHEN** a README holds the sentence "The callers of `.github/workflows/gone.yml` pass this value." and the tracked tree holds `.github/workflows/ci.yml` and no `.github/workflows/gone.yml`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `.github/workflows/gone.yml`

### Requirement: Path claims skip a path of an entry that names its repository
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span when its sentence names the key `repo` (or `repos`, `repoURL`, `repository`) and the key `path` as code spans, because the path is a path inside that repository.

#### Scenario: A path of a stack entry
- **WHEN** a spec holds the sentence "`devops tf drift-stacks` SHALL print the `repo` and the `path` of each `tf.stacks` entry that has a `repo` and a `path` under `tf/github/`." and the tracked tree holds `tf/modules/main.tf` and no `tf/github/`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `tf/github/`

### Requirement: Path claims skip a path that the first paragraph gives to another repository
`collect_claim_groups` SHALL report no `missing-path-claim` finding for a code span of a document when the first paragraph of that document holds the same span with words after it that give it to a caller, a consumer or another repository, by the requirement "Path claims skip a path that the words after it give to another repository". The first paragraph is the first paragraph that is no heading. Another paragraph does not set this rule.

#### Scenario: A document that defines a folder as a folder of the consumer
- **WHEN** a README holds the first paragraph "A services entry is one YAML file in the folder `k8s/services/` of the environment repository of the consumer." and a later sentence "Each file in `k8s/services/` holds one services entry.", and the tracked tree holds `k8s/bases/service.yaml` and no `k8s/services/`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `k8s/services/`

#### Scenario: A later paragraph sets no rule
- **WHEN** a README holds the first paragraph "This guide names the base of the platform.", a second paragraph "A services entry is one YAML file in the folder `k8s/services/` of the environment repository of the consumer.", and a third paragraph "Each file in `k8s/services/` holds one services entry.", and the tracked tree holds `k8s/bases/service.yaml` and no `k8s/services/`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `k8s/services/` on the line of the third paragraph

### Requirement: Command claims skip a sentence that prohibits the command
`collect_claim_groups` SHALL report no `missing-command-claim` finding for a `devops` code span whose sentence holds `SHALL NOT`, `MUST NOT`, `SHOULD NOT` or `MAY NOT`. A sentence that holds another negation, such as `and no`, `removed` or `has no`, does not skip the span. Scenario lines stay checked.

#### Scenario: A requirement that forbids a command in a file
- **WHEN** a spec holds the sentence "The alias file `zsh/aliases.zsh` SHALL define no alias for a command that the `devops` CLI no longer provides. It SHALL NOT contain the text `devops nosuchcommand` *(example)* and SHALL NOT define the alias `dci`."
- **THEN** `collect_claim_groups` returns no `missing-command-claim` finding for `devops nosuchcommand` *(example)*

#### Scenario: Another negation in the sentence keeps the finding
- **WHEN** a spec scenario holds the line "a developer runs `devops nosuchcommand` *(example)*, whose case filters output with return code 2 and no load line"
- **THEN** `collect_claim_groups` returns one `missing-command-claim` finding, for `devops nosuchcommand` *(example)*
