# Design

## Decisions

- **Pin the call at `ee4f75fe658851b0fcb5be343174b6f4f4bbbf4d # v0.22.16`.** The five other calls that Renovate moves have this pin: one each in `ci.yml`, `pages.yml` and `publish.yml`, and two in `image.yml`. The code of Renovate 45.51.0, run on this tree with the shared preset, puts the six calls on the one branch `renovate/dan-petty-github-workflows-0.x`, so one pull request moves them together. The pin itself changes no behavior: `git rev-parse <tag>:.github/workflows/ghcr-retention.yml` in dan-petty/github-workflows prints the same blob for v0.14.0, v0.19.1, v0.22.16 and v0.25.0.
- **Keep the file, the name `GHCR Retention` and the job name `Prune GHCR Images`.** The schedule, the manual start and the history of the runs stay in one place.
- **Accept the limit of 15 minutes of the shared job.** The shared workflow has no input for it, and the longest of the 17 runs took 424 s.

## Rejected alternatives

- **Pin the call at v0.19.1, as `labels.yml`, `private-data.yml` and `release.yml` do.** The repository template renders these files, and only `copier update` moves their pins: `renovate/base.json` of dan-petty/github-workflows turns the `github-actions` manager off for their names. `ghcr-retention.yml` is no file of the template, so its pin belongs with the five calls at v0.22.16.
- **Pin the call at v0.25.0, the newest release on 2026-12-24.** The shared file is the same, so the move does not need it. This repository would hold a third version of the shared workflows until Renovate moves the other calls.
- **Keep `delete-tags: sha256-*`.** The action takes the tag `sha256-<digest>` of an image out of its working set before it reads the rule (`src/manifest-analyzer.ts:133-151`), and `delete-orphaned-images` deletes a tag whose image is gone. The 17 logs hold 68 searches for the rule and no match.
