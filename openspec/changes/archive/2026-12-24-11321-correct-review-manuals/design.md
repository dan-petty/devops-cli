# Design

## Decisions
- A manual names the table or the key of `pyproject.toml`, and not its value. The value then has one source.
- One test holds the current form and the old form of each corrected manual. A second test searches each manual of the knowledge base for the old commands, because the same command was in more than one manual.
- The sample of `kustomize.md` uses `includeTemplates: true`. The selector of a Deployment is immutable, so a new label in it makes the apply fail.

## Rejected alternatives
- **Generate the values of `pyproject.toml` into the manuals.** Rejected: no generator of the manuals exists, and the code would serve a few lines of prose (`it_domains/tools/ruff_mypy_pytest.md:29`, `it_domains/tools/uv.md:90`).
- **Use only the hook `rumdl-check` as the guard.** Rejected: it checks the form of the Markdown and passes on `pluto detect-helm -A`.
- **Audit the other manuals of `it_domains/tools/` here.** Rejected: the audit gives a report, and #11343 owns it.
