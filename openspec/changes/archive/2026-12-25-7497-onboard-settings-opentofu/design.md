# Design

## Context

Before this change, `devops repos onboard` had 17 rows. Rows 1, 2, 3, 5 and 10 read the live settings, compared them with the rendered `github/repository.yaml`, and wrote each difference (`settings_rows.py`, `model.py`, `ruleset_merge.py`). CronJob `repos-drift` ran `--all --plan --only 0,...,11` each night. ADR 0041 gives these settings to OpenTofu. This design answers where the code lives, how each fact and each secret reaches it, who plans and applies, how the import changes nothing, what stays in the command, and the order of the work. The evidence comes from a scratch module and read-only plans of 2026-11-28 (OpenTofu v1.13.10, provider v6.13.0).

## Corrections of the build (2026-12-25)

The plan is of 2026-11-28, and `main` moved. The build departs from it in these points. The decisions below hold the corrected text.

- **The owner of each setting is proved.** On 2026-12-25 the live merge settings, features, alerts, workflow permissions, ruleset `main`, environment `release`, its policy and its variable of the 9 repositories of `service.repos` equal the entries of the two roots, with the module at v0.46.0. The module holds no private vulnerability reporting, no immutable releases, no default setup, no Code Quality setup and no ruleset `quality`, so rows 3, 4 and 10 keep them.
- **The drift job runs.** CronWorkflow `github-settings-drift` (#5328) is in `k8s/devops/`. Its run of 2026-12-25 06:15 UTC planned both roots and ended `Succeeded`. Exit code 2 of a plan is a drift verdict, which the template maps to 0 (#10924), so the verdict is in the log of the pod only.
- **Row 10 has two more states.** It is `not available` when GitHub answers 404 for the Code Quality setup, because a rule without the feature blocks each merge (#10423). It is `not readable` when the list of the rulesets failed. When `main` still holds a moved rule, it is `person` with the agent step of `devops tf converge`.
- **Row 6 writes one variable.** `RELEASE_APP_KEY_FINGERPRINT` (#10716) records which key a repository holds. The module leaves it out, so row 6 writes it with the key. The routes under `/environments/` are thus the release secret and this variable.
- **Row 6 needs no settings file.** Since #10340 it checks the environment `release` itself. The build deletes the branch that read `environments` of the render.
- **Rows 3 and 4 only turn on.** The template gave each toggle one value for each repository, on. So the values are constants, and the routes that turned a toggle off are deleted.
- **A rate limit is no limit of the plan.** GitHub answers both with 403. `_status` tells them apart, so a rate limit makes a row `not readable`.
- **A missing repository is an agent step.** Row 0 gives it with its command, limit and review (#8262). The step names no merge.
- **The preflight reads the secrets only.** The render holds no secret name after the change, so row 0 looks for `SERVICE_APP_*` in the secrets of the repository.
- **The setting `github.release_app_client_id` is deleted**, because its one reader was row 5. The section `github` ignores an unknown key, so a config file that holds it still loads.
- **The token of the drift check keeps its permissions.** `github-settings-drift` asks for the same set, and it needs Contents write for the merge settings. Row 4 needs Administration write.
- **`github-settings-opentofu` is smaller.** The specs `tf-github-root` and `tf-github-private-root` of dan-petty/homelab, `github-repository-module` of dan-petty/infra, and `tf-github-agent-guard` and `github-settings-drift` of this repository already hold the pins, the state, the imports, the unknown key, the converge and the plan. The new capability holds only the split between the roots and the command.
- **The specs of the command are in two folders**, `repos-onboard/cli` and `repos-onboard/service`, and they had 12 more requirements of the deleted rows than the plan knew. The deltas remove them.

### What the module does not do

`github_repository` of the module sets no `auto_init`, so a root creates an empty repository. Row 9 needs a commit on the default branch. `docs/repos/onboard.md` and the step of row 0 tell the person or the agent to push the first commit.

## Decisions

### D1. The roots, the module and the state

- **Shared module**: dan-petty/infra `tf/modules/github-repository` (dan-petty/infra#240). Each root of dan-petty/homelab pins a release tag with `?ref=vX.Y.Z`, and Renovate updates the pin. The module takes the variables of the environment and the workflow permissions with dan-petty/infra#514.
- **Public root**: dan-petty/homelab `tf/github/dan-petty`, with the public repositories of the account (dan-petty/homelab#1267). ADR 0063 moved the live roots to dan-petty/homelab. dan-petty/infra is public and holds only the module, so it holds no state, no workflow of a root and no credential. This amends ADR 0032 section 8.
- **Private root**: dan-petty/homelab `tf/github/dan-petty-private`, with homelab and the site repository (dan-petty/homelab#643). The repository is private, so the names of the private repositories stay in a private repository.
- **OpenTofu state**: the `kubernetes` backend of OpenTofu in namespace `tofu-state`, with `secret_suffix = "github-dan-petty"` and `"github-dan-petty-private"`. The backend keeps each state in Secret `tfstate-default-<suffix>` and locks with a Lease. The planned values of devops-cli are 7,844 bytes (2,130 gzip), so each state stays far below the 1 MiB limit of a Secret.
- **Version pins**: `required_version` and the provider version are exact, and `.terraform.lock.hcl` is in git, as in `tf/examples/` of infra.

One root for each account and visibility gives one plan and one state for each. Both roots are in a private repository (ADR 0063).

### D2. The facts of each repository

`tf/github/dan-petty/repositories.yaml` of dan-petty/homelab holds one entry for each repository. An entry holds only the values that differ from the module, and the IDs that an import needs. The root reads it with `yamldecode(file(...))` and calls the module with `for_each`.

```yaml
devops-cli:
  description: "..."
  has_projects: true
  has_discussions: true
  ruleset_id: 0            # the ID of the live ruleset main, for the import
  ruleset:
    include: ["refs/heads/main"]
    review_thread_resolution: true
    do_not_enforce_on_create: false
    code_scanning_alerts: errors_and_warnings
    code_scanning_security: medium_or_higher
    required_checks:
      - context: Static Analysis
      - context: Tests & Coverage
      - context: Semantic PR title
  release:
    policy_id: 0           # the ID of the branch policy main, for the import
```

- The variable `settings` of the module is an `object` with `optional()` defaults and `validation` blocks. These checks replace `templates/github-repository.schema.json`.
- The object conversion of OpenTofu drops an unknown key with no error (tested with YAML and with `terraform.tfvars`). So the root has an `output` with a `precondition` that fails the plan on a key that the module does not declare.
- The value of `RELEASE_APP_CLIENT_ID` is a root variable with one value for the account, because one release App serves each repository.
- The template keeps no copy of these settings. dan-petty/github-workflows#213 decides which part of `github/repository.yaml` and which questions stay. dan-petty/github-workflows#11 deletes the rest, and it needs a new scope after #213 merges.

### D3. What the module declares

| Resource | Holds | Import ID |
| --- | --- | --- |
| `github_repository` | merge methods, squash title and body, auto-merge, update branch, delete branch, features, description, `security_and_analysis` (secret scanning and push protection) | `<repo>` |
| `github_repository_vulnerability_alerts` | the alerts (the attribute of `github_repository` is deprecated) | `<repo>` |
| `github_workflow_repository_permissions` | `read`, and no approval of a pull request | `<repo>` |
| `github_repository_ruleset` `main` | deletion, non fast-forward, pull request, required checks, code scanning | `<repo>:<id>` |
| `github_repository_environment` `release` | the branch policy setting | `<repo>:release` |
| `github_repository_environment_deployment_policy` | branch `main` | `<repo>:release:<id>` |
| `github_actions_environment_variable` | `RELEASE_APP_CLIENT_ID` | `<repo>:release:RELEASE_APP_CLIENT_ID` |
| `github_actions_variable` | the first repository variable, when one exists (D6) | `<repo>:<name>` |

- `github_repository` has `lifecycle { prevent_destroy = true }`. It sets no `archive_on_destroy`, and it ignores changes of the deprecated `ignore_vulnerability_alerts_during_read`. An import leaves both null, and the first scratch plan showed both as a change.
- The module writes the required checks rule only when the list has a check, because the schema needs one `required_check` block at least (`tofu test` failed with `Insufficient required_check blocks`).
- A repository with `rulesets: false` gets no ruleset, and one with no `release` gets no environment, as ADR 0035 section 3 asks for a private repository on the Free plan.
- The environments that deployments make stay out (devops-cli has 14 of them, beside `release` and `github-pages`). `github-pages` and the Pages site go to the root with #5325.
- `devops tf converge` applies a create or an update of `github_repository_environment` and `github_workflow_repository_permissions` (this change, ADR 0046). A person applies a create of `github_repository_environment_deployment_policy` or `github_actions_environment_variable`, until a plan needs them and a later item allows them.

### D4. The import changes nothing

- The root holds one `import` block with `for_each` for each resource of D3. The blocks stay in the code (ADR 0026, decision 1). An import block for a resource that the state holds does nothing, and after a state loss the plan imports again.
- The first entry of each live repository copies its live values. A change toward the baseline is a later pull request with its own plan.
- **Import evidence**: the scratch root with the live values of devops-cli printed `Plan: 7 to import, 0 to add, 0 to change, 0 to destroy`. With one required check removed from the input, it printed an update of `github_repository_ruleset.main[0]` that removes that `required_check` (the case of #7489).
- `tofu test` with `mock_provider` passes on the module. On a root with import blocks, OpenTofu v1.13.10 crashed (exit 11). So the offline test runs on the module, and the root gets `tofu validate`, `tflint` and the plan of the owner.

### D5. The `main` ruleset and ruleset `quality`

- The live `main` ruleset of devops-cli holds `code_quality` and `code_coverage`. The provider read it with no change, but an update drops each rule that the provider does not model (#3664, issue text). So `main` must hold none of them before the first update.
- GitHub aggregates the rules of the rulesets of one branch, and the most restrictive version applies ("About rulesets"). A second ruleset `quality` holds `code_quality` and, where the live `main` has it, `code_coverage`.
- The move is done. `devops tf converge` moves `code_quality` and `code_coverage` from `main` to `quality` (#8160, ADR 0046, `src/devops_cli/tf/converge.py`). On 2026-12-04 no live ruleset `main` of the public repositories held either rule. So this change has no one-time script of the owner. For a repository that a root adds later, `devops tf converge` makes the move. Do not write a second move script.
- Row 10 of onboard creates `quality` with `code_quality` (severity `errors`) only when the repository has no ruleset `quality` and GitHub gives it Code Quality, and never writes it again. It sends no write to `main`. That ends the loop of the old row 10, which put `code_quality` back into `main` after each move.
- When the live `main` still holds `code_quality` or `code_coverage`, row 10 leaves `quality` to `devops tf converge`. Else converge finds a `quality` that does not hold each moved rule with the same parameters, and it stops (`src/devops_cli/tf/converge.py`).
- The owner changes a threshold in the GitHub UI until the provider holds the rules.

### D6. No secret value reaches OpenTofu

- Provider v6.13.0 has 0 write-only attributes and 0 ephemeral resources (`tofu providers schema -json`). `github_actions_environment_secret` keeps `value` or `value_encrypted` in the state, and `github_repository_webhook` keeps `configuration.secret`.
- So no root declares a secret resource or a webhook. The release key stays with row 6, which seals it and sends it through `gh` with the key from the keyring (`release_secret_row` in `settings_rows.py`). This is decision 4 of ADR 0026.
- **No webhook resource.** Since #4417 (PR #7694, v0.246.0) the Service uses one GitHub App webhook. Row 12 reads `GET /app/hook/config` and writes no repository hook (`src/devops_cli/github/onboard/service_rows.py`). So no repository needs a hook as code. The refusal of `hooks/**` in `devops gh api` stays, and it has no code path. The request of #8345 (G3) for webhooks as code is rejected for this reason.
- **The first repository variable.** A repository variable holds no secret, so D6 does not reject it. The first one goes into the module of dan-petty/infra as `github_actions_variable`. On 2026-12-06 each of the 8 repositories of the public root has 0 repository variables, so this change adds no resource now. A resource with no input is code with no use.
- **A left-over hook.** The hook 692250036 of devops-cli (`active: false`, from before #4417) is not a block of the build. A person deletes it once, because `devops gh api` refuses an agent's write to `hooks/**`.
- The state then holds no secret value. RBAC of namespace `tofu-state` protects it. The identity of the machine that runs `devops tf` writes it, and the drift identity of homelab#523 gets `get` and `list` only. State encryption is deferred: a passphrase is one more secret that the owner and the drift Job must hold, and it protects nothing that is secret.
- A check of the CI of each root (dan-petty/homelab#359, dan-petty/homelab#1267) keeps it so: `! git grep -nE 'resource "github_(actions_(environment_)?secret|actions_organization_secret|dependabot_secret|codespaces_secret|repository_webhook)"' -- tf/github`.

### D7. A person merges, and a command applies

The owner decided on 2026-12-02 (comment on #7497): dan-petty/infra is a public repository, so no runner scale set is registered to it, and no workflow of infra holds a cluster credential or a settings token. This replaces the CI apply that the owner accepted on 2026-11-28. ADR 0063 then moved both live roots to dan-petty/homelab.

- **Dropped.** The workflow `tf-github.yml` of infra, the runner label `runner-infra` (dan-petty/homelab#642, closed as not planned), the two GitHub Apps, the environment `github-settings` and the tfcmt plan comment of infra. No CI job applies a root.
- **The apply.** A person or an agent opens a pull request in dan-petty/homelab, and an agent merges it (owner decision of 2026-11-27). Then an agent runs `devops tf converge <root>` (ADR 0046). The first run saves the plan and stops. A second agent compares the plan with `repositories.yaml` and records its SHA-256 on the issue. The second run applies only the matching `--plan-file` and `--reviewed-sha256` (ADR 0063, both roots).
- **Allowed changes.** The command applies 0 deletes, 0 replaces, and `create` or `update` of the types of `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`. A person applies each other change with `devops tf init`, `plan`, `apply --plan-file` and `drift`, from a machine that reaches the state in the namespace `tofu-state`. The apply of such a change keeps one person approval: the person reads the saved plan.
- **Pull request.** The plan of a pull request of dan-petty/homelab, `tofu plan -refresh=false -lock=false`, shows the change of the pull request against the state, with no read of the live settings, so the merge settings show no false change (#3382). The plan comment exists only for the roots of homelab.
- **Agents.** An agent cannot run `devops tf apply` on a `tf/github` stack, and it cannot review a pending deployment (#7534, done). Its only apply path is `devops tf converge`.
- **Drift.** #5328 stays in the cluster. It plans both roots with the token of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` (#6888), because the reader App gets no merge settings (#3382).

### D8. What stays in `devops repos onboard`

Row numbers stay, so `--only` lists, scripts and documents keep their meaning. Rows 1, 2 and 5 go, and `--only` refuses their numbers with a message that names the root.

| Row | After the change |
| --- | --- |
| 0 Preflight | Stays. A missing repository fails with the step: add it to a root of OpenTofu in dan-petty/homelab, merge the pull request, and run `devops tf converge`. |
| 1 Create | Goes: `github_repository` creates the repository. |
| 2 Repository | Goes: `github_repository`. |
| 3 Security | Keeps private vulnerability reporting (#2399), immutable releases (#2746) and the default setup (pull request #3315). The alerts and the workflow permissions go. |
| 4 Code Quality | Stays (#2877). |
| 5 Environment | Goes: the environment resources. |
| 6 Release secret | Stays (D6), with the variable `RELEASE_APP_KEY_FINGERPRINT` (#10716). |
| 7 App check | Stays. |
| 8 Labels | Stays: the workflow labels of the package and `.github/labels.yml` (ADR 0026, decision 4). |
| 9 Template pull request | Stays, with no check names for row 10. |
| 10 Ruleset | Becomes "Quality ruleset" (D5). |
| 11 Ready | Stays. |
| 12 to 16 | Stay: webhook, Service, cluster, RAG, OpenSpec. |

Each row that stays compares its own value with the live value, with no shared diff. Each kept call has a code comment that names its upstream item, so a provider release that holds the setting shows which call to delete.

Lines of `src/devops_cli/github/onboard/`, from `git diff --numstat` of the build. The plan estimated 1,040 deleted and 60 added lines at 70dc18c65. Later fixes of the deleted rows made the engine larger.

| Part | Deleted | Added |
| --- | --- | --- |
| `settings_rows.py`: rows 1, 2, 5, the provider part of row 3, the `main` part of row 10, their constants | 1,027 | 195 |
| `ruleset_merge.py` | 255 | 0 |
| `model.py`: the diff, its document constants, the options of row 1, the check names and the warnings of row 10 | 86 | 4 |
| `baseline.py`: the settings file and its schema | 114 | 11 |
| `routes.py`, `run.py`, `template_pr.py`: the routes, the order and the check names of the deleted rows | 311 | 57 |
| `__init__.py`, `drift.py`, `service_onboard.py` | 14 | 14 |
| Total | 1,807 of 5,640 | 281 |

### D9. Migration order

1. The owner accepts ADR 0041: the merge of the build pull request of step 7.
2. dan-petty/infra#240: the module `tf/modules/github-repository`, its `tofu test`, `tflint` and `trivy config`, and a release (closed).
3. This change, first slice: `devops tf converge` accepts `github_repository_environment` and `github_workflow_repository_permissions`. dan-petty/infra#514 needs it.
4. dan-petty/infra#514: the module variables of the environment and the workflow permissions, and a release.
5. dan-petty/homelab#1267: the root stacks of `tf/github/dan-petty`. The first plan says `N to import, 0 to add, 0 to change, 0 to destroy`. An agent runs `devops tf converge`, and then `tofu plan -detailed-exitcode` exits 0. Each other public repository follows the same proof, devops-cli last.
6. dan-petty/homelab#643: the private root, proved as in step 5.
7. devops-cli: the build pull request of this change (#7497). It goes after steps 5 and 6, so no setting is without a writer.
8. dan-petty/github-workflows#11: delete what dan-petty/github-workflows#213 leaves unused, and release. Renovate brings the release, and `copier update` deletes the file in each consumer. It needs a new scope after #213 merges.
9. #5328: the drift job plans both roots.

### D10. Related items

- #7445 (which key differs) and #7305 (the client ID of the release App) end with the deleted rows: the plan names each attribute, and the root holds the client ID.
- #7309, #7310, #7406 and #7411 are faults of the template pull request (audit rank 16). This change does not touch them.
- #5325 returns to its stack form: the Pages site, `github-pages` and the collaborators of devops-cli go into the root, and dan-petty/infra#175 and #188 move there.
- #5329 (remove `devops gh branch-protection`) and #5311 (the plan of the settings as code) stay open.
- dan-petty/homelab#359 now checks only the private root, and dan-petty/homelab#360 (the root of retric-ai) follows the same split by visibility.

## Security

- **Trust boundary**: CronJob `repos-drift` (`k8s/devops/cronjob-repos-drift.yaml`) runs `devops repos onboard --all --plan` with the installation token minted from `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` in Secret `devops-cli`, sending only `GET` requests for rows 0, 3, 4 and 6 to 11 with `automountServiceAccountToken: false` and Pod Security `restricted`. No writer App key or `tofu apply` exists in `k8s/` or in a workflow (D6, D7).
- **Person confirmation**: a person or an agent merges the pull request of a root. The second-agent review of the saved plan gates `devops tf converge`, and a person reads and applies each change that the command refuses (D7, ADR 0046, ADR 0063).
- **Failing checks**: the hooks `kube-linter` and `kubeconform` (`uv run pre-commit run kube-linter --hook-stage manual --all-files`) fail if `repos-drift` weakens pod security or mounts a ServiceAccount token, and the route-ownership test in `tests/github/onboard/test_onboard_routes.py` fails if `ROUTES` holds any OpenTofu write route.

## Rejected alternatives

- **One root for each repository.** It gives 11 backend blocks, 11 states and 11 plans for each drift run, and each root repeats the provider block. The state of 11 repositories fits in one Secret (D1: 7,844 bytes of planned values for devops-cli).
- **The root reads `github/repository.yaml` or `.copier-answers.yml` of each repository with `data "github_repository_file"`.** The plan of a homelab pull request then changes when another repository merges, and a new repository has no file before the first apply creates it. Required checks are a fact of the ruleset, which the root owns.
- **The REST bodies of the template as the input.** They are the REST bodies of the deleted engine, and their schema is 391 lines that the module types replace (`templates/github-repository.schema.json`).
- **`terraform.tfvars` in place of YAML.** It gives no stricter check: an unknown key passes in both forms on OpenTofu v1.13.10 (scratch test). The YAML file reads the same as the files of the template.
- **Labels in `github_issue_labels`.** The resource is authoritative and deletes each label that it does not list. Row 8 also creates the workflow labels of the package (`service_rows.py:132-148`, `WORKFLOW_LABELS`), and the Service and release-please write labels. ADR 0026 decision 4 keeps labels out.
- **`github_repository_webhook`.** Its secret goes into the state (D6), and #4417 removes the webhook of each repository.
- **One ruleset `main` with an API call that adds `code_quality` after each apply.** Two writers of one object: each apply drops the rule, and each run of the call adds it again (#3664).
- **`lifecycle { ignore_changes = all }` on `main`.** Upstream users of #3664 do this, but then the plan shows no change of `main`, also not the removal of a required check.
- **`Mastercard/restapi` 3.0.0 for the five calls.** It is maintained and Apache-2.0 (release of 2026-02-27). Four of the five endpoints are toggles with `PUT` and `DELETE` and no ID, or `PATCH` only, so each object needs method overrides. No read-only plan of these objects ran, so their drift behavior is not proved. Deferred, not refused.
- **The reader App for the drift Job.** It cannot read the merge settings (#3382, #6888), so each night would show drift.
- **An apply by CI in environment `github-settings`.** Dropped by the owner decision of 2026-12-02 (D7). The public repository dan-petty/infra can run no runner scale set.
- **The root in homelab with an environment gate.** homelab is private, and GitHub gives required reviewers to no private repository on the Free, Pro or Team plan.
- **An apply on merge with no approval.** The `main` rulesets of infra and homelab need 0 approvals (`required_approving_review_count: 0`), and agents merge with the gh login of the owner, so a merge is no person gate.
- **GitHub-hosted runners with the `kubernetes` backend.** They cannot reach the API server of the cluster.
- **An S3 backend on the SeaweedFS of the cluster, behind the tunnel.** The S3 gateway of SeaweedFS is a ClusterIP Service behind `k8s/object-store/networkpolicy.yaml` of homelab. A public route would put the object store, which holds other buckets, on the internet with key authentication only, because the S3 backend of OpenTofu sends no Cloudflare Access headers. A bucket outside the cluster (R2 or S3) with OpenTofu state encryption is deferred until the owner has one.
- **Runs with no state, from the import blocks only.** A resource that the configuration no longer lists is in no plan, and the server IDs of a new ruleset or policy must go back into `repositories.yaml`.
- **A plan with a refresh in the pull request job.** It needs a token that reads the merge settings (Contents write), or it shows them as `false -> true` (#3382).
- **The public root in dan-petty/infra.** ADR 0063 rejects live state in dan-petty/infra, because it breaks the pure-template boundary of that repository.
- **OpenTofu state encryption with `pbkdf2`.** D6: the state holds no secret value, and the passphrase is one more secret.
