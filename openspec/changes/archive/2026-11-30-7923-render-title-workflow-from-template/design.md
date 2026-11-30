# Design

## Decisions

1. The local jobs go to `.github/workflows/pr-checks.yml`, with the name `PR Checks`. The trigger, the permissions, the environment, the job ids, the job names, the conditions and the steps are those of the old file. GitHub names a check run after its job, so the required context `Semantic PR title` still reports. The library job reports as `PR title / Semantic PR title`, so the two names differ.
2. Each pull request runs both files from its merge commit, so a head from before the merge keeps its check run, and a new run reports the same required name.
3. The template files are renders. The answers hold each scope in the order of the old labels file, each description, and the labels `release-now` and `hold-release` in `extra_labels`. Copier records a mapping with sorted keys, so the keys of `extra_labels` are in sort order, and a render from the recorded answers gives the committed file.
4. `release.yml` stays. Its jobs publish the images and the files of each release, which the render does not do. Each release of the template changes the commit pin of its release caller, so each template update conflicts in this one file. Whoever takes the update keeps the local file.
5. `finding_issues.py` reads the scopes with `declared_label_names` of `src/devops_cli/roadmap/title_labels.py`, which reads both forms. A file that is no list of label specs raises the `ValidationError` that names the file. `pull_labels.checkout_labels` gives that error to the finding titles and to `devops pr describe`, so each stops with one error line.
6. The change deletes no label. A label deletion also takes the label off each old issue, and git cannot undo it.

## Rejected alternatives

- Take the render of `release.yml`: it is 32 lines with one job, and the file of `main` is 377 lines with the jobs `assets`, `devcontainer-image`, `devcontainer-smoke`, `devcontainer` and `image` (`.github/workflows/release.yml`).
- Require only `PR title / Semantic PR title` and delete the local job: ruleset 21466414 requires the context `Semantic PR title`, so each pull request would block until a person changes the ruleset. The local job also holds the guard of a hidden type with runtime code (`devops_cli.github.release_title`), which the library does not have.
- Keep the ten removed labels in `extra_labels`: the answer declares a label of the repository, so the label sync would keep and update the labels that #5503 removes. No code reads the labels `review/approved` or `wontfix` (`git grep` of `src/` and `.github/`).
- Add the `removed` list to the render by hand: the template owns the file, and the next `copier update` would conflict, which is the problem of #7914.
- Keep the mapping form of `.github/labels.yml`: the template renders a list, and the onboard reader `labels_from_yaml` (`src/devops_cli/github/onboard/baseline.py`) reads only a list.
