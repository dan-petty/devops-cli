---
status: superseded
date: 2026-10-28
decision-makers: [owner]
issue: 1647
supersedes: ["0002"]
superseded-by: ["0059"]
body-hash: 3fee621df723d91c0d17327732122aa2afcbbb0370e0d01fd94a130e0798958e
---

# Roadmap jobs act as a GitHub App on the personal account

ADR 0002 gave the roadmap jobs a machine account with a classic token, because only a classic token can reach a project board that a personal account owns. GitHub suspended that machine account on 2026-10-11 ([#1562](https://github.com/dan-petty/devops-cli/issues/1562)). Since then, no roadmap job can call GitHub without a person, and `deployment/roadmap-service` stays at `replicas: 0`.

On 2026-10-28 the owner decided that the repositories and the board stay on the personal account, and that no organization is made. The owner also said: "roadmap should perform all expected functionality even if project board is unavailable for the repository".

## Decision

- **The jobs act as a GitHub App.** The personal account owns the App `devops-cli-service` and installs it on its managed repositories. The roadmap jobs need these repository permissions: Issues read and write, Pull requests read and write, Contents read and write, Checks read, Actions read, Metadata read and Workflows write. The `metrics` row of the Service also needs Webhooks read and Administration read. The owner gave the App read and write on every repository permission, for planned repository-management work. It has no webhook and no user authorization.
- **The private key selects the App.** A process whose environment holds the App's private key, `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, acts as the App. Secret `devops/devops-cli` gives the key to the Service and to each cluster Job. A workstation keeps the key only in the OS keyring, for `devops k8s push-secrets`, so a workstation run keeps the gh login of its person. gh applies the same rule to `GH_TOKEN`: a token in the environment takes precedence over a stored login.
- **gidgethub mints the token.** gidgethub's `GitHubAPI` signs a JWT with the key, and the process exchanges it for an installation token at `POST /app/installations/<id>/access_tokens`. The request body asks for the roadmap jobs' permissions only, from `CONST_GITHUB_APP_TOKEN_PERMISSIONS`: `issues`, `pull_requests`, `contents` and `workflows` write, and `checks`, `actions` and `metadata` read. A request that names no repository, as the Service sends, also asks for `repository_hooks` and `administration` read, from `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`. `gidgethub.apps.get_installation_access_token` sends no body, so the process does not use it. An installation token expires one hour after GitHub makes it, and the process mints a new one when less than ten minutes are left. Each gh and git child gets the current token as `GH_TOKEN`. git gets it through `gh auth git-credential`.
- **The installation is the identity.** The quota ledger and the GitHub session are keyed by the installation, so each new token keeps them. The session reads the current token for each request.
- **The login is the bot's.** An installation token cannot read `GET /user`, so the login is `<slug>[bot]`, from `service.github_app.slug`. The job clone commits as that login, with the email `<id>+<login>@users.noreply.github.com`. The ID comes from `GET /users/<login>`. The roadmap's webhook consumer refuses a delivery whose sender is that login.
- **The settings.** `service.github_app.app_id`, `service.github_app.installation_id` and `service.github_app.slug` go into ConfigMap `devops-cli-config`. The private key is the managed credential `service.github_app.private_key`, which a person stores with `devops config set --from-file`. The settings `service.machine_account` and `k8s.github_account` are removed.

## Considered Options

- **Move the repositories and the board to an organization**: rejected by the owner. An App can reach a board only through the organization permission "Projects", but the move is hard to undo and changes the repository and image paths.
- **A new machine account with a classic token**: rejected. GitHub suspended the last one, and a classic token reaches every repository of its account.
- **A fine-grained personal access token**: rejected. It has no permission for the board of a personal account either, and it acts as a person, so the roadmap cannot tell its own writes from the person's.
- **Select the App from its settings alone**: rejected. A workstation holds the App's settings to render the ConfigMap, so it would act as the App instead of as its person.
- **Fall back to the App when gh has no login**: rejected. A workstation whose gh login expired would act as the bot and give no warning.

## Consequences

- An installation token cannot read or write the project board of a personal account, because GitHub gives Apps the "Projects" permission only for an organization. [ADR 0016](0016-labels-hold-the-roadmap-items-fields.md) moves the roadmap state to labels and milestones, so that the roadmap works without the board. `deployment/roadmap-service` stays at `replicas: 0` until a person moves the board's values to labels one time and pushes the App's key.
- The App's private key is in Secret `devops/devops-cli`. It reaches only the installed repositories, and each token that it mints expires after one hour. Each token is scoped to the roadmap jobs' permissions, whatever the App grants: a token that a bug, a prompt injection or a leak reaches cannot change repository settings, Actions secrets and variables or environments, which AGENTS.md leaves to a person. The token of the Service can read the configuration of each hook, its URL included but not its secret, and the deliveries of each hook. The token of a runner Job cannot. The token can change workflow files, so a bug, a prompt injection or a leak can push a workflow to a branch, and that workflow can run with the secrets of the repository before a person reviews it. The branch policy of an environment keeps the secrets of that environment from such a run. The key itself is not scoped: with read and write on every repository permission, a key that leaks can mint a token with all of them until it is rotated. A permission that no job uses can go from the App with no change to the code. If the installation does not grant one of the token's permissions, GitHub refuses the token with HTTP 422 and does not say which permission is missing, so the error names each permission that the token asks for. A process keeps one token for each gh and git child and each REST request, so each process asks for one set. A runner Job asks for the set of the roadmap jobs. The Service also asks for the set of its `metrics` row. A feature that needs one more permission adds it to one of the two sets with an amendment line here, as `workflows: write`, `repository_hooks: read` and `administration: read` did. An addition to the set of the roadmap jobs widens every token of every job. An installation that does not grant the new permission makes every token request that asks for it fail with HTTP 422, so a person confirms the grant on the installation page before such a change merges. The repository traffic endpoints need Administration (read) ([#4757](https://github.com/dan-petty/devops-cli/issues/4757)). With it, the token of the Service can read the settings of each repository, such as branch protection, rulesets and their rule suites, the Actions policy, self-hosted runners, deploy keys and pending invitations, but cannot change them. Administration read gives no Actions or Dependabot secret and no variable. When GitHub refuses the traffic of a repository, the `metrics` row logs one warning that names the permission and does not ask for that traffic again until the process restarts.
- The App's writes show as `devops-cli-service[bot]`, so a person can tell them from their own writes.
- The webhooks of each repository stay. The App's own webhook can replace them in a later item.

## Status History

ADR 0015 supersedes [ADR 0002](0002-roadmap-jobs-act-as-a-machine-account.md).

Amended on 2026-10-28 ([#2454](https://github.com/dan-petty/devops-cli/issues/2454)): the owner made the App as `devops-cli-service`, with read and write on every repository permission, for planned repository-management work.

Amended on 2026-10-28 ([#2473](https://github.com/dan-petty/devops-cli/issues/2473)): each installation token asks only for the permissions that the roadmap jobs use, whatever the App grants.

Amended on 2026-11-04 ([#3519](https://github.com/dan-petty/devops-cli/issues/3519)): the owner added `workflows: write` to each installation token, because GitHub refused each push of a job that changed a workflow file.

Amended on 2026-11-12 ([#5017](https://github.com/dan-petty/devops-cli/issues/5017)): each installation token also asks for `repository_hooks: read`, because the metrics row reads the deliveries of the hooks of each repository. The Cloudflare edge refused deliveries that the webhook route never saw, and only GitHub's record of each delivery shows such a refusal.

Amended on 2026-11-12 ([#4757](https://github.com/dan-petty/devops-cli/issues/4757)): each installation token asks also for `administration: read`, because the `metrics` row reads the repository traffic endpoints, and GitHub keeps traffic for 14 days only. The owner chose to keep the devops-cli traffic emitter on 2026-11-11, as no open tool can read traffic with an installation token.

Amended on 2026-11-12 ([#5058](https://github.com/dan-petty/devops-cli/issues/5058)): only a token that names no repository, as the Service mints, asks for `repository_hooks: read` and `administration: read`. Only the `metrics` row of the Service reads the hooks and the traffic. The token of a runner Job names one repository and asks for the permissions of the roadmap jobs only, so a step cannot read a hook URL, a delivery or the settings of the repository.

2026-11-12: Living detail moved to `CONST_GITHUB_APP_TOKEN_PERMISSIONS` in `src/devops_cli/config/constants.py` and to `openspec/specs/github-app-identity/spec.md`; `roadmap-service` runs 1 replica (#5225).

2026-11-23: Fact out of date: the nightly drift Job asks for a third set, `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, with environments and secrets read (#6783), and with contents and administration write, because GitHub gives the merge settings and the bypass actors of a ruleset only to these (#6888).

2026-11-25: Fact out of date: `prepare` asks read permissions plus `issues: write`, and `publish` adds `workflows: write` only for workflow plans (#6780).

2026-12-03: Fact out of date: the Service onboard round asks for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS` in a phase scope, with administration write, and each permission set keeps its own token (#7785).

2026-12-05: Fact out of date: `service.github_app.installation_ids` maps each repository owner login to its GitHub App installation ID (#5327).

2026-12-06: Superseded by ADR 0059.
