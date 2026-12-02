# Design

## Decisions

- **Use the kpt `set-namespace` function for the built-in namespaced objects of a path folder with no kustomization.**: The alternatives check of the issue records kpt as partly covering the need, and it is Apache-2.0 and maintained; it transforms each resource alone, so duplicate ids and generateName pass.
- **Read the destination namespace from the Argo CD Application and pass it to the function.**: `_destination_namespace` already reads spec.destination.namespace for the chart renders and the Kustomize builds, and kpt reads no Application.
- **Send only the manifest documents that name no namespace to the function.**: The alternatives block gives no coverage that kpt keeps an explicit namespace, and a YAML document with no apiVersion or kind is no KRM resource.
- **Add no namespace and make no `kpt` call when the destination of the Application names none.**: Argo CD applies the objects with none, and `_destination_namespace` returns None for that case.
- **Install the pinned kpt release binary in the Static Analysis job of the CI workflow.**: The k8s row runs the modules of `tests/gate/k8s_checks/` on that host, and the pod of the runner holds no container engine.
- **Pin the function image by digest in the module constant.**: A tag moves, and a moving image would change the render of each folder path source.
- **Regenerate `docs/MCP_TOOLS.md` with the two CLI pages in one group.**: `src/devops_cli/docs/generator.py:66:"MCP_TOOLS.md": "src/devops_cli/ai/mcp/server.py",` writes that page from the MCP server, and `docs/MCP_TOOLS.md:1418:chart render and in a Kustomize build of a path source, a namespaced object that names no` shows that it holds the same docstring text, so `uv run devops ci docs` refuses it while it is stale.
- **Update the MCP tool-listing snapshot in its own group after the help edit.**: `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json:3683:"description": "Lint Kubernetes manifests with kube-linter. With no TARGET, render each path and Helm chart` holds the docstring, and its own test row proves the new listing, so no other verify command covers it.
- **Prove the namespace of the render with the real kpt in the k8s row, and prove the command and the document filter with the process double in the unit test.**: A test of `src/` starts no program, so a fake of kpt cannot show the namespace of a render; the gate case shows it, and the unit test shows the command that the lint builds.
- **Write the pages with `uv run devops docs generate` in one group after the help edit, and check them with `uv run devops ci docs`.**: The generator writes the three pages, and `uv run devops ci docs` only verifies them, so it writes no page.
- **Defer the namespace of custom resource kinds to #8091.**: The function needs additionalNamespacedResources for a custom kind, and the issue records that deferral.

## Rejected alternatives

- **Build the namespace into the folder with `kubectl kustomize` and a NamespaceTransformer.**: The issue notes measure Kustomize 5.8.1 on such a folder: the build fails with `missing Resource metadata`, `may not add resource with an already registered id` and `missing metadata.name`.
- **Write a namespace transformer in the project.**: `AGENTS.md` rule 3 prefers an open tool that covers the transform, and the alternatives check records kpt as partly covering it.
- **Pass the whole folder to kpt, including the documents that are no manifest.**: `src/devops_cli/k8s/image_pins.py:596:rendered = build_manifest_path(folder)` joins each YAML file of the folder, and the alternatives block gives no coverage that kpt skips a document that is no manifest.
- **Let kpt keep an explicit namespace.**: `tests/gate/k8s_checks/destination_namespace.py:def check_a_kustomize_path_build_takes_the_namespace_that_its_destination_names` asserts that a ServiceAccount of `kube-system` keeps its namespace, and the alternatives block gives no coverage for it.
- **Give a folder path source the default namespace when the destination names none.**: `src/devops_cli/k8s/image_pins.py:529:return str(destination.get("namespace") or "") or None` returns None, and the existing gate case asserts None for a destination with no namespace.
- **Add kpt to the devtools image.**: `.github/workflows/ci.yml:94:commands: tofu osv-scanner trivy kube-linter kubeconform argo gitleaks` shows that the job copies the tools of the published image, so the image must publish before the row can use kpt.
- **Pull kpt at each lint run.**: `src/devops_cli/k8s/image_pins.py:def write_application_renders` runs on each lint of the tree, so a fetch at each run adds a network step, and no pin holds the version.
- **Regenerate only `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` after the help edit.**: `docs/MCP_TOOLS.md:1418:chart render and in a Kustomize build of a path source, a namespaced object that names no` holds the same text, and `src/devops_cli/config/constants.py:509:"docs/MCP_TOOLS.md",` lists that page in the generated class, so `uv run devops ci docs` fails on it.
- **Leave the MCP tool-listing snapshot for a later change.**: `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json:3683:"description": "Lint Kubernetes manifests with kube-linter. With no TARGET, render each path and Helm chart` holds the old docstring, so `uv run devops ci test tests/ai/mcp/test_mcp_tool_listing.py` fails on the branch.
- **Write the pages with `uv run devops ci docs` alone.**: `src/devops_cli/commands/ci.py:2567:Verify (or update with --fix) that documentation is up to date with CLI commands and configuration.` shows that the row verifies the pages, so the edit would stay out of them and the docs row would fail.

## Security

The rendered manifests of an environment tree cross a trust boundary into a container that the lint starts from the kpt `set-namespace` function image, and the lint pulls that image over the network from a public registry. A person must confirm the pinned digest of that image and that the function reads no cluster and no file of the repository. The unit test that asserts the image reference names a digest fails if the pin weakens, and the `k8s` row fails if a document of the folder leaves the render changed or missing, or if a NetworkPolicy keeps no namespace.
