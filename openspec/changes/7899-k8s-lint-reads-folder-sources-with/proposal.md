# Proposal

## Why

`devops k8s lint` gives the destination namespace of an Application to a chart render and to a Kustomize build of a path source only, so a folder path source keeps the namespaces that its objects name and a chart pod in the destination namespace reports `non-existent-service-account` or `non-isolated-pod` for a tree that passed before (#7899).

## What Changes

- `src/devops_cli/k8s/image_pins.py` gives each built-in namespaced object of a path folder with no kustomization the destination namespace of its Application, with the pinned kpt `set-namespace` function.
- `tests/k8s/test_image_pins.py` asserts the `kpt fn eval` command, its function config and the documents that the lint sends, and that a destination with no namespace makes no call.
- `src/devops_cli/commands/k8s/security_audit.py` states the folder case in the help of `devops k8s lint`.
- `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md` and `docs/MCP_TOOLS.md` hold the help of `devops k8s lint` that `uv run devops docs generate` writes after the help edit, because the same docstring is the description of the MCP tool `k8s_lint`.
- `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` holds the new description of the MCP tool `k8s_lint`.
- `.github/workflows/ci.yml` installs the pinned kpt release binary in the Static Analysis job, before the quality gate step.
- `tests/gate/k8s_checks/destination_namespace.py` proves the folder namespace, the cluster-scoped kind, the duplicate ids and the NetworkPolicy with the real kpt in the `k8s` row.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gate-rows`: Static Analysis installs kpt for the k8s row
- `k8s-lint`: A cluster-scoped kind of a folder path source gets no namespace, A YAML document of a folder path source that is no manifest stays unchanged, A folder path source with duplicate ids and generateName, No destination namespace leaves a folder path source unchanged, A path source render takes the destination namespace of its Application, The lint of the environment tree reads the build of each path source

## Impact

- Code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/security_audit.py`, `.github/workflows/ci.yml`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`
- Tests: `tests/k8s/test_image_pins.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, `tests/gate/k8s_checks/destination_namespace.py`

## Feasibility

- Probe quote: "The path `tests/gate/k8s_checks/destination_namespace.py` is a file of the staging commit." The gate module that this change extends exists at the staged commit.
- `read_file src/devops_cli/k8s/image_pins.py 490 610` showed `src/devops_cli/k8s/image_pins.py:597:if destination is not None and is_kustomization(folder):`, so a path folder with no kustomization keeps the namespaces that its objects name. This confirms the premise of #7899.
- The same read showed `src/devops_cli/k8s/image_pins.py:596:rendered = build_manifest_path(folder)`, the join of the YAML files of a folder, and the symbol `src/devops_cli/k8s/image_pins.py:def _destination_namespace`, the read of the destination namespace.
- The same read showed `src/devops_cli/k8s/image_pins.py:529:return str(destination.get("namespace") or "") or None`, the read of the destination namespace, and `src/devops_cli/k8s/image_pins.py:505:raise ImagePinError(`, the raise of the error that the new step ends in.
- `read_file src/devops_cli/exceptions/k8s.py 20 60` showed `src/devops_cli/exceptions/k8s.py:43:class ImagePinError(KubernetesError):` and `src/devops_cli/exceptions/k8s.py:47:error_code = "K8S_IMAGE_PIN_ERROR"`, the error type of that raise and its code.
- `search_code text=class PlannedProcessResult path=src/devops_cli/core/process.py` showed `src/devops_cli/core/process.py:636:class PlannedProcessResult(subprocess.CompletedProcess[str], PlannedRequest):`, the dry-run result of a subprocess call.
- The same read showed the symbols `src/devops_cli/k8s/image_pins.py:def _render_chart` and `src/devops_cli/k8s/image_pins.py:def _kustomize_stream`, whose pattern of one subprocess call, one return-code check and one typed error the namespace step follows.
- `read_file src/devops_cli/k8s/template.py 130 180` showed `src/devops_cli/k8s/template.py:147:def is_kustomization(folder: Path) -> bool:` and `src/devops_cli/k8s/template.py:168:return _build_yaml_dir(target)`, the two branches that the new step follows for a folder.
- `search_code text=set-namespace path=src` and `search_code text=_KPT_BIN path=src` each answered `No match.`, so the repository holds no namespace step and no kpt binary constant, and the plan adds both.
- `read_file src/devops_cli/commands/k8s/security_audit.py 108 175` showed `src/devops_cli/commands/k8s/security_audit.py:125:chart render and in a Kustomize build of a path source, a namespaced object that names no`, the sentence that the help edit changes.
- `search_code text=chart render and in a Kustomize build` showed the same sentence in `docs/CLI_REFERENCE.md:124:chart render and in a Kustomize build of a path source, a namespaced object that names no`, in `docs/commands/k8s.md:482:chart render and in a Kustomize build of a path source, a namespaced object that names no` and in `docs/MCP_TOOLS.md:1418:chart render and in a Kustomize build of a path source, a namespaced object that names no`.
- `read_file src/devops_cli/docs/generator.py 55 75` showed `src/devops_cli/docs/generator.py:66:"MCP_TOOLS.md": "src/devops_cli/ai/mcp/server.py",`, so the generator writes `docs/MCP_TOOLS.md` from the MCP server.
- `read_file src/devops_cli/config/constants.py 495 525` showed `src/devops_cli/config/constants.py:509:"docs/MCP_TOOLS.md",` in the tuple of the generated class, so the docs row verifies that page too.
- `read_file tests/ai/mcp/test_mcp_tool_listing.py 1 25` showed the symbol `tests/ai/mcp/test_mcp_tool_listing.py:def test_the_tool_listing_matches_the_snapshot` and its update command, so group 3 updates the snapshot and its own test row proves the listing.
- `read_file src/devops_cli/commands/ci.py 2555 2580` showed `src/devops_cli/commands/ci.py:2567:Verify (or update with --fix) that documentation is up to date with CLI commands and configuration.`, so the docs row verifies the pages and group 2 writes them with `uv run devops docs generate`.
- `read_file .github/workflows/ci.yml 60 130` showed `.github/workflows/ci.yml:94:commands: tofu osv-scanner trivy kube-linter kubeconform argo gitleaks` and `.github/workflows/ci.yml:115:- name: Static Analysis Quality Gate`, so the kpt install step goes before the quality gate step of the job that runs the k8s row.
- `read_file tests/gate/k8s.py 10 30` showed `tests/gate/k8s.py:20:return run_checks("k8s", k8s_checks)`, so the row runs each `check_*` function of the package and a new case needs no registry change.
- `read_file src/devops_cli/config/defaults.py 405 420` showed `src/devops_cli/config/defaults.py:414:DEFAULT_SUBPROCESS_TIMEOUT_SECONDS: float = 1800.0`, the timeout of 1800 s that the new step passes.
- `read_file tests/k8s/test_image_pins.py 1 50` showed `tests/k8s/test_image_pins.py:32:from tests.support.fakes.process import`, the process double that the new unit test answers the `kpt fn eval` call with.
- Programs that the plan introduces: `src/devops_cli/roadmap/runner_tools.py:204` lists `docker` under `NOT_IN_RUNNER` because the runner Job pod has no container engine (`readOnlyRootFilesystem: true`, `capabilities.drop: ALL`, `runAsNonRoot: true`), and neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER` lists `kpt`. The behavior group doubles the `kpt` process edge, and the `k8s` row runs `kpt` on the host of the Static Analysis job, which has a container engine.
- Failure classes of the namespace step: a missing program, a failed image pull, a rejected document and a non-zero return code. Each ends in the error of `src/devops_cli/exceptions/k8s.py:43:class ImagePinError(KubernetesError):` with the command and its stderr, and a `src/devops_cli/core/process.py:636:class PlannedProcessResult(subprocess.CompletedProcess[str], PlannedRequest):` of a dry run returns the stream unchanged.
- Precondition of `write_application_renders`: a checkout of the repository for `repository_origin`, unless the caller passes `origin_url`. The gate case passes `origin_url`, and the lint reads the checkout of the tree.
- Precondition of the `kpt fn eval` call: a network to pull the pinned function image from its public registry, and a client of a container runtime that runs it.
- First check against the real system: `uv run devops ci --check --only k8s` on a host with kpt and a container engine runs the new cases of `tests/gate/k8s_checks/destination_namespace.py` with the real kpt. Second: `uv run devops k8s lint --k8s-dir <environment tree>` on a tree that holds a folder path source with a NetworkPolicy and a ServiceAccount.

## Existing Tool Considered

kpt `set-namespace` (Apache-2.0, maintained, https://github.com/kptdev/kpt) sets the namespace of the built-in namespaced kinds of a plain YAML folder, skips cluster-scoped kinds through the OpenAPI schema, and transforms each resource alone; the lint supplies the destination namespace of the Application.

## Dependencies

None.
