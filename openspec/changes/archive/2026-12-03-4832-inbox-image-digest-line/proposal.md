# Proposal: #4832

## Why

The inbox of `devops roadmap` lists what waits for an agent or a person, but it left out an image digest that Argo CD has not rolled. The Application `devops` pins each image of the product as `<image>:<tag>@<digest>`, and Image Updater moves the pin. When Image Updater stops, the Application stays on an old digest and no condition says so. `devops argo cd applications get devops` shows it (#1997), but nobody sees it in the inbox. #2968 deferred the line because the read needs the cluster and the Service pod has no Kubernetes token. The refined design chose the read with the credentials of the caller and no credential for the Service. The issue names the command `devops argo cd apps status devops`; that command does not exist, and the real command is `devops argo cd applications get devops`.

## What Changes

- A new class `digest` of the inbox. `read_digest_lines` (`src/devops_cli/roadmap/inbox_digest.py`) reads the Application `devops` and lists each pin whose tag now names another digest, with the command `devops argo cd applications get devops`.
- When the read fails, the class holds one line that says that the read needs the cluster, with the cause. The inbox still renders.
- `read_application` (`src/devops_cli/argo/client.py`) reads an Application through the endpoint and the token that the Argo CD commands use. `short_digest` moves from the command module to `image_pins.py`, so the command and the inbox share it.
- The command lists the digest lines once, under the first repository of the run, because the digest is the state of the cluster. `--dry-run` lists the Argo CD read and the registry read once.
- The footer "Not listed: an image digest..." of the report goes, because the class lists it. `docs/roadmap/inbox.md`, the planned-changes table of `docs/ROADMAP_WORKFLOW.md` and the spec `roadmap-inbox` follow.

## Capabilities

### Modified Capabilities

- `roadmap-inbox`: the inbox lists the image digests that Argo CD has not rolled, and says that the read needs the cluster when it fails.

## Impact

`devops roadmap inbox` makes one more read to Argo CD and one to each registry of a pinned image, and a failed read adds one line. The Service sends the gauge of the counted kinds only, and `digest` is not counted, so the Service makes no cluster read and gains no credential. The gauge, the dashboards and the other classes stay as they are.

## Feasibility

- `uv run devops argo cd applications get --help` shows the command, and `uv run devops argo cd apps status --help` does not exist (checked 2026-12-03).
- `kubectl -n argocd get application devops` is Synced, and `spec.source.kustomize.images` holds the three `<image>:<tag>@<digest>` pins of the Service, the runner and the MCP server.
- `read_inbox` and `render_inbox` read GitHub only, and `src/devops_cli/roadmap/inbox.py` has no digest line before this change.
- `docs/roadmap/inbox.md` named #4832 as the owner of the line.

## Existing Tool Considered

The Argo CD CLI (`argocd app get`) reads the same Application, and the project already has `devops argo cd applications get` and `check_application_pins` (#1997), which compare each pin with the digest of its tag. The change builds no new reader of the cluster or of a registry: it passes the result of those two functions into the inbox. The cost is about 150 lines of code and the tests, and the spec change.

## Dependencies

None.
