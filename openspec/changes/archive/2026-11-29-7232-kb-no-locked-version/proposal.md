# Proposal: #7232

## Why
Bundled knowledge base manuals pin exact minor ranges such as `pkg:pypi/<name>@<minor>.*` in their `applies_to` front matter, causing dependency updates that change no library interface to require edits under `src/devops_cli/ai/knowledge_base/` (#7232).

## What Changes
- Allow version-free `pkg:<eco>/<name>`, `tool:<name>`, and `k8s` entries in `KbFrontMatter` and `applies_to` matchers (`src/devops_cli/ai/kb.py`).
- Preserve floor/ceiling range checks (such as `>=2.0`) and drift reporting when a bare `pkg:` entry is missing from the locked inventory (`uv.lock` / `locked_packages`).
- Remove exact minor ranges (`.*` / `==`) from the `applies_to` front matter of all 51 bundled knowledge base pages under `src/devops_cli/ai/knowledge_base/` and update `devops_cli/libraries/packaging.md`.
- Add unit and scan tests in `tests/ai/test_kb.py`.

## Capabilities

### New Capabilities
- `kb-version-grounding`: accepts version-free `applies_to` package/tool/k8s specifiers, skips minor-version drift on unpinned pages while still catching missing locked packages and floor violations, and enforces zero exact minor/equality pins in bundled pages.

## Impact
- `src/devops_cli/ai/kb.py`
- `src/devops_cli/ai/knowledge_base/**/*.md` (51 pages)
- `tests/ai/test_kb.py`

## Feasibility
Confirmed against `src/devops_cli/ai/kb.py`, `src/devops_cli/ai/review/defects.py`, `tests/ai/test_kb.py`, and `tests/review/test_kb_manuals_metadata.py`.

## Existing Tool Considered
Renovate has no manager for Markdown prose front matter; removing version pins from prose leaves versions solely in package manifests with minimal matcher edits.
