# Proposal

## Why

Renovate cannot update `pydantic-ai` to 2.84.0 (#11421). That release and `pydantic-ai-harness` 1.0.0, both of 2026-12-23, need each other. The rule groups the two packages, but Renovate puts a major version into a branch of its own by default. So the Dependency Dashboard (#6030) lists `pydantic-ai to v2.84.0` and `pydantic-ai-harness to v1` as two updates, and uv can lock neither.

`fastmcp` waits behind them. Release 4.2.11 of 2026-12-22 ships security fixes, also for the client. `pydantic-ai-slim` 2.83.0 needs a `fastmcp-slim` below 4.2.6, and 2.84.0 allows 4.2.11.

Renovate also reports no update of the two dev container Features. `devcontainer.json` names them as `:2` and `:1`, so Renovate sees no new version. `common-utils` 2.7.2 and `podman-in-podman` 1.1.0 are out, and the lock file holds 2.7.1 and 1.0.0.

dan-petty/github-workflows#331 makes Renovate leave a held branch as it is when `main` moves. After it, three texts of this repository are wrong, because they say that Renovate runs such a branch again: `docs/ROUTINE_TASKS.md`, the note of the group and the spec.

Four more places of `.github/renovate.json` are out of date. The groups `ruff` and `rumdl` are also in the shared preset. The limit `<3.15.0` of the group `python runtime` is older than the Python 3.15 of the project (#9139). The note for Feature updates asks a person to write the lock file, because Renovate ran no upgrade task before #6020. That item closed on 2026-11-18.

## What Changes

- The rule of the group `pydantic-ai` sets `separateMajorMinor` to `false`, so a major version comes in the same pull request.
- The rules of the groups `ruff` and `rumdl` go, because the shared preset holds the same two groups.
- The limit of the group `python runtime` is `<3.16.0`, so it still leaves the next minor to a person.
- `.devcontainer/image/devcontainer.json` names the exact versions 2.7.1 and 1.0.0, and the keys of the lock file follow. The digests stay the same, so the same Feature files go into the image. Its label `devcontainer.metadata` then names each Feature with the exact version.
- `docs/ROUTINE_TASKS.md`, the note of the group and the spec say when Renovate tries a held branch again: with a new version, after a conflict, or when a person deletes the branch. That is right only with dan-petty/github-workflows#331, so that change merges first.
- The note for Feature updates goes. `docs/DEVCONTAINER_USAGE.md` tells why the versions are exact, and that Renovate writes the lock file in the same pull request.

## Capabilities

- Modified: `renovate-service` (the group of `pydantic-ai` takes a major version too, and the next try of a held branch).
- Modified: `devcontainer-image-tools` (each Feature has an exact version).

## Impact

- `.github/renovate.json`, `.devcontainer/image/`, `docs/DEVCONTAINER_USAGE.md`, `docs/ROUTINE_TASKS.md` and two specs.
- These updates open no pull request by themselves until dan-petty/github-workflows#331 merges. Today the held branches fill the queue of a busy repository. Until then the Dependency Dashboard lists each update. A tick there opens the pull request of a Feature update, but not of a Python update.
- A major version of one of the three packages can hold their minor updates until the code fits it. The harness pins one exact version of `pydantic-ai-slim`, so they cannot move alone in any case.
- `fastmcp` keeps its own branch (#9587). Its update locks after the pull request of the group merges, but Renovate does not try the old branch again by itself. So somebody deletes that branch once, or the next version of `fastmcp` brings the update.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- PyPI: `pydantic-ai-harness` 1.0.0 needs `pydantic-ai-slim==2.84.0`, and 0.83.0 needs `==2.83.0`. `uv lock` on copies fails with 2.84.0 alone, with 1.0.0 alone and with `fastmcp` 4.2.11 alone. It passes with all three.
- The real Renovate 45.51.0 ran against a local git repository with these three pins and seven small ones. Only the GitHub API was a stub. With this rule the two updates were one update of the dashboard. With the shared preset of today, and a commit on `main` before each run, six runs opened no pull request. With the change of the preset, the pull request of the group opened in run 6 and the one of `fastmcp` 4.2.11 in run 10. In that small file a neighbouring pin made the branch of `fastmcp` conflict, so Renovate made it again. In `pyproject.toml` of this repository, `git merge-tree` finds no conflict between the two updates, so the branch stands still until somebody deletes it.
- A lookup of the same Renovate reports nothing for `:2` and `:1`, and reports 2.7.2 and 1.1.0 for the exact versions. The tags 2.7.1 and 1.0.0 of the registry have the digests of the lock file.
- `renovate-config-validator --strict --no-global .github/renovate.json` exits 0.
- Not checked: a build of the dev container image, and the task of Renovate for the lock file, because no Feature update has run it yet. The Dev Containers CLI 0.93.0 finds a lock entry by the full text of the Feature reference, so the keys of both files must be equal, and a test checks that. Also not checked: whether the code works with `pydantic-ai-harness` 1.0.0. The checks of the pull request show it.

## Existing Tool Considered

Each part is a setting of Renovate. The change builds no code and deletes three rules.
