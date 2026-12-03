# Design

## Decisions

- **Use the `set-namespace` function of the KRM function catalog for the built-in namespaced objects of a path folder with no kustomization.**: The alternatives check of the issue records the function as partly covering the need, and it is Apache-2.0 and maintained. It transforms each resource alone, so duplicate ids and generateName pass.
- **Start the function image through the container engine and speak the KRM function interface, with no `kpt` program.**: The interface is a `ResourceList` document (`apiVersion: config.kubernetes.io/v1`) on standard input, with `items` and a `functionConfig` ConfigMap that holds `data.namespace`, and the same kind on standard output. `kpt fn eval` only wraps that call. `git grep -n -i kpt -- src .github docs k8s` finds no line, devtools holds no `kpt`, and no published action sets it up, so the program cannot reach the lint without a release in another repository.
- **Take the engine from `PATH`: `docker` first, then `podman`.**: The devcontainer holds `podman` and the runners of GitHub hold `docker`. With neither, the step raises `ImagePinError` that names both programs, and the lint does not skip the folder.
- **Run the container with `--rm -i --network none --read-only --cap-drop all`.**: The function reads and writes the `ResourceList` only, so it needs no network, no writable root file system and no capability.
- **Read the destination namespace from the Argo CD Application and pass it in the function config.**: `_destination_namespace` already reads `spec.destination.namespace` for the chart renders and the Kustomize builds, and the function reads no Application.
- **Send only the manifest documents that name no namespace to the function.**: A document with no `apiVersion` or no `kind` is no KRM resource, and a document that names a namespace keeps it. The step splits the stream with the YAML parser of the module, sends one item for each qualifying document, and joins the answer into the stream in its first order.
- **Add no namespace and make no call when the destination of the Application names none, or when no document qualifies.**: Argo CD applies the objects with none, and `_destination_namespace` returns None for that case.
- **Pin the function image by digest in a module constant.**: A tag moves, and a moving image would change the render of each folder path source. A test asserts that the reference names a digest.
- **Prove the command and the document filter with the process double, and prove the real namespace with one manual run.**: `docs/TESTING.md` says that a test of `src/` starts no program, and #8127 removed `tests/gate/`, so no gate row runs a real tool. The unit test shows the command, the items that the lint sends and the render that it writes from a recorded answer. The manual run in group 4 shows that the real function answers as the recorded answer does, and its result goes into the pull request.
- **Regenerate `docs/MCP_TOOLS.md` with the two CLI pages in one group.**: `src/devops_cli/docs/generator.py` writes that page from the MCP server, and it holds the same docstring text, so `uv run devops ci docs` refuses it while it is stale.
- **Update the MCP tool-listing snapshot in its own group after the help edit.**: The snapshot holds the docstring, and its own test row proves the new listing.
- **Defer the namespace of custom resource kinds to #8091.**: The function needs `additionalNamespacedResources` for a custom kind, and the issue records that deferral.

## Rejected alternatives

- **Install the `kpt` release binary in a step of `ci.yml`.**: The owner rule of 2026-12-02 bars a package install in a workflow, and #8127 removed the step `Static Analysis Quality Gate` that the first plan extended. `make lint` and `make test` now run the checks, and neither runs the folder lint.
- **Add `kpt` to the devtools image.**: `dan-petty/devtools` holds no issue for it, the image needs a release and a new digest in `.devcontainer/Dockerfile`, and `kpt fn eval` still needs a container engine at run time. The image path of this plan needs only the engine.
- **Prove the folder namespace with real-tool cases in `tests/gate/k8s_checks/`.**: #8127 deleted `tests/gate/`, and `docs/TESTING.md` line 76 says that a check that no standard tool expresses is not built.
- **Build the namespace into the folder with `kubectl kustomize` and a NamespaceTransformer.**: The issue notes measure Kustomize 5.8.1 on such a folder: the build fails with `missing Resource metadata`, `may not add resource with an already registered id` and `missing metadata.name`.
- **Write a namespace transformer with a table of cluster-scoped kinds in the project.**: `AGENTS.md` rule 3 prefers an open tool that covers the transform, and the function reads the scope from the OpenAPI schema, so a table would drift.
- **Pass the whole folder to the function, including the documents that are no manifest.**: A YAML document with no `apiVersion` and no `kind` is no KRM resource, and the alternatives block gives no coverage that the function keeps such a document.
- **Let the function overwrite an explicit namespace.**: Argo CD keeps the namespace that an object names, and a ServiceAccount of `kube-system` must stay there.
- **Give a folder path source the default namespace when the destination names none.**: `_destination_namespace` returns None for that case, and Argo CD applies the objects with none.
- **Pull the image with no network limit.**: The pull is a step of the engine that runs before the container. The container itself runs with `--network none`.

## Security

The rendered manifests of an environment tree cross a trust boundary into a container that the lint starts from the function image, and the engine pulls that image over the network from a public registry. The container gets no network, a read-only root file system and no capability. The unit test that asserts that the image reference names a digest fails if the pin weakens. A person is not needed for the digest: the build agent reads the digest from the registry with `podman images --digests` and the review reads the function source for any file or network access.
