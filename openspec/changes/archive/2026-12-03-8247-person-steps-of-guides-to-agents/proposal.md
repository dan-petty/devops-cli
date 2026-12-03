# Proposal: #8247

## Why

On 2026-12-03 the owner decided that an agent does each project step that a command can do, with a limit and a review. #8243 wrote the rule in `SECURITY.md`, section "Agent Steps". The guides under `docs/`, `k8s/README.md` and the live decision records still gave such steps to a person: a Secret push of generated values, the delete of an old volume and of unused CRDs after a move, the actions on a stopped item, a split, a dependency cycle, a duplicate, an SLO objective, an RTO, a required check and a node setting.

## What Changes

- Each such sentence names the agent, the command, a number or a limit, and the review of "Agent Steps". The sentence links that section, so the review and the retry limit have one source.
- A sentence keeps a person for a merge outside homelab, a secret value that an agent would see, a login of a person at a provider, work on hardware, a risk acceptance and an edit of `config.yaml`. Each such sentence gives the reason.
- The accepted records ADR 0013, 0026, 0035 and 0038, and the proposed records ADR 0041 and 0046, get one Status History line each. No body of a record changes.
- No code, prompt, command text or spec changes. The texts that the commands print, and their specs, change in #8248. So `skip_specs` is true.

## Capabilities

None. The change alters no behavior that a consumer observes.

## Impact

Agents that read the guides do the steps with the commands and the reviews of "Agent Steps". No gate of the code changes.

## Feasibility

- `devops k8s push-secrets --plan` prints the state of each key and never a value (`src/devops_cli/k8s/secret_push.py`, `EntryState`). A push stops on `differs`, `missing` and `invalid` (`BLOCKING_STATES`).
- `devops config set <key> --generate --rotate` prints the kind and the length of the value only. The keys with a generator of the product table are `mcp.token`, `qdrant.api_key`, `qdrant.read_only_api_key` and `runs.index_password`.
- `searxng_metrics_password` has no generator in `cluster-secrets.toml` of dan-petty/homelab, so a person types it.
- `devops roadmap consolidate` has `--apply` and `--decline` (#3743 is closed).
- `repositories.yaml` of `tf/github/dan-petty` in dan-petty/infra holds the required checks of `devops-cli`, so a required check is a setting as code.

## Existing Tool Considered

No tool applies: the change is the text of the guides.
