# docs-audit-claims Specification

## Purpose

Deterministic audit of documented commands and paths across OpenSpec specs, accepted ADRs, READMEs, and guides during `docs-audit`.

## Requirements

### Requirement: The claims check resolves command spans only when asked
When `check_commands` is false, `collect_claim_groups` SHALL report no `missing-command-claim` finding for a code span that starts with `devops` or `uv run devops`. When `check_commands` is true, it SHALL resolve such a span against the command tree of the running process.

#### Scenario: A clone that holds the CLI source
- **WHEN** a test builds a fake clone that holds `src/devops_cli` and a spec that names an option that the command tree does not hold, and it runs `collect_claim_groups` on the clone with `check_commands=False`
- **THEN** the result holds no `missing-command-claim` finding for that spec

#### Scenario: A clone without the CLI source
- **WHEN** a test builds a fake clone with no `src/devops_cli` and the same spec, and it runs `collect_claim_groups` on the clone with the default arguments
- **THEN** the result holds one `missing-command-claim` finding that names the option as unknown

### Requirement: Prose-only claims decision point
The decision point registry SHALL register `docs.prose_claim` with bands `continue`, `review`, and `flag`, start cuts holding 0 cases in `POINT_CUTS` and `FIT_BAR_POINTS`, and fit-bar enforcement refusing mode `on` until 30 labelled cases pass.

#### Scenario: Registry lookup and fit bar enforcement
- **WHEN** `docs.prose_claim` is looked up in `REGISTRY` and loaded in mode `on` with 0-case start cuts
- **THEN** the point exposes bands `continue`, `review`, and `flag` and settings validation refuses mode `on`

### Requirement: Weekly rotating prose-claim audit in docs-audit
`docs-audit` SHALL collect prose-only claims (holding no inline code spans) in path and line order, rotate a window of `roadmap.docs_audit.prose_claim_limit` claims each ISO week, send location, claim text, and code evidence to `docs.prose_claim`, add one `possible missing implementation` group only for band `flag` in mode `on`, record only in mode `shadow`, and make zero calls in mode `off` or `--dry-run`.

#### Scenario: Flag band in mode on versus shadow and off
- **WHEN** `docs-audit` runs on a prose-only claim with a stub `docs.prose_claim` returning `flag`
- **THEN** mode `on` emits one `possible missing implementation` group, mode `shadow` logs a decision record with zero groups, and mode `off` makes zero calls

### Requirement: Spec and ADR path and command claims emit feat groups
`collect_claim_groups` SHALL report one `feat` group (`FindingCategory.MISSING_FUNCTIONALITY`) per OpenSpec spec (`openspec/specs/**/spec.md`) or accepted ADR (`docs/adr/[0-9]*.md` with `status: accepted`) that claims a missing `devops` command or path, and SHALL report zero findings for valid claims or prose-only text. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Missing command in a spec and missing path in an accepted ADR
- **WHEN** an OpenSpec requirement names `devops foo bar` *(example)* or an accepted ADR names a path under a tracked top-level entry that the tree does not hold
- **THEN** `run_docs_audit` emits one `feat` group naming the spec requirement or ADR line with build and delta/update fixes

### Requirement: Guide and README path and command claims emit docs groups
`collect_claim_groups` SHALL report one `docs` group per README or guide whose code span names a missing path or unknown `devops` command, while dry-run performs zero requests or tool calls. When `check_commands` is false, it SHALL report no `missing-command-claim` finding for a `devops` command span.

#### Scenario: Guide missing path vs present tracked file
- **WHEN** a README names `src/missing.py` and `src/app.py`, while `src/app.py` is tracked
- **THEN** `run_docs_audit` reports the `src/missing.py` line as a `docs` group and reports zero findings for `src/app.py`

### Requirement: Path claims use the shared anchored check
`collect_claim_groups` SHALL report a `missing-path-claim` finding only when the shared docs path check reports the span as missing, anchored at a tracked top-level entry or a package directory. A path that starts at no tracked top-level entry or package directory, such as a path of another product, SHALL give no finding. A gitignored file under a tracked top-level entry is not in the tracked tree and SHALL give a finding.

#### Scenario: A file of another product gives no finding and a missing tracked path gives one
- **WHEN** the fixture spec holds `template/default.tmpl` and `ansible/playbooks/nope.yaml`, and the tracked tree holds `ansible/` and no top-level `template/`
- **THEN** `collect_claim_groups` returns no `missing-path-claim` finding for `template/default.tmpl` and one `missing-path-claim` finding for `ansible/playbooks/nope.yaml`

#### Scenario: A gitignored file follows the tracked tree
- **WHEN** a README names `.data/x.md`, `docs/a.md` and `docs/gen.md`, and `.gitignore` lists `.data/` and `docs/gen.md`, and `docs/a.md` is the only tracked file under `docs/`
- **THEN** `collect_claim_groups` returns one `missing-path-claim` finding, for `docs/gen.md`

### Requirement: The claims module uses the existing public path function
`src/devops_cli/roadmap/steps/docs_audit_claims.py` SHALL obtain each path defect from the public function `missing_path_for_span` in `src/devops_cli/docs/path_collector.py`, build its tree with `tracked_tree_from_files`, and SHALL NOT define `_looks_like_path` or `_path_exists`.

#### Scenario: The claims module holds no private path heuristic
- **WHEN** a test imports `devops_cli.roadmap.steps.docs_audit_claims` and reads its names
- **THEN** the name `missing_path_for_span` of the module is the object `devops_cli.docs.path_collector.missing_path_for_span`, and the module has no attribute `_looks_like_path` and no attribute `_path_exists`

### Requirement: The claims check reads no source symbol
The claims check SHALL NOT report a finding for the name of a source symbol, such as a constant, a function or a dotted name, and SHALL NOT read source files to find such names.

#### Scenario: A negation with a snake_case name gives no group
- **WHEN** an accepted ADR in the fixture holds a line that says the name `foo_bar` is gone, and it holds no other claim
- **THEN** `collect_claim_groups` returns no group for that ADR

### Requirement: Command claims skip a missing required parameter
When `check_commands` is true, `collect_claim_groups` SHALL report a command claim only for the defects `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and SHALL NOT report `MISSING_REQUIRED`. The resolver SHALL keep `MISSING_REQUIRED` for its other callers.

#### Scenario: A real flag gives no finding and an unknown subcommand gives one
- **WHEN** the fixture ADR holds the span `devops gh api --paginate` *(example)* and the span `devops nosuchcommand` *(example)*
- **THEN** `collect_claim_groups` with the default `check_commands` returns no `missing-command-claim` finding for the page read and one `missing-command-claim` finding for the unknown subcommand

### Requirement: The claims group title uses a neutral verb
The claims check SHALL give each group the title `fix missing claim in <path>`.

#### Scenario: A spec group title starts with the neutral verb
- **WHEN** the clone holds `openspec/specs/docs-audit-claims/spec.md` with one path claim that the shared check rejects
- **THEN** the group title is `fix missing claim in openspec/specs/docs-audit-claims/spec.md`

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
