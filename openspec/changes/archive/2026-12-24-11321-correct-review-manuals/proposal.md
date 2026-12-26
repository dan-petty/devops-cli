# Proposal: #11321

## Why
The knowledge base gives the review agents commands and settings that are old or wrong (#11321). An agent can then give wrong advice in a review, or run a command that fails.

## What Changes
- The manuals of Kustomize, Helm, Pluto, OpenTofu, Bandit and Pydantic give the current command, rule name or behavior of each row of the issue.
- `kustomize.md` and `helm.md` name the program `kube-linter`.
- `cloud_native_kubernetes_and_gitops.md` names `--rollback-on-failure`, because the Helm manual does so too.
- The two Ruff, mypy and pytest manuals, `uv.md`, `modern_python_runtime_and_ecosystem.md` and the README of the knowledge base name the setting in `pyproject.toml`, and do not copy its value.
- `tests/docs/test_docs_review_manuals.py` reads the manuals and fails when an old form returns.

The change edits documents and tests, so it has no spec delta.

## Capabilities
None. The front matter, the loader and the matching of the manuals stay as they are.

## Impact
A review agent reads current commands. The change fits one pull request.

## Feasibility
Each claim was run in the devcontainer on 2026-12-24.

- Kustomize 5.8.3 prints `Warning: 'commonLabels' is deprecated. Please use 'labels' instead.` With `labels` and `includeTemplates: true`, the build leaves the selector of a Deployment as it is.
- Helm 4.3.3 prints `Flag --atomic has been deprecated, use --rollback-on-failure instead`.
- Pluto 5.24.7 stops on `detect-helm -A` with `unknown shorthand flag: 'A' in -A`.
- `kube-linter` 0.8.3 is on `PATH`, and `kubelinter` is not.
- `bandit/blacklists/calls.py` names B301 `pickle`, B302 `marshal` and B303 `md5`, for MD2, MD4, MD5 and SHA1.
- `model_validate({"n": "1"})` returns `n=1` for an `int` field. With `strict=True` it fails with `int_type`.
- The [S3 backend page of OpenTofu](https://opentofu.org/docs/language/settings/backends/s3/) prefers the S3 lock and has no plan to deprecate DynamoDB.
- `git grep` over the 74 Markdown files of the knowledge base finds the old commands in 4 manuals. It finds copies of the Ruff, pytest, coverage and Python version settings in 5 files.

## Existing Tool Considered
No open tool compares the prose of a manual with an installed program. The change writes no product code. `rumdl` checks the form of the Markdown files.
