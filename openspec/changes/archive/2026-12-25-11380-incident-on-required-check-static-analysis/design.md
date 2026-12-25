# Design

## Context

- The job `static` of `.github/workflows/ci.yml` is the required check `Static Analysis`. It runs each hook of the stage `manual` with `make lint`.
- The hook `kubeconform` builds `k8s/devops` and checks 145 resources of 20 kinds. kubeconform asks each `-schema-location` in order, and goes to the next one after an answer 404.
- Four workers run at the same time. They ask for a kind at the same moment, so a run sends more than one request for a kind.

## Decisions

- **Keep the schemas on the disk.** `-cache` writes each downloaded schema to a folder. The hook uses `${XDG_CACHE_HOME:-$HOME/.cache}/kubeconform`, beside the folder of pre-commit.
- **Restore the folder in `Static Analysis` only.** The job gives `tooling-cache-paths` the default folders of the action and the new one. The key of the cache holds the hash of `.pre-commit-config.yaml`, and `restore-keys` gives the newest older cache when the hash changes. So a new kind costs its own download only.
- **One location template in place of two locations.** With two locations, each CRD resource asks the Kubernetes schemas first and gets 404. kubeconform keeps no answer 404, so these requests stay with a filled cache. The template picks the location by `.Group` (`v1` is the group of a core kind).
- **Name the built-in groups.** A built-in group that the list does not name goes to the CRD catalog, gets 404 and fails the hook with "could not find schema". The check stays closed, and the comment of the hook says what to do.
- **`require_serial: true` on `ast-grep-scan`.** pre-commit then gives all files to one process. ast-grep reads files in parallel by itself.
- **Keep `timeout 10` on `ast-grep-scan`.** `tests/invariants/test_workflow_contracts.py` holds the sum of the limits of the stage `pre-push` below the 120 s limit of the agent shell.

## Rejected alternatives

- **Run the job again when it fails.** Rejected: it hides the fault, and each run costs 2 minutes.
- **`-ignore-missing-schemas`.** Rejected: a kind with no schema then passes.
- **Commit the schemas.** Rejected: 8.4 MB of generated files that a person must update.
- **Put the schemas in the devtools image.** Rejected: the CRD schemas follow the manifests of this repository, so each new kind needs a release of the image first.
- **More attempts of kubeconform.** Rejected: version 0.8.0 has no option for it.
- **A longer guard for `ast-grep-scan`.** Rejected: the invariant test of the push limits fails, and the 16 processes still wait for 2 CPUs.

## Risks / Trade-offs

- The Kubernetes schemas come from the branch `master`, so a cached schema can be older than the branch. A change of the hook file, `uv.lock` or `pyproject.toml` does not remove it. kubeconform then checks against an older schema of the same version `v1`, which gets only new optional fields.
- An empty cache during a fault of the host still fails the check. This occurs only for the first run and for a new kind.

## Open Questions

None.
