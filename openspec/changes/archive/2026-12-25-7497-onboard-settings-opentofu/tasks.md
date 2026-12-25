# Tasks

## 1. Record the proposed decision

Kind: other. Reads: `docs/adr/README.md`, `docs/adr/0026-github-settings-are-opentofu-code-the-owner-applies.md`, `docs/adr/0032-infrastructure-templates-live-in-four-homes.md`, `docs/adr/0035-the-onboard-command-owns-the-repository-settings.md`. Changes: `docs/adr/0041-opentofu-holds-the-repository-settings.md` (new), `docs/adr/0026-github-settings-are-opentofu-code-the-owner-applies.md`, `docs/adr/0032-infrastructure-templates-live-in-four-homes.md`, `docs/adr/README.md`.

- [x] 1.1 Write `docs/adr/0041-opentofu-holds-the-repository-settings.md` with `status: proposed` and `amends: ["0026", "0032"]`, add `"0041"` to `amended-by` of `docs/adr/0026-github-settings-are-opentofu-code-the-owner-applies.md` and `docs/adr/0032-infrastructure-templates-live-in-four-homes.md` with their dated `Status History` lines, and regenerate `docs/adr/README.md`
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 1.2 Check the generated documents
  - Verification: `$ uv run devops docs check`

## 2. Move ADR 0035 citations in code and tests to ADR 0041

Kind: other. Reads: `docs/adr/0041-opentofu-holds-the-repository-settings.md`. Changes: `src/devops_cli/config/defaults.py`, `src/devops_cli/github/onboard/__init__.py`, `src/devops_cli/github/onboard/drift.py`, `src/devops_cli/github/onboard/routes.py`, `tests/github/onboard/test_onboard_routes.py`, `docs/CLUSTER.md`, `docs/SDLC.md`, `openspec/specs/repos-onboard/cli/spec.md`, `openspec/specs/repos-drift-alerts/spec.md`.

- [x] 2.1 Change each citation of ADR 0035 in `src/`, `tests/`, `docs/`, `k8s/` and the living specs to ADR 0041
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_routes.py`

## 3. Accept ADR 0041 and supersede ADR 0035

Kind: other. Reads: `docs/adr/README.md`. Changes: `docs/adr/0041-opentofu-holds-the-repository-settings.md`, `docs/adr/0035-the-onboard-command-owns-the-repository-settings.md`, `docs/adr/README.md`, `docs/guidelines/production-readiness.md`, `src/devops_cli/roadmap/project_review/readiness.py`.

- [x] 3.1 The merge of this pull request is the acceptance of the owner. Set `supersedes: ["0035"]` and `status: accepted` with `body-hash` on `docs/adr/0041-opentofu-holds-the-repository-settings.md`, set `status: superseded` and `superseded-by: ["0041"]` with the `Status History` line on `docs/adr/0035-the-onboard-command-owns-the-repository-settings.md`, regenerate `docs/adr/README.md`, and change row ACC-3 of `docs/guidelines/production-readiness.md` and `READINESS_ROWS` in `src/devops_cli/roadmap/project_review/readiness.py` to the roots of ADR 0041
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/project_review/test_readiness.py`

## 4. Take rows 1, 2 and 5 out of onboard

Kind: behavior. Reads: `src/devops_cli/github/onboard/run.py`, `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/github/onboard/routes.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_routes.py`. Changes: `src/devops_cli/github/onboard/run.py`, `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/github/onboard/routes.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_onboard_routes.py`.

- [x] 4.1 Write the failing tests first. In `tests/github/onboard/test_onboard_rows.py`: a plan of a repository that the fake does not hold makes row 0 `failed` with the agent step that names the root and `devops tf converge`, and sends no write; a `--confirm` of an onboarded repository prints no row 1, 2 or 5. In `tests/github/onboard/test_onboard_routes.py`: `_OTHER_OWNERS` names the routes of OpenTofu (a create and a `PATCH` of a repository, the environment and its branch policies, `/vulnerability-alerts`, `/actions/permissions/workflow`, and `PUT` and `DELETE` of a ruleset), and no route of `ROUTES` matches one
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_routes.py` fails on the base
- [x] 4.2 Delete rows 1, 2 and 5 from `ROW_NAMES` and the run order in `src/devops_cli/github/onboard/run.py`, delete `create_row`, `repository_row`, `environment_row`, their helpers and constants in `src/devops_cli/github/onboard/settings_rows.py`, delete their routes and reads in `src/devops_cli/github/onboard/routes.py`, give row 0 the agent step for a missing repository, move the write of `RELEASE_APP_KEY_FINGERPRINT` to row 6, delete the setting `github.release_app_client_id`, and delete the tests of the deleted rows
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_routes.py`

## 5. Refuse deleted rows and options in the CLI

Kind: behavior. Reads: `src/devops_cli/commands/repos.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/github/onboard/run.py`, `tests/commands/test_repos_onboard.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/commands/repos.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_repos_onboard.py`, `tests/support/github_repository.py`, `docs/commands/repos.md`.

- [x] 5.1 Write the failing tests first. In `tests/commands/test_repos_onboard.py`: `--only 1`, `--only 2` and `--only 5` exit 2 with a message that names `tf/github/<owner>`, `--create` and `--visibility` are unknown options, and a plan of a missing repository exits 1 with the root in its output
  - Verification: `$ uv run pytest -n 4 tests/commands/test_repos_onboard.py` fails on the base
- [x] 5.2 Make `--only` refuse a deleted number in `src/devops_cli/commands/repos.py`, delete the options `--create` and `--visibility` and their help in `src/devops_cli/lang/en/help.py`, and update `tests/support/github_repository.py`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_repos_onboard.py`
- [x] 5.3 Edit `docs/commands/repos.md` for the removed options and regenerate the documents with `uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 6. Keep only provider-missing calls in rows 3, 4 and 10

Kind: behavior. Reads: `src/devops_cli/github/onboard/settings_rows.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/commands/test_repos_onboard.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/github/onboard/settings_rows.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/commands/test_repos_onboard.py`, `tests/support/github_repository.py`.

- [x] 6.1 Write the failing tests first in `tests/github/onboard/test_onboard_rows.py`: a `--confirm` of a repository with immutable releases off sends one `PUT /repos/<repo>/immutable-releases` and no request to `vulnerability-alerts` or `actions/permissions/workflow`; a repository with no ruleset `quality` gets one `POST /repos/<repo>/rulesets` with the name `quality` and the one rule `code_quality`; a repository with a ruleset `quality` of other parameters gets no write and row 10 is `present`; no run sends a write to a ruleset named `main`; a `main` that holds a moved rule makes row 10 `person`; a 404 of the Code Quality setup makes it `not available`; a rate limit makes a row `not readable`; a second `--confirm` sends no write. In `tests/commands/test_repos_onboard.py`, the drift scenarios over `service.repos` use a repository with immutable releases off in place of one that allows merge commits
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py` fails on the base
- [x] 6.2 In `src/devops_cli/github/onboard/settings_rows.py` and `tests/support/github_repository.py`, make row 3 compare and write only private vulnerability reporting, immutable releases and the default setup, each with a code comment that names its upstream item (#2399, #2746, pull request #3315); keep row 4 and give it the comment of #2877; make row 10 the create-only row of ruleset `quality` with the comment of #3664; and make each row compare its own value with the live value
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py`

## 7. Drop the settings schema and diff engine from baseline and model

Kind: behavior. Reads: `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/model.py`, `src/devops_cli/github/onboard/template_pr.py`, `tests/github/onboard/test_onboard_rows.py`. Changes: `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/model.py`, `src/devops_cli/github/onboard/template_pr.py`, `tests/github/onboard/test_onboard_rows.py`.

- [x] 7.1 Write the failing tests first in `tests/github/onboard/test_onboard_rows.py`: `render_baseline` succeeds when the rendered template holds no settings file ("github/repository.yaml") and reads no schema, while `resolve_ref` still uses `tag_name` of the latest release when `.copier-answers.yml` is absent
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py` fails on the base
- [x] 7.2 Delete `differences`, `held_differences`, `_list_matches` and `change_lines` of `src/devops_cli/github/onboard/model.py`, delete `_checked_settings`, `read_repository_settings`, `SETTINGS_FILE` and `_SCHEMA_PATH` of `src/devops_cli/github/onboard/baseline.py`, and delete the check names that row 9 records for row 10 in `src/devops_cli/github/onboard/template_pr.py`
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/ tests/commands/test_repos_onboard.py`

## 8. Delete ruleset merge and verify onboard

Kind: other. Reads: `src/devops_cli/github/onboard/ruleset_merge.py`, `tests/github/onboard/test_onboard_ruleset_merge.py`, `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/commands/repos.py`. Changes: `src/devops_cli/github/onboard/ruleset_merge.py`, `tests/github/onboard/test_onboard_ruleset_merge.py`.

- [x] 8.1 Delete `src/devops_cli/github/onboard/ruleset_merge.py` and `tests/github/onboard/test_onboard_ruleset_merge.py`, verify no deleted symbol remains, check types with `mypy`, and write the deleted and added lines of `git diff --stat` in the pull request body against design D8
  - Verification: `$ ! git grep -n -e ruleset_merge -e held_differences -e read_repository_settings -e github-repository.schema.json -e /user/repos -- src/devops_cli/github/onboard src/devops_cli/commands/repos.py tests/github/onboard tests/commands/test_repos_onboard.py tests/support/github_repository.py`

## 9. Run the drift Job on the rows that stay

Kind: behavior. Reads: `k8s/devops/cronjob-repos-drift.yaml`. Changes: `k8s/devops/cronjob-repos-drift.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/repos_drift_tests.yaml`, `tests/commands/test_repos_onboard.py`.

- [x] 9.1 Write the failing test first in `tests/commands/test_repos_onboard.py`: the arguments of the manifest run rows 0, 3, 4 and 6 to 11 of the command and exit 0
  - Verification: `$ uv run pytest -n 4 tests/commands/test_repos_onboard.py` fails on the base
- [x] 9.2 Set the arguments of CronJob `repos-drift` in `k8s/devops/cronjob-repos-drift.yaml` to `--only 0,3,4,6,7,8,9,10,11`, change its comment to name ADR 0041 and the rows that stay, and make the text of `RepositorySettingsDrift` name the onboarding rows
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 10. Correct the documents

Kind: other. Reads: `docs/repos/onboard.md`, `docs/CLUSTER.md`, `docs/commands/repos.md`, `k8s/README.md`, `README.md`. Changes: `docs/repos/onboard.md`, `docs/CLUSTER.md`, `docs/commands/repos.md`, `k8s/README.md`, `README.md`.

- [x] 10.1 Change the row table and the modes of `docs/repos/onboard.md`, the drift Job of `docs/CLUSTER.md` and `k8s/README.md`, `docs/commands/repos.md`, and `README.md`: a new repository starts with an entry in `tf/github/<owner>` or `tf/github/<owner>-private` of dan-petty/homelab, the merge of that pull request and `devops tf converge`, then the command runs the rows that stay
  - Verification: `$ uv run devops docs check`

## 11. Let converge apply the environment and the workflow permissions

Kind: behavior. Reads: `src/devops_cli/tf/converge.py`, `tests/tf/test_converge.py`. Changes: `src/devops_cli/config/constants.py`, `tests/tf/test_converge.py`, `SECURITY.md`, `openspec/specs/tf-github-agent-guard/spec.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.

- [x] 11.1 Write the failing tests first in `tests/tf/test_converge.py`: a plan with a `create` and an `update` of `github_repository_environment` and `github_workflow_repository_permissions` passes the counts check, a `delete` or a replace of each still stops the run, and a `create` of `github_repository_webhook` stops the run before the apply
  - Verification: `$ uv run pytest tests/tf/test_converge.py` fails on the base
- [x] 11.2 Add the two types to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`, name them in `SECURITY.md` and in the requirement "Converge command applies only a checked plan with allowed resource types" of `tf-github-agent-guard`, and add the `Fact out of date` lines to the `Status History` of ADR 0046
  - Verification: `$ uv run pytest tests/tf tests/invariants/test_adr_records.py`

## Workflow follow-up

- #7534 (closed): `devops gh api` refuses an agent's review of a pending deployment.
- dan-petty/infra#240 (closed): the module `tf/modules/github-repository` with `tofu test` (mock provider), `tflint`, `trivy config` and a release (design D1 to D4).
- dan-petty/infra#514 (closed): the variables of the environment and the workflow permissions in the module. It needs section 11 of this change.
- dan-petty/homelab#1267 (closed): the root stacks of `tf/github/dan-petty` with their checks. No workflow of dan-petty/infra plans or applies a root (design D7).
- dan-petty/infra#242 and dan-petty/infra#243: the imports of the public repositories (devops-cli last) now go into the root of dan-petty/homelab#1267 (ADR 0063).
- dan-petty/homelab#643 (closed): the private root `tf/github/dan-petty-private`, applied by `devops tf converge`.
- dan-petty/homelab#359 (closed): the CI check of the private root, with `tflint`, `trivy config` and the secret check of design D6.
- dan-petty/homelab#523 (closed): the read-only identity of the drift job for namespace `tofu-state`.
- #5328 (closed): CronWorkflow `github-settings-drift` plans each root with the token of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` (design D7).
- dan-petty/github-workflows#11: after the build pull request of this change and after dan-petty/github-workflows#213 merges, delete what #213 leaves unused. The scope of #11 changes with #213.
- #5325, dan-petty/infra#175 and dan-petty/infra#188: the Pages site, `github-pages` and the collaborators of devops-cli go into the public root.
- dan-petty/homelab#360: the roots of retric-ai, split by visibility as for dan-petty.
- Pending a person: the owner judges Trivy-config GIT-0001 ("Repository is public", CRITICAL) for each public repository of the root.
- Pending a person: delete the left-over repository hook 692250036 of devops-cli (`devops gh api -X DELETE repos/dan-petty/devops-cli/hooks/692250036`). `devops gh api` refuses an agent's write to `hooks/**`. This is a cleanup, not a block of the build.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
