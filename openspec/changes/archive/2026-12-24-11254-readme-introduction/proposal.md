# Proposal: #11254

## Why
#11254 says that the README does not work as an introduction. Its first command came after the tenets, the versioning policy and a list of 17 documents. It named no review command, its Python example failed, and its quick start typed an API key on the command line.

## What Changes
- `README.md` gives, in this order: what the tool is, its status, the review commands with a real output, the quick start, the highlights, the personas and the documents. It says that the tool is not on PyPI.
- `SECURITY.md` rule 2 holds the egress facts of the README. `ARCHITECTURE.md` holds the facts of the local workstation model.
- `docs/CLUSTER.md` says that dan-petty/homelab is private and holds no link to it.
- The Copier answer `scope_descriptions` gives `scope/review` a description with no persona, because no review stage calls one.
- One document, one test and one archived proposal use neutral example names.

The change edits documents, a label description and test data. No command, option, message or service changes, so the change has no spec delta and sets `skip_specs: true`. It fits one pull request.

## Capabilities
None.

## Impact
Readers of the repository page and of the home page of the documentation site. `AGENTS.md` sends readers to the README for settings, errors, metrics and commands, and the README keeps those links.

## Feasibility
- `run_pre_analysis_refresh` of `src/devops_cli/ai/review/pipeline.py` takes `files: Sequence[str]`, and the README example gave it a `Path`.
- `devops config set --help` says to omit the value of a credential, so that it stays out of the shell history and the process list.
- `devops review path Dockerfile --no-pre-analysis --no-group-analysis` prints the findings and `0 LLM calls`. With `--static-scan-only`, the same run prints only the number of findings and keeps no session.
- https://pypi.org/project/devops-cli/ is a different project.
- `ARCHITECTURE.md` says of the personas: "No review stage calls them."

## Existing Tool Considered
Copier (https://copier.readthedocs.io/) writes `.github/labels.yml` from the answer. No other tool is necessary, and the change adds no code.
