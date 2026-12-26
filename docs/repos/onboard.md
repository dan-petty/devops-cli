# Onboard a repository

`devops repos onboard` onboards one GitHub repository in one command (#6773). An OpenTofu root of dan-petty/homelab creates the repository and holds its settings ([ADR 0041](../adr/0041-opentofu-holds-the-repository-settings.md)). The command writes the few settings that the root cannot hold, opens one pull request with the files of the template, and connects the repository to the Service. It does each step that the GitHub API allows. It prints each other step with its reason ([Steps after the run](#steps-after-the-run)). The command help gives a summary. This page gives the rest.

## Onboard a new repository

1. Add an entry for the repository to `repositories.yaml` of the root of its owner in dan-petty/homelab, such as `tf/github/dan-petty` for a public repository or `tf/github/dan-petty-private` for a private one. The entry holds `release.client_id` for a repository with releases. After the merge, run `devops tf converge <root>`, which creates the repository ([settings of the OpenTofu root](#settings-of-the-opentofu-root)).

2. Push the first commit to `main`. The root creates an empty repository, and row 9 needs a commit on the default branch.

3. Store the release key once (step 2 of [Steps after the run](#steps-after-the-run)):

   ```sh
   devops config set github.release_app_private_key --from-file <key.pem>
   ```

4. From a clean checkout of `origin/main` of devops-cli, with your own gh login, run:

   ```sh
   devops repos onboard <owner>/<name> --confirm
   ```

   Add `--scope <scope>` once for each Conventional Commit scope of the repository.

5. Do the steps that the output lists at its end, as [Steps after the run](#steps-after-the-run) gives them.

Run the command again at any time. On an onboarded repository it sends no write and exits 0. After a failure, a new run goes on from the live state. Run `devops repos onboard <owner>/<name>` first to see the plan: it reads and writes nothing.

## Modes

- `--plan` (the default) reads only: GET requests to the API, and the clone of the template by `copier`. It exits 1 when a row has a change to make, a failure or a read that failed. With `--all --exit-zero`, such a row does not change the exit code. A change to make is a verdict: the command metrics record the status `verdict`. A failure or a read that failed records `error` (#10632).
- `--dry-run` sends no request and starts no program. It lists the reads of each row and each write route with its owner.
- `--confirm` writes each difference. It exits 1 when a row has a failure or a read that failed.
- `devops repos onboard --all --plan` checks each repository of `service.repos`: the drift check that the [nightly Job](#the-nightly-job) runs. After the reports it prints one line for each repository with its state: `drift`, `not readable` or `clean`. `--all` refuses `--confirm`.
- `--only <row>,...` runs only the rows that it names, such as `--only 3,4,8`. It refuses 1, 2 and 5, the numbers of the settings that an OpenTofu root holds, with exit status 2.

## Settings of the OpenTofu root

The root of a repository holds each setting that the GitHub provider of OpenTofu can hold ([ADR 0041](../adr/0041-opentofu-holds-the-repository-settings.md)). The module [`github-repository`](https://github.com/dan-petty/infra/tree/main/tf/modules/github-repository) of dan-petty/infra gives their defaults:

- the repository, its merge settings, its features and secret scanning
- the vulnerability alerts and the permissions of the job token
- the ruleset `main` with its required checks
- the environment `release` with its branch policy `main` and its variable `RELEASE_APP_CLIENT_ID`

To change one, change the entry of the repository in `repositories.yaml` of the root, merge the pull request, and run `devops tf converge <root>`. The CronWorkflow `github-settings-drift` compares the live settings with each root in `tf.stacks` each night (#5328).

The command writes only the settings that no provider resource holds. Each of these calls goes when a release of the provider holds the setting:

| Setting | Row | Upstream item |
| --- | --- | --- |
| Private vulnerability reporting | 3 | [#2399](https://github.com/integrations/terraform-provider-github/issues/2399) |
| Immutable releases | 3 | [#2746](https://github.com/integrations/terraform-provider-github/issues/2746) |
| CodeQL default setup | 3 | [pull request #3315](https://github.com/integrations/terraform-provider-github/pull/3315) |
| Code Quality setup | 4 | [#2877](https://github.com/integrations/terraform-provider-github/issues/2877) |
| Ruleset `quality` with the rule `code_quality` | 10 | [#3664](https://github.com/integrations/terraform-provider-github/issues/3664) |

The state of a root holds no secret value, so row 6 seals the release key.

## The template

The command renders the [Copier](https://copier.readthedocs.io/) template of `github.template_repository` (default dan-petty/github-workflows). It renders the template at the template ref: `--template-ref`, else `_commit` of `.copier-answers.yml` of the repository, else the latest release tag of the template repository, which it reads at run time. It runs the `copier` program and does not import the Copier library, because the library needs `jinja2-ansible-filters`, which is GPL3. The runner image gets the program from the devtools image. The Service image installs it from the hashed requirements of `python/copier.txt` (#7785). On another host, install it with `uv tool install copier`. Without it, rows 6, 9 and 11, which read the render, are `not readable`, and step 10 below gives the install. The rendered files and the agent files of `devops ai agents --template` are the source of the template pull request, which holds only [the files that the repository lacks](#files-that-the-repository-owns).

A repository whose `.copier-answers.yml` names another template source in `_src_path` has a `_commit` of that source. When the template repository does not have that tag, the rows that read the render are `not readable`. The repository then takes the template one time from the template repository with `copier recopy` (dan-petty/infra#217).

The flags `--scope`, `--release-flow/--no-release-flow` and `--release-type` give the answers of the render only before `.copier-answers.yml` exists. After the first render, the file holds the answers, and the command refuses a flag that gives another value, with exit status 2. Change an answer with `copier update --data <question>=<answer>`. Renovate's copier manager proposes each new tag of the template.

## Files that the repository owns

Row 9 writes a template file only when the repository lacks it, at first onboarding (#8334). It also skips a file that a merged commit removed from the default branch: the repository removed it on purpose, and the template pull request must not undo that (#9161). The row reads `GET /repos/<repo>/commits?sha=<default head>&path=<path>&per_page=1` for each file that the default branch lacks. A commit in the answer is the commit that removed the file, so the row adds no file and the output lists it under `Kept as the repository holds them` with the commit. A file that no commit ever held is added. An open template pull request that holds a removed file loses it with the next commit of the branch. A repository that holds a file keeps its text, also when it differs from the render, such as its own `AGENTS.md`, `.github/CODEOWNERS` or `openspec/config.yaml`. The output lists such a file under `Kept as the repository holds them`. A link, a folder or a file that reads as no text at the path of a template file counts as held: only a 404 makes the path missing. A repository that lacks no file gets no pull request and no write. When an older open template pull request changes no file after row 9 checks or repairs it, row 9 closes that pull request and row 11 does not merge it (#7888).

Row 9 does not update a file that it finds. The render is at `_commit` of `.copier-answers.yml`, so a file that equals the render holds no change to write, and a file that differs holds a local change of the repository, which an overwrite would destroy. Renovate brings each new tag of the template with `copier update`, a 3-way merge. It keeps the local text of a file that the template does not change. When the template changes the same lines as a local change, the Renovate pull request holds inline conflict markers in that file, and an agent or a person resolves them there. Issue #8334 leaves each update to Renovate.

## The template repository

`github.template_repository` is the source of the template files, not a render of them: its own workflows are the reusable workflows that the rendered files call. So rows 9 and 11 of that repository are `skipped`: they write no file, open no pull request, mark none ready and merge none. A skipped row is no drift. The command knows the repository also under another name. It compares the name that you give and the name in the answer of GitHub with the setting. When both differ, it reads the present name of the configured repository with `GET /repos/<template>`, which GitHub answers after a rename or an owner move. Rows 9 and 11 are `not readable` while that read fails. The other rows run as for each repository.

## A leaf repository

A leaf repository takes no template file, such as the Layer 0 repository of [ADR 0063](../adr/0063-five-repositories-form-a-strict-dependency-dag.md). `github.leaf_repositories` names each such repository as `owner/name`. The list is empty by default. The command and the Service read it from their configuration. A deployment of the Service sets it in the ConfigMap `devops-cli-config-overrides`:

```yaml
github:
  leaf_repositories:
    - <owner>/<name>
```

For a repository of the list:

- Rows 9 and 11 are `skipped` and the output gives the reason. They write no file, open no pull request, mark none ready and merge none. The command knows the repository also under another name, as it knows [the template repository](#the-template-repository).
- The other rows run as for each repository.

A run does not close a template pull request that was open before the repository was in the list. Close that pull request one time.

## Rows

Each row reads the live state with GET, compares it with its own value, and writes only the differences. The numbers 1, 2 and 5 are free: they were the rows of the settings that the OpenTofu root holds. Each write goes through one route of `src/devops_cli/github/onboard/routes.py`, which names its owner.

| Row | Name | What it does |
| --- | --- | --- |
| 0 | Preflight | The token must hold the scopes `repo` and `workflow`. A 403 of the rulesets of a private repository is the limit of the Free plan (D2). The row fails on a secret `SERVICE_APP_*` of the repository (#6771). With `--confirm`, a failed row 0 stops the run before its first write. For a repository that does not exist, the row is `failed`, it gives agent step 1 below, and each other row is `skipped`. |
| 3 | Security | Turns on the private vulnerability reporting, the immutable releases and the CodeQL default setup with the query suite `default`. A setting that the plan or visibility does not have (403 or 404) is left out, and the reason names it. A rate limit makes the row `not readable`. |
| 4 | Code Quality | `not available` when GitHub answers 404, as on a plan with no Code Quality; else `state: configured`. |
| 6 | Release secret | With the release flow (the answer `release_flow`): `RELEASE_APP_PRIVATE_KEY` of the environment `release`, sealed by the code of `devops gh secret sync --env`. The row seals or rotates the key only when `release` has custom branch policies and one policy, `main` of type `branch`: GitHub creates an environment with no protection when a workflow first names it. Else, and when `release` does not exist, the row is `person`, writes nothing and gives agent step 11 below. The value comes from `--release-key-file` or the credential `github.release_app_private_key`. The row checks the secret by name, and writes it when it is missing or with `--rotate-release-key`. Before a confirmed write, it checks the key: it signs a JWT with the key and the variable `RELEASE_APP_CLIENT_ID` of the environment, `GET /app` must answer with the same client ID, and the App must be installed on the repository. A missing variable or a failed check gives `failed`, names the cause and writes nothing. After the seal, the row sets the variable `RELEASE_APP_KEY_FINGERPRINT` to `SHA256:` and the value that GitHub shows for the key on the page of the App. No output, log, plan or error holds the value. |
| 7 | App check | `GET /repos/<repo>/installation` with the JWT of each App whose ID and key the configuration holds (`service.github_app`, `renovate`). The row sends no write: each App of the account holds all of its repositories. |
| 8 | Labels | Creates each workflow label of the package and each label of `.github/labels.yml` that GitHub lacks. A file label that differs gets its values from the workflow Labels of the template; row 8 leaves it as is and lists it. |
| 9 | Template pull request | Writes each rendered template file that the repository lacks, and that no merged commit removed (#9161), to `ci/repository-template`, in one commit, and opens the draft pull request `ci: add the files of the repository template`. A file that the repository holds keeps its text, also when it differs from the render ([files that the repository owns](#files-that-the-repository-owns), #8334). The branch is always the default head plus one commit: the commit takes the default head as its parent, and a branch that is older moves to it. A run sends no write while the files of the open pull request are the files that the repository lacks, so a commit on the default branch alone gives no new commit. A file that an older run left in the pull request and that the repository holds, or that the template no longer renders, leaves the branch with the next commit. The row is `skipped` for [the template repository](#the-template-repository) and for [a leaf repository](#a-leaf-repository). When the branch of an open pull request needs a repair and the default branch needs no file of it, the commit takes the tree of the default branch, with no tree write, and row 9 closes the pull request with `PATCH /repos/<repo>/pulls/<number>` (`{"state": "closed"}`), as it also does when an open template pull request already changes no file (#7888). The row waits for the check runs of the head, at most 15 minutes. A failed check fails the row. A wait that ends first leaves the row `waiting`, and the next run goes on. |
| 10 | Quality ruleset | Creates the ruleset `quality` for the default branch, with no bypass actor and the one rule `code_quality` of severity `errors`, when the repository has none. The row never writes an existing `quality`, so the owner can change a threshold on GitHub, and it sends no write to `main`. When `main` still holds `code_quality` or `code_coverage`, the row is `person`, writes nothing and gives agent step 12 below, because `devops tf converge` makes `quality` from these rules. The row is `not available` when GitHub answers 404 for the Code Quality setup, as in row 4 (#10423), and `not readable` when the read of the rulesets failed. |
| 11 | Ready | `skipped` for [the template repository](#the-template-repository) and for [a leaf repository](#a-leaf-repository). Else it marks the template pull request ready and turns on auto-merge with the squash method and the head that the checks ran on. When GitHub has nothing to wait for, it merges the pull request at once, as `gh pr merge --auto` does (D3). When a commit reached the branch after the checks, the row is `waiting` and writes nothing, and the next run checks the new head. When the default branch needs no file of the pull request that row 9 repairs, row 9 closes the pull request and row 11 is `skipped`: a merge would only add an empty commit. |
| 12 | Webhook | Checks `GET /app/hook/config` and `GET /app` with the Service App JWT when `service.webhook_url` differs from its default (#4417, #7274). Returns `present` when the App webhook URL matches `service.webhook_url`, uses `content_type == "json"`, has a secret set, and subscribes to every event of `CONST_ROADMAP_WEBHOOK_EVENTS`; otherwise returns `person` (naming any missing events and the `Permissions & events` page of the App settings, with no secret value) or `not readable` if GitHub cannot be read, without sending writes. |
| 13 | Service | Reads `service.repos` and the `devops-cli-config-overrides` ConfigMap in the Kustomize-rendered environment tree (`--k8s-dir`, project profile, or `infra.repos`, #7874). Returns `present` only when both lists hold the repository. When local `service.repos` holds the repository but the rendered ConfigMap lacks it, returns `pending` on `--plan` or `person` (`devops-cli-config-overrides`) on `--confirm` with no deploy; when no rendered ConfigMap can be read, returns `person` (`infra.repos`, `--k8s-dir`). With `--confirm` on a new repository (D4): adds the repository to `service.repos`, then runs `devops k8s push-secrets --only devops/devops-cli --rotate` and `devops k8s deploy-stack --stack devops`, unless `--no-deploy`. It does this only from a clean checkout of `origin/main` of devops-cli. Unless `--no-deploy`, it also needs the environment tree with its Argo CD Applications and `cluster-secrets.toml`, in a checkout that is clean at its `origin/main`, and both commands get it with `--k8s-dir`. Else the row is `refused` with the reason, and the other rows run. |
| 14 | Cluster | With `--service`: the step of the services entry of the repository in the environment repository. |
| 15 | RAG | The `indexed`, `rag visibility` and `rag schedule` reads of the Qdrant points of the repository (#3771). With `--confirm`, an index that is not current gets the ingestion pass of the repository alone, when `service.repos` holds it. The row does not change the exit code. |
| 16 | OpenSpec | The planning setup that the stage job reads: `openspec/config.yaml` with `schema: spec-driven`, and the folder `openspec/specs/` (#3770). The row reads the file with `GET /repos/<repo>/contents/openspec/config.yaml` and the folder with `GET /repos/<repo>/contents/openspec/specs`, at the default branch and at the head of the open template pull request. It writes nothing: row 9 adds both files. |

A repository has the release flow when the answer `release_flow` is true. A private repository on the GitHub Free plan gets no release flow (D2), also with `--release-flow`: no release workflow, no `release` environment, no key and never a repository secret, and no ruleset, because GitHub answers 403. The rows 6 and 10 are `skipped`.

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

1. **Only when row 0 reports that GitHub has no repository of this name:** an agent adds an entry to `repositories.yaml` of the OpenTofu root of the owner in dan-petty/homelab, such as `tf/github/dan-petty` or `tf/github/dan-petty-private`, in 1 pull request, and applies the root with `devops tf converge <root>`. A second agent compares the saved plan with the entry ([agent steps](../../SECURITY.md#agent-steps)). Then push the first commit and run the command again, with your own login.
2. **Once for each repository, a person:** make one key for the repository on the page of the App, so a leak in one repository needs a new key in that repository only. Store the release key with `devops config set`. GitHub shows the private key only on the page of the App, to a person who logs in. It never gives a secret value back ([Actions secrets](https://docs.github.com/en/rest/actions/secrets)). After a new key, an agent runs `devops repos onboard <repo> --confirm --only 6 --rotate-release-key` for each repository of the release flow. The command prints 0 characters of the key. A second agent checks that row 6 is `present` and that the next release run passes, and comments once. On a failure, the first agent stops and comments the evidence. The person revokes the old key only after a pass. The variable `RELEASE_APP_KEY_FINGERPRINT` of each repository shows which key on the page of the App it holds.
3. **A private repository on the Free plan:** make it public or move the account to a paid plan to give it a release flow. GitHub gives environments on the Free plan to public repositories only ([environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)).
4. **With `--service`:** an agent adds the services entry of the repository to the environment repository in 1 pull request. The rules of that repository name who merges it. In dan-petty/homelab, a second agent vets the pull request against its required checks and merges it. On a failed check, it comments the evidence and does not merge.
5. **Only when row 7 finds an App that does not hold the repository:** add the repository to the installation in Settings > Applications ([install a GitHub App](https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party)).
6. **Only when row 12 reports that `service.webhook_url` holds its default:** an agent opens 1 pull request. It sets the public URL of the Service webhook route in the Service overrides of the environment repository. For a run of a workstation, the agent gives the URL as `DEVOPS_CLI_SERVICE_WEBHOOK_URL=<url>`, because an agent never changes `config.yaml` (AGENTS.md rule 12). A second agent checks that row 12 of the next run does not report the default, and comments once. On a failure, the first agent stops and comments the evidence, with at most 1 more pull request. The row reads and writes no hook while the setting holds its default, so a plan of a workstation that holds no cluster values is safe (#7308).
7. **Only when row 12 names missing App webhook events:** subscribe the GitHub App to each listed event on the **Permissions & events** page of the App settings (#7274).
8. **Only when row 13 is refused or with `--no-deploy`:** run push-secrets and deploy-stack from a clean checkout of `origin/main` of devops-cli, with an environment tree whose checkout is clean at its `origin/main`: set `infra.repos`, or give `--k8s-dir <homelab-checkout>/k8s` ([cluster](../CLUSTER.md)).
9. **Only when row 0 names a missing scope:** run `gh auth refresh -s <scope>` ([scopes](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps)).
10. **Only when the `copier` program is not on PATH:** an agent installs it with `uv tool install copier` ([Copier installation](https://copier.readthedocs.io/en/stable/#installation)), with at most 2 tries, and checks that `copier --version` exits 0. The Service image and the runner image hold copier, so for a pod of the cluster, the agent files 1 bug with the image tag. A second agent checks that the next run has no row `not readable` for copier, and comments once. On a failure, the first agent stops and comments the evidence.
11. **Only when row 6 reports that the environment `release` does not exist or does not limit deployment to `main`:** an agent adds `release.client_id` to the entry of the repository in the OpenTofu root that holds its settings, in 1 pull request, and applies the root with `devops tf converge <root>`. A second agent compares the saved plan with the entry. A person applies a change that the command refuses ([agent steps](../../SECURITY.md#agent-steps)). Then run `devops repos onboard <owner>/<name> --confirm --only 6`.
12. **Only when row 10 reports that the ruleset `main` still holds a rule of `quality`:** an agent runs `devops tf converge <root>` for the root of the repository, which moves the rule. A second agent compares the saved plan with the entry.

## The nightly Job

CronJob `repos-drift` (`k8s/devops/cronjob-repos-drift.yaml`, #6783) runs the drift check each night at 03:41 UTC in the runner image ([cluster](../CLUSTER.md#repository-drift)). It runs `devops repos onboard --all --plan --only 0,3,4,6,7,8,9,10,11 --exit-zero`, with the rows that its token can read. The CronWorkflow `github-settings-drift` checks the settings of the OpenTofu roots (#5328).

- Row 12 stays out: the CronJob checks each repository, and the Service round checks the account-wide App webhook config and events.
- Row 13 stays out: with `--all`, `service.repos` holds each repository, so the row reads no live state.
- Rows 14 and 15 stay out: row 14 runs only with `--service`, and row 15 informs only and needs a Qdrant key.
- Row 16 stays out until the `--only` list of the CronJob manifest names it. Its reads need only Contents read, which the token holds, and the manifest names no row above 11 today.

The pod acts as the GitHub App of the Service, and `service.github_app.drift_check` makes its installation token ask for `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only: read on Actions, Actions variables (Variables), Checks, Environments, Issues, Metadata, Pull requests and Secrets, and read and write on Administration and Contents. GitHub gives the Code Quality setup of row 4 only with Administration write (#6888). The drift Job of the OpenTofu roots asks for the same set, and it needs Contents write for the merge settings. The pod holds the key of the App, which can mint a write token anyway. A plan sends GET requests only: the writer of the command sends no write without `--confirm`, and `--all` refuses `--confirm`. An installation token has no OAuth scopes, and GitHub refuses it `GET /user`, so row 0 sends no such request and notes that the token reports no OAuth scopes.

`--all --plan` sets the gauge `devops_cli_repos_drift_rows` of each repository, with the label `state`:

- `drift`: the rows that are `pending`, `failed`, `waiting`, `missing` or `invalid`, the rows off the baseline.
- `not_readable`: the rows that are `not readable`. Such a row is its own state: it is no drift, and the repository is not clean.

Each run sets both values, zero included, and a row that informs only does not count. The alerts `RepositorySettingsDrift`, `RepositorySettingsUnreadable` and `RepositoryDriftCheckStopped` read the gauge ([alerting](../../k8s/README.md#alerting)). The gauge is the report: with `--exit-zero`, a drift row or a not readable row does not fail the Job. A `Failed` Job is a run that stopped with an error (#10364).

The rows that read the render (6, 9 and 11) need the program `copier`. The runner image gets it from the devtools image (dan-petty/devtools pull request 43). Without it, these rows are `not readable` with step 10, which installs copier, and `RepositorySettingsUnreadable` fires for each repository.

The Job leaves out row 12, so it does not check the hook of the Service.

## The round of the Service

In each round, the `onboard` row of the Service reads rows 3, 4, 6 to 10, 12 and 16 of each repository of `service.repos`. It writes only rows 8 and 9, and it keeps one onboarding issue (#4664). A row that is `not readable` stops the writes of the round.

The round does not read row 15 and sends no request to Qdrant (#9277). The row needs a Qdrant key, and the Service does not hold one (#6518). The alert `RagIngestBehind` reports a repository whose last successful ingest is late ([alerting](../../k8s/README.md#alerting)). Run `devops repos onboard <owner>/<name>` with the key to read row 15.

When no row is actionable and no person step stays, the round closes the marker-identified issue as completed, and it posts one comment before the close (#8233). A round whose repository holds no open marked issue sends no write. A repository whose rows drift again after a close gets a new issue.

As the App, each token of the round asks for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: the set of the drift check, and Issues, Pull requests and Workflows write (#7785). GitHub gives the Code Quality setup of row 4 only to Administration write. It gives the environment of row 6 only to Environments read and Secrets read. Without them, GitHub answers 403, and the row is `not readable`. The tokens of the other rows of the Service keep their own set. The Service image holds the program `copier` for the rows that read the render.

## A missing dependency that a job finds

A Service row can find a project-management dependency that the repository lacks. The stage job reads `openspec/config.yaml` at the default branch in each round (`uses_openspec`). With no file, it writes no plan for an item of the repository, and each item gets a reason that names the file. The stage row also names the file in its outcome (`JobOutcome.missing`), which the later rows of the round read. A later row can start the onboarding of the repository from this record (#4664). The template adds `openspec/config.yaml`, so the hold ends when the template pull request merges. Row 16 of the onboarding reports the setup, and it reads `missing` until the file reaches the default branch.
