# Proposal: #11427

## Why

The project has two tools to sign an image, and one of them does not run in the images of the project (#11427). `devops docker sign` and `devops docker verify` start cosign. No Dockerfile and no workflow installs cosign, and the tool list of the devtools image does not name it. So in the images of the project, a real run of the two commands or of their MCP tools only says that cosign is not installed. No workflow, manifest or script calls them.

The release signs its images with GitHub attestations, and `gh attestation verify` checks them (`RELEASE_CYCLE.md`). Three images use the action `actions/attest`. The `devcontainer` image uses `actions/attest-build-provenance`, which is only a wrapper of `actions/attest` since version 4.

This change takes back #112, closed on 2026-09-16, which added the two commands.

## What Changes

- `devops docker` has no command `sign` and no command `verify`. Their MCP tools, plans, models, errors, constants and tests are deleted. No user setting is removed.
- `publish.yml` signs the `devcontainer` image with `actions/attest`, at the pin of `release-image.yml`.
- Rule 12 of `SECURITY.md` no longer gives the OIDC token of `docker_sign` as its example. The rule does not change.
- `devops docs generate` writes the command and tool pages again, and the snapshot of the MCP tools loses the two tools.

## Capabilities

- Modified: `release-publication` (one tool signs the images, and one tool checks them).
- Modified: `command-dry-run-class` (seven `docker` commands plan their requests).
- Modified: `tool-passthrough-registry` (the group map holds no `docker` command).
- Modified: `mcp-tool-secrets` (the requirement of the sign tool goes).

## Impact

- A person who runs `devops docker sign` or `devops docker verify` gets `No such command` and exit code 2, also on a machine that has cosign. The two commands worked there, and `cosign sign` and `cosign verify` do the same. `gh attestation verify` checks an image of the project.
- The MCP server no longer publishes the tools `docker_sign` and `docker_verify`.
- The signer workflow, the predicate type and the tags of the `devcontainer` image do not change. No job name changes.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- On `main`, a real run of both commands exits 1 with `Required dependency 'cosign' is not installed or not available in PATH`.
- `git grep -il cosign -- Dockerfile smoke.Dockerfile .devcontainer .github k8s pyproject.toml` prints nothing.
- The other repositories of the workspace do not call the two commands or the two MCP tools.
- On 2026-12-24, the packages `devcontainer`, `service`, `runner` and `mcp-server` held more than 7,400 tags on GHCR. No tag ends in `.sig` or `.att`. Cosign 2 gives these endings to its tags, and the error text of the two commands names cosign 2.
- In the release run 51639150567, the three jobs with `actions/attest` passed. The attestations of the `devcontainer` image and of the `service` image have the same statement type, predicate type and build type.
- `gh attestation verify` with a local trust root accepts both images of that release, and refuses a wrong signer.
- `actionlint` and `zizmor --offline .github` find no fault.
- Not checked: the job `Attest & Tag DevContainer Image` with the new action, because only a release runs it.

## Existing Tool Considered

`actions/attest` signs an image, and `gh attestation verify` checks it. GitHub maintains both, and the project uses both today. The change deletes the cosign code (`src/devops_cli/docker/cosign.py` and its callers) and builds nothing.
