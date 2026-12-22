# Proposal

## Why

`make design-tokens` builds `src/devops_cli/design/hosted/homepage.css` for Homepage (gethomepage), and ADR 0039 records Homepage as the cluster start page (#11017). The start page of dan-petty/homelab is a Vue page since `dan-petty/homelab#1491`, and no workload loads the bundle, so the project builds, tests and documents a stylesheet with no user.

## What Changes

- Delete the Homepage bundle `src/devops_cli/design/hosted/homepage.css`, its token layers `src/devops_cli/design/hosted/tokens-homepage-light.css` and `src/devops_cli/design/hosted/tokens-homepage-dark.css`, its token-only map `src/devops_cli/design/css/hosted/homepage.css`, and its Style Dictionary configs `design/sd/hosted/homepage-light.json` and `design/sd/hosted/homepage-dark.json`.
- Delete the three Homepage lines of `Makefile` (`Makefile:90`, `Makefile:91` and `Makefile:96`). Remove `homepage` from `HostedService`, `HOSTED_UIS` and `_HOSTED_SERVICE_MODES` in `src/devops_cli/design/hosted.py`.
- Change `tests/design/test_hosted.py` to assert the two-service inventory, the rejection of `homepage` and the absence of the six Homepage files. Add a test in `tests/design/test_design_spec.py` that `docs/DESIGN.md` names the Vue start page and no `homepage.css`.
- Supersede ADR 0039 (`docs/adr/0039-homepage-is-the-cluster-start-page.md`) with a new ADR `docs/adr/0080-vue-start-page-is-the-cluster-start-page.md` *(target)*. Set `status: superseded` and `superseded-by: ["0080"]` on ADR 0039, add the Status History line `Superseded by ADR 0080.`, and regenerate `docs/adr/README.md`.
- Change `docs/DESIGN.md`: the Start page row names the Vue start page of `dan-petty/homelab#1491` and states that homelab does not use Homepage; the Hosted service UIs row, the Hosted service UIs section intro and the ast-grep bullet name no `homepage.css`; the design base goes to the Vue page through `devops design export` (`dan-petty/homelab#1979`).
- Change the `design-tokens` specification through the spec delta of this change: hosted UI bundles are `argocd` and `gitea` only, `hosted_css("homepage")` raises `ValidationError`, `make design-tokens` writes no Homepage file, and the design spec names the Vue start page and no stylesheet without a user.

The change changes what `devops_cli.design.hosted_css` accepts and what `make design-tokens` writes, so it carries a spec delta for `design-tokens`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `design-tokens`: the hosted UI inventory and the token build lose `homepage`; `hosted_css` raises `ValidationError` for `homepage`; `docs/DESIGN.md` names the Vue start page and no stylesheet without a user.

## Impact

- `Makefile`, `src/devops_cli/design/hosted.py`, `src/devops_cli/design/hosted/`, `src/devops_cli/design/css/hosted/` and `design/sd/hosted/`.
- `tests/design/test_hosted.py`, `tests/design/test_design_spec.py`, `tests/design/test_contrast.py` and `tests/design/test_tokens.py`.
- `docs/DESIGN.md`, `docs/adr/0039-homepage-is-the-cluster-start-page.md`, `docs/adr/0080-vue-start-page-is-the-cluster-start-page.md`, `docs/adr/README.md`, and `src/devops_cli/config/constants.py` (ADR budget comment).
- The `design-tokens` specification, through the spec delta of this change.

## Feasibility

**Premise verdict:** holds

Confirmed in this checkout on 2026-12-22 with Python 3.15.3, pytest 9.2.0, OpenSpec 2.4.1 and Style Dictionary 5.8.1:

- `Makefile:90`, `Makefile:91` and `Makefile:96` run the Homepage Style Dictionary configs and combine the result into `src/devops_cli/design/hosted/homepage.css`.
- `uv run python` printed `HOSTED_UIS: ('argocd', 'gitea', 'homepage')` and `modes: {'argocd': ('light', 'dark', 'auto'), 'gitea': ('auto',), 'homepage': ('auto',)}`. `hosted_css("homepage")` returned 10160 bytes with `html.dark {` and `.service-card`.
- A `Path.exists()` probe printed `True` for each of the six files `src/devops_cli/design/hosted/homepage.css` (10160 bytes), `src/devops_cli/design/hosted/tokens-homepage-light.css` (3250 bytes), `src/devops_cli/design/hosted/tokens-homepage-dark.css` (3296 bytes), `src/devops_cli/design/css/hosted/homepage.css` (843 bytes), `design/sd/hosted/homepage-light.json` (496 bytes) and `design/sd/hosted/homepage-dark.json` (498 bytes).
- `make design-tokens` exited 0 and `git status --short` printed no line, so the base build matches the committed outputs.
- `uv run pytest -n 4 tests/design/test_hosted.py tests/design/test_design_spec.py -q` printed `15 passed`.
- `git grep -l 'homepage\.css' -- ':!openspec/changes/archive' ':!CHANGELOG.md'` printed three files: `Makefile`, `docs/DESIGN.md` and `openspec/specs/design-tokens/spec.md`. `git grep -n "homepage"` over `Makefile`, `src/devops_cli/design`, `tests/design`, `docs/DESIGN.md` and `openspec/specs/design-tokens/spec.md` printed 29 lines.
- `docs/adr/0039-homepage-is-the-cluster-start-page.md:2` has `status: accepted`, `:9` has `# Homepage is the cluster start page` and `:25` has `- **Homepage**: chosen.`. `git ls-tree --name-only origin/main docs/adr/` prints `0079-public-routes-bound-a-client-by-time-and-rate.md` as the highest record, so the new record takes `0080`.
- `docs/DESIGN.md:80`, `:358`, `:359` and `:370` name Homepage, `homepage.css` or the start page in the hosted UI rules. Pull request #11015 is open in the snapshot and is not part of `origin/main`; this change changes these rows itself and uses no change of #11015.

Not confirmed: this checkout holds no manifest of dan-petty/homelab and no live cluster was read. The claim that the homelab start page is the Vue page and loads no Homepage bundle comes from `dan-petty/homelab#1491` and the issue evidence. The premise in this repository holds: the bundle, its build, its tests, its specification and ADR 0039 are in force here.

## Existing Tool Considered

The alternatives check of 2026-12-22 in issue #11017 records the verdict `none` and no tool. No open, maintained tool removes a generated stylesheet from a package; the change edits existing files and adds no tool, library or dependency.

Internal code that the change deletes: the Homepage entries of `HostedService`, `HOSTED_UIS` and `_HOSTED_SERVICE_MODES` in `src/devops_cli/design/hosted.py`; the three Homepage build lines of `Makefile`; the six Homepage output and config files `src/devops_cli/design/hosted/homepage.css`, `src/devops_cli/design/hosted/tokens-homepage-light.css`, `src/devops_cli/design/hosted/tokens-homepage-dark.css`, `src/devops_cli/design/css/hosted/homepage.css`, `design/sd/hosted/homepage-light.json` and `design/sd/hosted/homepage-dark.json`; and the Homepage assertions of `tests/design/test_hosted.py`.
