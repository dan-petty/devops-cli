# Proposal: #10025

## Why
In the #8896 relevance audit, `github-code` reference links reached only 29.4% relevance (10/34) because `rule_queries` sent repository-internal config keys, paths, and helper names to GitHub code search, `hit_gate` allowed test/mock/template/UI files, `_lines_of` anchored on header comments and imports, and `brain.reference_relevance` received no code snippet and never filtered off-need hits in `on` mode.

## What Changes
- Filter internal dotted config keys (`service.repos`, `review.discard`), repository-local file paths, private symbols, and verb-prefixed internal function names (`search_brain`, `install_collections`) out of `rule_queries` in `src/devops_cli/roadmap/references/queries.py`.
- Add `Gate.BOILERPLATE` in `src/devops_cli/roadmap/references/candidates.py` to drop test, mock, fixture, template (`.j2`, `.conf`), lock, vendor, and UI stylesheet/component (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.css`) hits before verification.
- Prefer executable non-comment, non-import lines in `_lines_of` (`src/devops_cli/roadmap/references/step.py`), attach the matched code `snippet` to `RelevanceCase` (`src/devops_cli/roadmap/references/relevance.py`), and drop `REVIEW`/`FLAG` candidates when `brain.reference_relevance` runs in mode `on` while leaving `shadow` unchanged.

## Capabilities
- `roadmap-alternatives/search`: filter internal rule queries, drop boilerplate/test/template hits, slice on executable lines, and pass matched code snippets to `brain.reference_relevance`.

## Impact
- `src/devops_cli/roadmap/references/` (`queries.py`, `candidates.py`, `relevance.py`, `step.py`) and `tests/roadmap/references/`.
- Closes #10025, unblocking #8896.

## Feasibility
Confirmed against the 36-link labelled sample in #10025 and existing `tests/roadmap/references/` suites.

## Existing Tool Considered
GitHub code search and `brain.reference_relevance` (Jev) are already in place; filtering internal queries, boilerplate paths, and code snippets inside the existing `references/` modules takes about 10k tokens and 1 hour.
