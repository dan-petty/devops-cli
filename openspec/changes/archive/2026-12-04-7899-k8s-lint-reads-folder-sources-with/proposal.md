# Proposal

## Why

`devops k8s lint` gives the destination namespace of an Application to a chart render and to a Kustomize build of a path source only, so a folder path source keeps the namespaces that its objects name and a chart pod in the destination namespace reports `non-existent-service-account` or `non-isolated-pod` for a tree that passed before (#7899).

## What Changes

- `src/devops_cli/k8s/image_pins.py` gives each built-in namespaced object of a path folder with no kustomization the destination namespace of its Application. It runs the `set-namespace` function of the KRM function catalog as a container image, through the KRM function interface: a `ResourceList` on standard input and on standard output.
- `tests/k8s/test_image_pins.py` asserts the container command, the function config and the items that the lint sends, and the render that the lint writes from the answer of the process double. A destination with no namespace makes no call.
- `src/devops_cli/commands/k8s/security_audit.py` states the folder case in the help of `devops k8s lint`.
- `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md` and `docs/MCP_TOOLS.md` hold the help of `devops k8s lint` that `uv run devops docs generate` writes after the help edit, because the same docstring is the description of the MCP tool `k8s_lint`.
- `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` holds the new description of the MCP tool `k8s_lint`.
- The change edits no workflow and installs no program. The plan of #8097 named a `kpt` binary in the `Static Analysis` job and cases in `tests/gate/`. #8127 removed `tests/gate/` and the step `Static Analysis Quality Gate`, and the owner rule of 2026-12-02 bars a package install in a workflow, so the amended plan drops both.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-lint`: A folder path source sends only its unnamed manifests to the namespace function, No destination namespace makes no function call, The namespace function runs pinned, isolated and checked, A path source render takes the destination namespace of its Application, The lint of the environment tree reads the build of each path source

## Impact

- Code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`
- Tests: `tests/k8s/test_image_pins.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`

## Feasibility

- The premise holds on `origin/main`. `src/devops_cli/k8s/image_pins.py` builds a path source with `build_manifest_path(folder)` and calls `_kustomize_stream` only when `destination is not None and is_kustomization(folder)`, so a folder with no kustomization keeps the namespaces that its objects name.
- `git grep -n -i kpt -- src .github docs k8s` finds no line, so the repository holds no `kpt` call and no `kpt` install. `which kpt` finds no program on the devcontainer, and `dan-petty/devtools` holds no issue and no pull request that names `kpt` (`devops gh issue list -R dan-petty/devtools -S kpt --state all` and the same for pull requests answer `[]`). `kptdev/kpt` publishes `kpt_linux_amd64` in release v1.0.1, and no maintained `setup-kpt` action exists (a repository search for `setup-kpt` finds none). So a `kpt` binary can reach the lint only through a new devtools release and a new digest of the devtools image, or through an install step that the owner rule of 2026-12-02 bars.
- `kpt fn eval` starts the function as a container and talks to it through the KRM function interface, so the lint can start the same image itself. This removes the `kpt` program and keeps the open tool. The image `ghcr.io/kptdev/krm-functions-catalog/set-namespace` pulls with `podman pull`, and its newest semver tag v0.4.7 (created 2026-11-02) has the digest `sha256:fb2bedbc08f3e16bcf17bbe6e31cd2a37b649da3383682f40f246f2432e3e0d8`, and the build pins that digest (the old `gcr.io/kpt-fn/set-namespace` answers 403). The license of the upstream repository is Apache-2.0.
- Verified by the run of task 1.1: the function sets `web` on a ServiceAccount with no namespace and on a Pod with `generateName`, leaves a ClusterRole with no namespace, sorts its answer by kind and name, and also rewrites an explicit namespace. The step therefore sends it only the documents that name no namespace, and maps the answer back by an index annotation.
- Failure classes of the namespace step: no container engine on `PATH`, a failed image pull, a rejected document, a result of severity `error` and a non-zero return code. Each ends in `ImagePinError` (`src/devops_cli/exceptions/k8s.py`) with the command and its error output, and a `PlannedProcessResult` of a dry run returns the stream unchanged.
- Programs: `src/devops_cli/roadmap/runner_tools.py` lists `docker` in `NOT_IN_RUNNER` because the runner Job pod cannot run a container engine. No source of the gate runs the folder lint in a Job, so the table needs no new row, and the test that compares the programs of the gate with both tables stays green.
- First check against the real system: `uv run devops k8s lint --k8s-dir <environment tree>` on a host with an engine, on a tree that holds a folder path source with a ServiceAccount, a NetworkPolicy and a ClusterRole.

## Existing Tool Considered

The `set-namespace` function of kpt-functions-catalog (Apache-2.0, maintained, <https://github.com/kptdev/krm-functions-catalog>) sets the namespace of the built-in namespaced kinds of a plain YAML folder, skips cluster-scoped kinds through the OpenAPI schema, and transforms each resource alone. The lint supplies the destination namespace of the Application. The plan runs the function image, not the `kpt` program, because no image of the project, no published action and no allowed workflow step gives the lint the `kpt` program. Cost of the other path, a `kpt` binary in the devtools image: a pull request and a release in `dan-petty/devtools`, a new digest in `.devcontainer/Dockerfile`, and still a container engine for `kpt fn eval`, at about 150,000 agent tokens and 2 days across two repositories. The image path costs one function of about 60 lines in this repository.

## Dependencies

None.
