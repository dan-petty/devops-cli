# Proposal: #7785

## Why

The `onboard` row of the Service files the same onboarding issue in nine repositories: #7785, and dan-petty/homelab#674, dan-petty/infra#259, dan-petty/danielpetty.com#133, dan-petty/devcontainer-features#36, dan-petty/devtools#126, dan-petty/dotfiles#27, dan-petty/dreamscaper#40, dan-petty/github-workflows#47. The nine issues have one cause in this repository, in two parts:

1. The Service image has no program `copier`. Rows 2, 3 and 5 to 10 read `not readable` with "The program copier is not on PATH" (`render_baseline` in `src/devops_cli/github/onboard/baseline.py`).
2. The token of the Service asks for Administration read only. GitHub refuses `GET /repos/<repo>/code-quality/setup` with HTTP 403 "Resource not accessible by integration", so row 4 is `not readable`. GitHub gives the environments of rows 5 and 6 only to Environments read and Secrets read, and the bypass actors of row 10 only to Administration write.

A row that is `not readable` stops the write pass of the round (`_needs_write_pass` in `src/devops_cli/github/onboard/service_onboard.py`), so the Service writes no label and opens no template pull request in any repository.

A third part is in the environment repository: `service.webhook_url` is not in the Service overrides, so row 12 reports its default. dan-petty/homelab#674 holds that change.

## What Changes

- A stage `copier` of the `Dockerfile` installs copier into a venv of its own on the Python of the Service image, from the hashed requirements of `python/copier.txt`. The Service and MCP server images link it on `PATH`. The smoke stage `service-smoke` runs `copier --version`. Renovate updates `python/copier.txt` with its `pip-compile` manager, as for the devtools image.
- `run_onboard_for_repo` runs in the phase scope `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: the set of the drift check, and Issues, Pull requests and Workflows write.
- The process keeps one installation token for each permission set. The lanes of the Service are threads, so with one kept token each change between the onboard lane and another lane minted a new token.
- The step of row 12 for a default `service.webhook_url` names the Service overrides and the variable `DEVOPS_CLI_SERVICE_WEBHOOK_URL`, and no `devops config set`, because an agent does the step and never changes `config.yaml`.
- `docs/repos/onboard.md` makes steps 2, 4, 6 and 10 agent steps with a limit and a review, after the owner direction of 2026-12-03. It adds the section on the round of the Service. `docs/CLUSTER.md` and the Status History of ADR 0015 name the new permission set.

The change alters the tokens that the Service asks for, the programs of the Service image and a message of `devops repos onboard`, so it carries spec deltas for `github-app-identity`, `container-image-layers` and `repos-onboard`.

## Capabilities

- `github-app-identity`: the token of the onboard round, and one kept token for each permission set.
- `container-image-layers`: copier in the Service image from hashed requirements.
- `repos-onboard`: the step of row 12 changes no config file.

## Impact

- The Service and MCP server images grow by the venv of copier and its 20 requirements, the same set that the devtools image holds.
- The token of the onboard round holds Administration write. The round sends the writes of rows 8 and 9 and of the onboarding issue only, and `RouteWriter` refuses each other write. The installation already grants the set: the nightly drift Job asks for it each night.
- After the merge and the deploy of the next release, the next round of the Service reads the nine repositories again. The change fits one pull request.

## Feasibility

- `grep -c copier Dockerfile` printed 0 on `origin/main` at 1056dfe6b. Stage `service-deps` copies gh, Node and OpenSpec only.
- The log of the drift Job `repos-drift-29937821` (runner image, drift set) has `4. Code Quality: not available (GitHub answers 404: the plan of the account has no Code Quality)` for each repository and `0 rows not readable` for each of the nine repositories. The body of each of the nine issues has `GitHub refused GET /repos/dan-petty/<repo>/code-quality/setup (HTTP 403): Resource not accessible by integration`. So the permission, not the plan, makes row 4 unreadable in the Service.
- `uv pip compile --universal --generate-hashes --python-version=3.14 copier.in` with `copier==9.19.1` gives the same 21 packages as `python/copier.txt` of dan-petty/devtools (no difference in names or versions). `copier --version` of the devtools image prints `copier 9.19.1`.
- The Service pod mounts writable `/tmp` and `/home/devops` (`k8s/devops/roadmap-service/deployment.yaml`), which the render needs.

## Existing Tool Considered

- copier (MIT) renders the template, as before. uv installs it with `uv pip sync --require-hashes` from the output of `uv pip compile`. The built-in `pip-compile` manager of Renovate updates the file. These are the tools and the layout of the devtools image.
- The phase scope is the existing `token_permissions_scope` of `src/devops_cli/core/process.py`.
- Build cost of the chosen change: about 200k tokens and 3 hours, with tests and documents. The cost of the runner Job option is in the design.
- Internal code that the change deletes: the single kept token of `core/process.py` (`_github_token`, `_github_token_expires_at`, `_github_token_permissions`).
