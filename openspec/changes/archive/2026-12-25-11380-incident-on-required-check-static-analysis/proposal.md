# Proposal: #11380

## Why

The required check `Static Analysis` failed on `main` at commit `d680ad8` (#11380). The log of that run names the hook `kubeconform`: 18 schema downloads from `raw.githubusercontent.com` gave up after 3 attempts. From 2026-12-24 21:33 to 2026-12-25 00:00 UTC, each of the 5 failed `Static Analysis` jobs of the workflow `ci.yml` had this cause: 4 on pull requests and 1 on `main`. A run downloads each schema again, so a limit or a short fault of that host makes a required check red on a tree with no fault.

A second fault makes the same `make lint` fail on a host with few CPUs. The hook `ast-grep-scan` ends with exit code 124 there, because pre-commit starts 16 processes at the same time and each one crosses the guard `timeout 10`.

## What Changes

- The hook `kubeconform` keeps each schema on the disk (`-cache`), and the job `Static Analysis` restores this folder between its runs.
- The hook gives kubeconform one schema location, a template that sends each built-in group to the Kubernetes schemas and each other group to the CRD catalog. So no request asks a location that does not hold the schema.
- The hook `ast-grep-scan` sets `require_serial: true`, so pre-commit starts ast-grep once.

## Capabilities

- **New Capabilities**: none.
- **Modified Capabilities**: `check-definitions` (delta at `specs/check-definitions/spec.md`), two added requirements.

## Impact

- `.pre-commit-config.yaml`: the hooks `kubeconform` and `ast-grep-scan`.
- `.github/workflows/ci.yml`: the job `static` gives the action `setup-toolchain` one more cache folder. The folder holds 20 files (8.4 MB).
- The first run after a change of the cache folders downloads each schema again.
- A run on a workstation keeps the schemas in `~/.cache/kubeconform`, or below `XDG_CACHE_HOME`.
- Nothing under `src/` and no test changes.

## Fit

One pull request: two hooks and one job input, for one red check.

## Feasibility

**Premise verdict:** holds

- A local mirror of the schema host counted the requests of one run over the 145 resources of `k8s/devops`: 55 and 65 with the two locations of today (7 and 10 answers with 404), 50 with the template and an empty cache, and 0 with the template and a filled cache.
- With the two locations of today and a filled cache, 10 requests stay. They all get 404, and kubeconform keeps no answer 404.
- With the schema host blocked, the changed hook passes with a filled cache. With an empty cache it fails and names each schema.
- A wrong field in a manifest still fails the hook.
- On a host with a quota of 2 CPUs and an affinity of 16, `ast-grep-scan` ended with exit code 124 in 3 runs of 3. With `require_serial: true` it exits 0 in 6.2 s, in 3 runs of 3.

## Existing Tool Considered

kubeconform holds the option `-cache` and location templates with conditions, pre-commit holds `require_serial`, and the action `setup-toolchain` already restores cache folders with `actions/cache`. The change adds no tool. No internal code is deleted.
