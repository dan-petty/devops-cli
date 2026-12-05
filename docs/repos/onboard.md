# Onboard a repository

`devops repos onboard` onboards one GitHub repository in one command ([ADR 0035](../adr/0035-the-onboard-command-owns-the-repository-settings.md), #6773). It applies the settings baseline of the template repository, opens one pull request with the files of the template, and connects the repository to the Service. It does each step that the GitHub API allows. It prints each other step with its reason ([Steps after the run](#steps-after-the-run)). The command help gives a summary. This page gives the rest.

## Onboard a new repository

1. Store the release App once (step 2 of [Steps after the run](#steps-after-the-run)):

   ```sh
   devops config set github.release_app_client_id <client-id>
   devops config set github.release_app_private_key --from-file <key.pem>
   ```

2. From a clean checkout of `origin/main` of devops-cli, with your own gh login, run:

   ```sh
   devops repos onboard <owner>/<name> --confirm
   ```

   Add `--create --visibility public` for a repository that does not exist yet, and `--scope <scope>` once for each Conventional Commit scope of the repository.

3. Do the steps that the output lists at its end, as [Steps after the run](#steps-after-the-run) gives them.

Run the command again at any time. On an onboarded repository it sends no write and exits 0. After a failure, a new run goes on from the live state. Run `devops repos onboard <owner>/<name>` first to see the plan: it reads and writes nothing.

## Modes

- `--plan` (the default) reads only: GET requests to the API, and the clone of the template by `copier`. It exits 1 when a row has a change to make, a failure or a read that failed.
- `--dry-run` sends no request and starts no program. It lists the reads of each row and each write route with its owner.
- `--confirm` writes each difference. It exits 1 when a row has a failure or a read that failed.
- `devops repos onboard --all --plan` checks each repository of `service.repos`: the drift check that the [nightly Job](#the-nightly-job) runs. After the reports it prints one line for each repository with its state: `drift`, `not readable` or `clean`. `--all` refuses `--confirm`.
- `--only <row>,...` runs only the rows that it names, such as `--only 2,3,8`.

## The baseline

The baseline is the [Copier](https://copier.readthedocs.io/) template of `github.template_repository` (default dan-petty/github-workflows). The command renders it at the template ref: `--template-ref`, else `_commit` of `.copier-answers.yml` of the repository, else the latest release tag of the template repository, which it reads at run time. It runs the `copier` program and does not import the Copier library, because the library needs `jinja2-ansible-filters`, which is GPL3. The runner image gets the program from the devtools image. The Service image installs it from the hashed requirements of `python/copier.txt` (#7785). On another host, install it with `uv tool install copier`. Without it, the rows that read the baseline are `not readable`, and step 10 below gives the install. The rendered `github/repository.yaml` holds the settings, and it must match `templates/github-repository.schema.json` of the template at the same ref. The rendered files and the agent files of `devops ai agents --template` are the source of the template pull request, which holds only [the files that the repository lacks](#files-that-the-repository-owns).

A repository whose `.copier-answers.yml` names another template source in `_src_path` has a `_commit` of that source. When the template repository does not have that tag, the rows that read the baseline are `not readable`. The repository then takes the template one time from the template repository with `copier recopy` (dan-petty/infra#217).

The flags `--scope`, `--release-flow/--no-release-flow` and `--release-type` give the answers of the render only before `.copier-answers.yml` exists. After the first render, the file holds the answers, and the command refuses a flag that gives another value, with exit status 2. Change an answer with `copier update --data <question>=<answer>`. Renovate's copier manager proposes each new tag of the template.

## Files that the repository owns

Row 9 writes a template file only when the repository lacks it, at first onboarding (#8334). A repository that holds a file keeps its text, also when it differs from the render, such as its own `AGENTS.md`, `.github/CODEOWNERS` or `openspec/config.yaml`. The output lists such a file under `Kept as the repository holds them`. A link, a folder or a file that reads as no text at the path of a template file counts as held: only a 404 makes the path missing. A repository that lacks no file gets no pull request and no write. A template pull request that an older run opened and that adds no file now stays open, and row 11 does not merge it: an agent closes it.

Row 9 does not update a file that it finds. The render is at `_commit` of `.copier-answers.yml`, so a file that equals the render holds no change to write, and a file that differs holds a local change of the repository, which an overwrite would destroy. Renovate brings each new tag of the template with `copier update`, a 3-way merge. It keeps the local text of a file that the template does not change. When the template changes the same lines as a local change, the Renovate pull request holds inline conflict markers in that file, and an agent or a person resolves them there. Issue #8334 leaves each update to Renovate.

## The template repository

`github.template_repository` is the source of the template files, not a render of them: its own workflows are the reusable workflows that the rendered files call. So rows 9 and 11 of that repository are `skipped`: they write no file, open no pull request, mark none ready and merge none. A skipped row is no drift. The command knows the repository also under another name. It compares the name that you give and the name in the answer of GitHub with the setting. When both differ, it reads the present name of the configured repository with `GET /repos/<template>`, which GitHub answers after a rename or an owner move. Rows 9 and 11 are `not readable` while that read fails. The other rows run as for each repository. With no template pull request, row 10 keeps each live required check and adds no check run, so a check that the template repository needs goes in its `github/repository.yaml`.

## Rows

Each row reads the live state with GET, compares it with the baseline, and writes only the differences. A live answer can hold more keys than the baseline. GitHub leaves a field out of its answer to a token that may not read it, so rows 2 and 10 compare only the keys that the answer holds. A key that the answer does not hold is unknown, not a difference: with no other difference the row is `not readable`, its reason names the keys, and a step names the permission and the command that reads the row with your own login (#6875). Each write goes through one route of `src/devops_cli/github/onboard/routes.py`, which names its owner.

| Row | Name | What it does |
| --- | --- | --- |
| 0 | Preflight | The token must hold the scopes `repo` and `workflow`. A 403 of the rulesets of a private repository is the limit of the Free plan (D2). The row fails on a variable or secret `SERVICE_APP_*` (#6771). With `--confirm`, a failed row 0 stops the run before its first write. For a repository that does not exist, the row checks the scopes before row 1 creates it. |
| 1 | Create | `POST /user/repos` with `auto_init`, only with `--create` and `--visibility`, and only for a repository of your login. |
| 2 | Repository | One `PATCH /repos/<repo>` with the keys of `repository` of the baseline that differ, and `has_issues: true`. A security feature that the plan does not have is left out. A commit message goes with its title, because GitHub requires the title with the message. GitHub gives the merge settings only to a token with Contents write ([get a repository](https://docs.github.com/en/rest/repos/repos#get-a-repository)). |
| 3 | Security | The vulnerability alerts, the private vulnerability reporting, the immutable releases, the CodeQL default setup and the permissions of the job token. A security feature that the plan or visibility does not have is left out. |
| 4 | Code Quality | `not available` when GitHub answers 404, as on a plan with no Code Quality; else `state: configured`. |
| 5 | Environment | With the release flow: the environment `release`, its branch policy `main` and the variable `RELEASE_APP_CLIENT_ID` from `github.release_app_client_id`. |
| 6 | Release secret | With the release flow: `RELEASE_APP_PRIVATE_KEY`, sealed by the code of `devops gh secret sync --env`. The value comes from `--release-key-file` or the credential `github.release_app_private_key`. The row checks the secret by name, and writes it when it is missing or with `--rotate-release-key`. No output, log, plan or error holds the value. |
| 7 | App check | `GET /repos/<repo>/installation` with the JWT of each App whose ID and key the configuration holds (`service.github_app`, `renovate`). The row sends no write: each App of the account holds all of its repositories. |
| 8 | Labels | Creates each workflow label of the package and each label of `.github/labels.yml` that GitHub lacks. A label that differs stays, and the output lists it. |
| 9 | Template pull request | Writes each rendered template file that the repository lacks to `ci/repository-template`, in one commit, and opens the draft pull request `ci: add the files of the repository template`. A file that the repository holds keeps its text, also when it differs from the render ([files that the repository owns](#files-that-the-repository-owns), #8334). The branch is always the default head plus one commit: the commit takes the default head as its parent, and a branch that is older moves to it. A run sends no write while the files of the open pull request are the files that the repository lacks, so a commit on the default branch alone gives no new commit. A file that an older run left in the pull request and that the repository holds, or that the template no longer renders, leaves the branch with the next commit. The row is `skipped` for [the template repository](#the-template-repository). When the branch of an open pull request needs a repair and the default branch needs no file of it, the commit takes the tree of the default branch, with no tree write. The row waits for the check runs of the head, at most 15 minutes. A failed check fails the row. A wait that ends first leaves the row `waiting`, and the next run goes on. When no file needs a write, the row reads the check runs of the open template pull request and gives them to row 10. A merged or closed template pull request gives row 10 no check: its head ran the workflows of that time, and a name that it reported can be a name that no workflow reports now (#7476). |
| 10 | Ruleset | The ruleset `main` of the baseline, merged with the live ruleset: each live rule, the required checks rule included, each live value that is stricter than the baseline value, and each live parameter that its comparison table does not rank. The merge writes the baseline value where the live value is weaker, and it adds each baseline rule and each baseline required check. The row also adds each check run of the template pull request that ended `success` (D3) and the required checks rule of the ruleset `main` in the `github/repository.yaml` of the default branch of the repository. A check run that ended `skipped` adds no check. A matrix leg, a check name of the shape `<job> (<values>)`, gives way to the name of its job, so the ruleset requires the aggregate check that each pull request reports. A live required check that only a skipped check run gave, or that is the leg of a job that ended `success`, leaves the set, and the change line names it after `; dropped`. With no open template pull request, the row keeps each live check and adds no check run. A check that a repository needs goes in the `github/repository.yaml` of its baseline: that file wins for each parameter of the rule that it sets and for the entry of each check that it names, and no source removes a check that another source requires. The row checks the file against the schema of the template at the same ref, and a file that does not load or that the schema refuses makes the row `not readable` (#7423). It waits while the checks of the template pull request have not passed. GitHub gives `bypass_actors` only to a token with write access to the ruleset ([get a repository ruleset](https://docs.github.com/en/rest/repos/rules#get-a-repository-ruleset)). |
| 11 | Ready | `skipped` for [the template repository](#the-template-repository). Else it marks the template pull request ready and turns on auto-merge with the squash method and the head that the checks ran on. When GitHub has nothing to wait for, it merges the pull request at once, as `gh pr merge --auto` does (D3). When a commit reached the branch after the checks, the row is `waiting` and writes nothing, and the next run checks the new head. When the default branch needs no file of the pull request that row 9 repairs, the row is `skipped`: a merge would only add an empty commit. Close that pull request. |
| 12 | Webhook | Checks `GET /app/hook/config` with the Service App JWT when `service.webhook_url` differs from its default (#4417). Returns `present` when the App webhook URL matches `service.webhook_url` and uses `content_type == "json"`; otherwise returns `person` (or `not readable` if the config cannot be read) without writing per-repository hooks. |
| 13 | Service | Reads `service.repos` and the `devops-cli-config-overrides` ConfigMap in the Kustomize-rendered environment tree (`--k8s-dir`, project profile, or `infra.repos`, #7874). Returns `present` only when both lists hold the repository. When local `service.repos` holds the repository but the rendered ConfigMap lacks it, returns `pending` on `--plan` or `person` (`devops-cli-config-overrides`) on `--confirm` with no deploy; when no rendered ConfigMap can be read, returns `person` (`infra.repos`, `--k8s-dir`). With `--confirm` on a new repository (D4): adds the repository to `service.repos`, then runs `devops k8s push-secrets --only devops/devops-cli --rotate` and `devops k8s deploy-stack --stack devops`, unless `--no-deploy`. It does this only from a clean checkout of `origin/main` of devops-cli. Unless `--no-deploy`, it also needs the environment tree with its Argo CD Applications and `cluster-secrets.toml`, in a checkout that is clean at its `origin/main`, and both commands get it with `--k8s-dir`. Else the row is `refused` with the reason, and the other rows run. |
| 14 | Cluster | With `--service`: the step of the services entry of the repository in the environment repository. |
| 15 | RAG | The `indexed`, `rag visibility` and `rag schedule` reads of the Qdrant points of the repository (#3771). With `--confirm`, an index that is not current gets the ingestion pass of the repository alone, when `service.repos` holds it. The row does not change the exit code. |
| 16 | OpenSpec | The planning setup that the stage job reads: `openspec/config.yaml` with `schema: spec-driven`, and the folder `openspec/specs/` (#3770). The row reads the file with `GET /repos/<repo>/contents/openspec/config.yaml` and the folder with `GET /repos/<repo>/contents/openspec/specs`, at the default branch and at the head of the open template pull request. It writes nothing: row 9 adds both files. |

Row 10 keeps each live rule, the required checks rule included, keeps each live value that is stricter than the baseline value, writes the baseline value where the live value is weaker, lets the `github/repository.yaml` win each parameter of the required checks rule that it sets, and adds each baseline rule and required check; it writes one warning line that starts with ` ! ` for each setting that it keeps, and it leaves the choice to lower a setting to the owner (rule 5 of `AGENTS.md`, #7326).

A private repository on the GitHub Free plan gets no release flow (D2), also with `--release-flow`: no release workflow, no `release` environment, no key and never a repository secret, and no ruleset, because GitHub answers 403. The rows 5, 6 and 10 are `skipped`.

Each row ends in one state: `present`, `pending` (a plan found a difference), `applied`, `waiting`, `skipped`, `not available`, `person`, `refused`, `missing` (the repository lacks a file that it must hold), `invalid` (the file is there and fails a condition), `not readable` or `failed`. The states `missing` and `invalid` belong to row 16, and they count as a failing row.

## OpenSpec

Row 16 reports the OpenSpec setup of the repository, because the stage job plans each item with it (#3770). It ends in one of four states:

- `present`: the config file parses, names `schema: spec-driven`, and a file is under `openspec/specs/`.
- `missing`: the default branch holds no `openspec/config.yaml`. The reason names the path.
- `invalid`: the config file does not parse as YAML, names another schema, or no file is under `openspec/specs/`. The reason names the failed condition. For the folder it also names the next step: the next `copier update` of the template, which Renovate brings, or a commit of `openspec/specs/.gitkeep`.
- `waiting`: the default branch fails a condition, and the head of the open template pull request passes each one. The next run reads `present` after the merge.

The template pull request of row 9 writes both files, from the repository template of `github.template_repository`: `openspec/config.yaml`, with its comment lines, the schema, the context line and the rules for proposal, specs, design and tasks, and the empty placeholder `openspec/specs/.gitkeep`. Row 16 adds no file itself, and a second `--confirm` writes nothing while the pull request matches the baseline. The config file is project-neutral, so after the merge an agent fills the marked `Product:` line of its `context` from the README of the repository, in 1 pull request. A second agent checks that the line names the product of the README, and comments once; on a failure the first agent stops and comments the evidence. A run with `--only 16` reads the default branch alone, because row 9 does not run and no head of a template pull request is known.

## Steps after the run

The output ends with `Agent steps:` (for steps an agent can run, each with its command, limit and second-agent review) before `Person steps:` (for steps that GitHub or `SECURITY.md` keeps with a person). Each step has the document that gives the reason.

1. **Each repository:** run the command with your own login. Only the authenticated user creates a personal repository ([create a repository](https://docs.github.com/en/rest/repos/repos#create-a-repository-for-the-authenticated-user)), and rulesets need admin access ([rulesets](https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset)).
2. **Once, a person:** store the release key and the client ID with `devops config set`. GitHub shows the private key only on the page of the App, to a person who logs in. It never gives a secret value back ([Actions secrets](https://docs.github.com/en/rest/actions/secrets)). After a new key, an agent runs `devops repos onboard <repo> --confirm --only 6 --rotate-release-key` for each repository of the release flow. The command prints 0 characters of the key. A second agent checks that row 6 is `present` and that the next release run passes, and comments once. On a failure, the first agent stops and comments the evidence. The person revokes the old key only after a pass.
3. **A private repository on the Free plan:** make it public or move the account to a paid plan to give it a release flow. GitHub gives environments on the Free plan to public repositories only ([environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)).
4. **With `--service`:** an agent adds the services entry of the repository to the environment repository in 1 pull request. The rules of that repository name who merges it. In dan-petty/homelab, a second agent vets the pull request against its required checks and merges it. On a failed check, it comments the evidence and does not merge.
5. **Only when row 7 finds an App that does not hold the repository:** add the repository to the installation in Settings > Applications ([install a GitHub App](https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party)).
6. **Only when row 12 reports that `service.webhook_url` holds its default:** an agent opens 1 pull request. It sets the public URL of the Service webhook route in the Service overrides of the environment repository. For a run of a workstation, the agent gives the URL as `DEVOPS_CLI_SERVICE_WEBHOOK_URL=<url>`, because an agent never changes `config.yaml` (AGENTS.md rule 12). A second agent checks that row 12 of the next run does not report the default, and comments once. On a failure, the first agent stops and comments the evidence, with at most 1 more pull request. The row reads and writes no hook while the setting holds its default, so a plan of a workstation that holds no cluster values is safe (#7308).
7. **Only when row 12 withholds a new secret of an existing hook:** run `devops repos onboard <repo> --confirm --only 12,13` from a clean checkout of `origin/main`, so that the run that writes the secret also pushes it to the cluster. The row writes no secret in a run that leaves row 13 out, sets `--no-deploy`, or fails the checks of row 13 (#7308).
8. **Only when row 13 is refused or with `--no-deploy`:** run push-secrets and deploy-stack from a clean checkout of `origin/main` of devops-cli, with an environment tree whose checkout is clean at its `origin/main`: set `infra.repos`, or give `--k8s-dir <homelab-checkout>/k8s` ([cluster](../CLUSTER.md)). A secret that row 12 withheld needs the same run: `devops repos onboard <repo> --confirm --only 12,13`.
9. **Only when row 0 names a missing scope:** run `gh auth refresh -s <scope>` ([scopes](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps)).
10. **Only when the `copier` program is not on PATH:** an agent installs it with `uv tool install copier` ([Copier installation](https://copier.readthedocs.io/en/stable/#installation)), with at most 2 tries, and checks that `copier --version` exits 0. The Service image and the runner image hold copier, so for a pod of the cluster, the agent files 1 bug with the image tag. A second agent checks that the next run has no row `not readable` for copier, and comments once. On a failure, the first agent stops and comments the evidence.
11. **Only when row 10 reports a check after `; dropped`:** run `devops repos onboard <owner>/<name> --confirm --only 9,10` with your own login, so that the ruleset no longer requires the check. The nightly drift run reports such a check for each repository of `service.repos` that has an open template pull request (#7318). A required check of a repository whose template pull request merged stays: remove it in the ruleset of the repository ([rulesets](https://docs.github.com/en/rest/repos/rules#update-a-repository-ruleset)).

## The nightly Job

CronJob `repos-drift` (`k8s/devops/cronjob-repos-drift.yaml`, #6783) runs the drift check each night at 03:41 UTC in the runner image ([cluster](../CLUSTER.md#repository-drift)). It runs `devops repos onboard --all --plan --only 0,1,2,3,4,5,6,7,8,9,10,11`, the rows that its token can read:

- Row 12 stays out: it needs the keyring map of the webhook secrets, a secret value, and #4417 deletes it.
- Row 13 stays out: with `--all`, `service.repos` holds each repository, so the row reads no live state.
- Rows 14 and 15 stay out: row 14 runs only with `--service`, and row 15 informs only and needs a Qdrant key.
- Row 16 stays out until the `--only` list of the CronJob manifest names it. Its reads need only Contents read, which the token holds, and the manifest names rows 0 to 11 today.

The pod acts as the GitHub App of the Service, and `service.github_app.drift_check` makes its installation token ask for `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only: read on Actions, Checks, Environments, Issues, Metadata, Pull requests and Secrets, and read and write on Administration and Contents. GitHub gives the merge settings of row 2 only with Contents write, and `bypass_actors` of row 10 and the Code Quality setup of row 4 only with Administration write (#6888). The pod holds the key of the App, which can mint a write token anyway. A plan sends GET requests only: the writer of the command sends no write without `--confirm`, and `--all` refuses `--confirm`. An installation token has no OAuth scopes, and GitHub refuses it `GET /user`, so row 0 sends no such request and notes that the token reports no OAuth scopes.

`--all --plan` sets the gauge `devops_cli_repos_drift_rows` of each repository, with the label `state`:

- `drift`: the rows that are `pending`, `failed`, `waiting`, `missing` or `invalid`, the rows off the baseline.
- `not_readable`: the rows that are `not readable`. Such a row is its own state: it is no drift, and the repository is not clean.

Each run sets both values, zero included, and a row that informs only does not count. The alerts `RepositorySettingsDrift`, `RepositorySettingsUnreadable` and `RepositoryDriftCheckStopped` read the gauge ([alerting](../../k8s/README.md#alerting)). The command exits 1 on a drift row or a not readable row, so the Job then ends `Failed`: the gauge is the report.

The rows that read the baseline need the program `copier`. The runner image gets it from the devtools image (dan-petty/devtools pull request 43). Without it, these rows are `not readable` with step 10, which installs copier, and `RepositorySettingsUnreadable` fires for each repository.

The Job leaves out row 12, so it does not check the hook of the Service. Without `github.release_app_client_id` in ConfigMap `devops-cli-config`, row 5 gives the step of the variable and does not compare its value.

## The round of the Service

In each round, the `onboard` row of the Service reads rows 2 to 10, 12, 15 and 16 of each repository of `service.repos`. It writes only rows 8 and 9, and it keeps one onboarding issue (#4664). A row that is `not readable` stops the writes of the round.

When no row is actionable and no person step stays, the round closes the marker-identified issue as completed, and it posts one comment before the close (#8233). A round whose repository holds no open marked issue sends no write. A repository whose rows drift again after a close gets a new issue.

As the App, each token of the round asks for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: the set of the drift check, and Issues, Pull requests and Workflows write (#7785). GitHub gives the Code Quality setup of row 4 and the bypass actors of row 10 only to Administration write. It gives the environments of rows 5 and 6 only to Environments read and Secrets read. Without them, GitHub answers 403, and the row is `not readable`. The tokens of the other rows of the Service keep their own set. The Service image holds the program `copier` for the rows that read the baseline.

## A missing dependency that a job finds

A Service row can find a project-management dependency that the repository lacks. The stage job reads `openspec/config.yaml` at the default branch in each round (`uses_openspec`). With no file, it writes no plan for an item of the repository, and each item gets a reason that names the file. The stage row also names the file in its outcome (`JobOutcome.missing`), which the later rows of the round read. A later row can start the onboarding of the repository from this record (#4664). The template adds `openspec/config.yaml`, so the hold ends when the template pull request merges. Row 16 of the onboarding reports the setup, and it reads `missing` until the file reaches the default branch.
