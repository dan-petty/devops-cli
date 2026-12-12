# Design

## Decisions

- **The devtools image gives the three programs.** The runner stage builds FROM the devtools image, and the owner decision of 2026-12-02 puts a missing tool in that image. dan-petty/devtools#322 added `rumdl` and `lychee`. This change only moves the pin to 1.13.0, the newest release, with the index digest that `skopeo inspect` gives.
- **One change moves every reference to the devtools image.** The Renovate group `devtools` moves `Dockerfile`, `.devcontainer/Dockerfile` and the job containers of the workflows in one pull request. This change moves the same five references, so the devcontainer, CI and the runner use one image.
- **The table holds each step program as an image tool.** A Service step runs in the runner image with no setup of a checkout. So `rumdl`, `vale` and `lychee` are entries of source `devtools` with `job:docs-audit` or `job:pages-health`. `rumdl` keeps `hook:rumdl-check`. The smoke check runs only the version command of each entry, and compares no version.
- **The test reads both sides from the source.** It collects the first argument of each `require_binary` call in the modules of `roadmap/steps` from the syntax tree, and compares it with the names of `IMAGE_TOOLS`. It lists no program name. An argument that is not a string literal stays in the result, so the test cannot pass on a call that it cannot read. The test also fails when it finds no call.

## Rejected alternatives

- **Move `rumdl` to the runtime dependencies.** The issue rejects it: it gives no `lychee`, and the devtools image is the one source of tools.
- **Install the programs in the runner stage.** It adds a second source of tools and a pin outside the devtools image.
- **Skip a check when its program is missing.** It hides an error and gives a clean audit that is false (AGENTS.md rule 2).
- **Set `runAsUser` back to 1000.** The failure occurred under UID 1000 too (issue comment of 2026-12-11), and it loosens a security check.
- **Compare the version of each program with a pin.** The table holds no version (#5585), and no check ties a project pin to a version inside the devtools image.
