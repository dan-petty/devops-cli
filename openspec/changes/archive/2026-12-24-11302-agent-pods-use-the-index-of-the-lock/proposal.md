# Proposal: #11302

## Why

Since the release with #9090, `uv sync` fails in each fix-checks pod and each fix-conflict pod of the Service. The runner CronJob gives `uv` the address of an in-cluster package index (devpi), and that index gives no package.

The hooks of the repository run their tools with `uv run --no-sync`. With no environment they fail on correct work, and the agent gets a repair request for a fault that it did not make. The first run of the `pre-commit` stage passed in 12 of 12 pods before 2026-12-22T04:33Z, and it failed in 8 of 11 pods after it. In #11292 the first agent then changed `.pre-commit-config.yaml`, which was not part of its item.

## What Changes

- The runner CronJob sets no package index, so `uv` reads the index that `uv.lock` names.
- The setting `roadmap.implement.python_index_url` goes, with its variable, its entry in the admission policy and the code in `environment()` that made `UV_INDEX_URL` and `UV_INSECURE_HOST` from it.
- The NetworkPolicies `devops-cli-runner-devpi-egress` and `roadmap-implement-devpi-egress` go, because no pod uses the in-cluster index.

## Capabilities

- Modified: `roadmap-implement-job/agent` (the environment of the agent names no package index).

## Impact

Each pod that starts from the runner CronJob installs from the public index again, as before #9090. The perimeter policy already admits public HTTPS. A deployment that sets `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` must remove it, because nothing reads it. The devpi service of the homelab repository then has no client.

## Feasibility

**Premise verdict:** holds

Two pods with the runner image and the labels of the Service ran on 2026-12-24:

| Test | Result |
| --- | --- |
| `uv sync` with the setting, component `roadmap-fix-checks` | exit 2 after 5 s: connection refused, because no NetworkPolicy admits this component |
| `uv sync` with the setting, component `roadmap-implement` | exit 1 after 40 s: "anthropic was not found in the package registry". The index has no project list, because its read of the public list stops after 5 s |
| `make install` with no index setting and an empty cache | exit 0 after 13 s |
| `uv sync` with a private copy of the index and a time limit of 60 s | exit 0 after 131 s, and `uv.lock` then holds the address of that index in 2,034 lines |

The last row shows why the index does not go back with a longer time limit. `uv` treats another index as a change of the lock, so it resolves each package again and writes the address of the index into `uv.lock`. The agent can then commit it. The reason for the index was a first install in less than 30 s (#4616), and the direct install takes 13 s.

## Existing Tool Considered

`uv` with its default behavior covers the need. The change only removes code and manifests.
