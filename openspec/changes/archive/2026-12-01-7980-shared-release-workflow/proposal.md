# Proposal: #7980

## Why

The repository template of the library `github-workflows` owns `.github/workflows/release.yml`. This repository kept its own file of 377 lines there, which also published the packages, the images and the attestations. So each release of the library conflicted in that file, and `copier recopy` removed each publish job (#7980). The owner chose design B on 2026-12-01.

## What Changes

- `.github/workflows/release.yml` is the render of the template at `v0.5.0`. It calls the release workflow of the library, and for a release it calls `.github/workflows/publish.yml`.
- `.github/workflows/publish.yml` holds the publish jobs. They take the release tag and the release commit from the inputs `tag-name` and `sha`.
- Each job of `publish.yml` and `release-image.yml` that needs another job states that each needed job passed and that the run is not cancelled.
- Each job name of a release run gets the name of its calling job first, such as `Publish / Upload Release Assets`. `devops ci job-time` reads the new names of the six release image jobs. The command is observable, so the change has spec deltas.
- The signer workflow of the `devcontainer` attestation is `publish.yml`. The signer of the other four images stays `release-image.yml`.
- The concurrency group of the release run is `release`, not `release-<ref>`.

## Capabilities

`release-publication`, `release-images`, `release-concurrency-and-renovate`, `release-urgent-merge`, `ci-job-time`, `ci-image-scan`, `ci-devcontainer-image`, `ci-service-image-tests`, `container-image-layers` and `mcp-server-image`.

## Impact

- The release job of the library sets no `DO_NOT_TRACK`, and a called workflow does not get the `env` of its caller. So its `gh` calls can send the usage telemetry of GitHub CLI, which is on by default from `gh` 2.91.0. The old release job turned it off. Only the library can set the variable again, as its `lint.yml` and `k8s-validate.yml` do (SECURITY.md rule 9).
- `devops ci job-time` reads too few release runs until 10 releases ran after the merge. It then exits 1 and files no issue.
- A person who checks the signer of a new `devcontainer` image names `publish.yml`.
- One pull request holds the change.

## Feasibility

- `devops gh api repos/<owner>/github-workflows/git/ref/tags/v0.5.0` gives the commit `351a347cbd7b7acbf42a9b5cf7a2cbfbf18ce310`.
- `uvx copier update --vcs-ref v0.5.0` with Copier 9.19.1 gave one conflict, in `release.yml`. The file in the tree equals a new render of the same answers.
- The union of the permissions of the jobs of `publish.yml` and `release-image.yml` equals the answer `release_publish_permissions`. In a scratch copy, `actionlint` 1.17.1 reports each of the five permissions when it is removed from the answer.
- A parse of the old and the new files shows that only the `needs`, the `if` and the tag and commit expressions of the publish jobs differ.
- The certificate of the attestation of the `devcontainer` image of `v0.268.1` names `release.yml@refs/heads/main`, and that of the `service` image names `release-image.yml@refs/heads/main`.
- Scratch runs 46550417537 and 46552127727 of the library show the call and its reruns. Their publish workflow had no job that needs another job.

## Existing Tool Considered

Copier, GitHub reusable workflows and release-please cover the need. The change builds no tool. It deletes the release job and the two release steps of this repository.
