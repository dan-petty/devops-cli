# Design

## Context

See `proposal.md` - Why. The Homepage bundle is in force in this checkout:

- `Makefile:90`, `Makefile:91` and `Makefile:96` build the two Homepage token layers and the bundle `src/devops_cli/design/hosted/homepage.css`.
- `src/devops_cli/design/hosted.py:10`, `:13` and `:17` hold `homepage` in `HostedService`, `HOSTED_UIS` and `_HOSTED_SERVICE_MODES`. `hosted_css` checks `HOSTED_UIS` at `:23` and mode at `:25`.
- Six Homepage files exist: `src/devops_cli/design/hosted/homepage.css`, `src/devops_cli/design/hosted/tokens-homepage-light.css`, `src/devops_cli/design/hosted/tokens-homepage-dark.css`, `src/devops_cli/design/css/hosted/homepage.css`, `design/sd/hosted/homepage-light.json` and `design/sd/hosted/homepage-dark.json`.
- `tests/design/test_hosted.py:18`, `:50-59` and `:71` assert the Homepage bundle. `tests/design/test_contrast.py:59` and `tests/design/test_tokens.py:125` loop over `HOSTED_UIS`, so they read only the services in that tuple.
- `docs/DESIGN.md:80`, `:358`, `:359` and `:370` name Homepage, `homepage.css` or the start page in the hosted UI rules. `openspec/specs/design-tokens/spec.md:52-75` describes the Homepage bundle.
- `docs/adr/0039-homepage-is-the-cluster-start-page.md:2` has `status: accepted`, `:9` has `# Homepage is the cluster start page` and `:25` has `- **Homepage**: chosen.`.

The probe of 2026-12-22 (`uv run python`) printed `HOSTED_UIS: ('argocd', 'gitea', 'homepage')`, `modes: {'argocd': ('light', 'dark', 'auto'), 'gitea': ('auto',), 'homepage': ('auto',)}` and `hosted_css("homepage")` returned 10160 bytes with `html.dark {` and `.service-card`. `make design-tokens` exited 0 with no diff, and `uv run pytest -n 4 tests/design/test_hosted.py tests/design/test_design_spec.py -q` printed `15 passed`.

## Goals / Non-Goals

**Goals:**

- Remove the Homepage bundle, its token layers, its map, its Style Dictionary configs and its build lines.
- Make `HOSTED_UIS` and `_HOSTED_SERVICE_MODES` name only `argocd` and `gitea`, and make `hosted_css("homepage")` raise `ValidationError`.
- Supersede ADR 0039 with ADR 0080, which records the Vue start page of `dan-petty/homelab#1491`.
- Make `docs/DESIGN.md` name the Vue start page, state that homelab does not use Homepage, and name no `homepage.css`.
- Encode the two-service inventory and the design spec rule in the `design-tokens` spec delta.

**Non-Goals:**

- Implement, style or deploy the Vue start page in this repository or in dan-petty/homelab.
- Delete `devops design export` or change the design base tokens.
- Change the Argo CD or Gitea bundles, their maps, their token layers or their tests.
- Add a tool, a library or a dependency.

## Decisions

### D1. Delete the Homepage files and the `homepage` entries of the hosted UI inventory

Delete `design/sd/hosted/homepage-light.json`, `design/sd/hosted/homepage-dark.json`, `src/devops_cli/design/css/hosted/homepage.css`, `src/devops_cli/design/hosted/homepage.css`, `src/devops_cli/design/hosted/tokens-homepage-light.css` and `src/devops_cli/design/hosted/tokens-homepage-dark.css`. Delete the three Homepage lines of `Makefile` (`:90`, `:91`, `:96`).

In `src/devops_cli/design/hosted.py`, set `HostedService = Literal["argocd", "gitea"]`, set `HOSTED_UIS = ("argocd", "gitea")` at `:13`, and delete the `"homepage": ("auto",),` entry at `:17`. Keep `hosted_css` as it is. `homepage` is then not in `HOSTED_UIS`, so the check at `:23` and the raise at `:24` give `ValidationError` with `Unsupported hosted UI service: 'homepage'`. The probe of the base shows that `hosted_css("homepage")` returned a 10160-byte bundle before this change.

### D2. Change the design tests at the edges the new inventory creates

In `tests/design/test_hosted.py`, change the assertion at `:18` to `HOSTED_UIS == ("argocd", "gitea")`, delete the `homepage_auto` block at `:50-59`, change the docstring at `:17` to name Argo CD and Gitea only, and delete `"homepage"` from the loop at `:71`. Import `_HOSTED_SERVICE_MODES` from `devops_cli.design.hosted` and assert that `"homepage"` is not a key. Assert that `hosted_css("homepage")` raises `ValidationError` with a variable of type `Any`, as the existing `bad_service` at `tests/design/test_hosted.py:65` does, so mypy accepts the call. Add `test_homepage_files_and_configs_are_absent` for the six paths, using `PACKAGE_DESIGN_DIR` from `tests.support.design_tokens` and `REPO_ROOT` from `tests.support.paths`.

Keep `tests/design/test_contrast.py` and `tests/design/test_tokens.py` unchanged: both loop over `HOSTED_UIS` (`:59` and `:125`), so after D1 they check `argocd` and `gitea` only. The `@pytest.mark.browser` case of `tests/design/test_hosted.py` stays.

### D3. Supersede ADR 0039 with ADR 0080

Write the new record at `docs/adr/0080-vue-start-page-is-the-cluster-start-page.md`, titled `The Vue start page is the cluster start page` (9 words). The slug `vue-start-page-is-the-cluster-start-page` has 40 characters. `docs/adr/README.md:81-83` gives the limits of 1,000 body words, 10 title words and 60 slug characters, and `origin/main` holds ADR 0079 as the highest record.

Front matter of ADR 0080:

- `status: accepted`, `date` as the day of the merge, `decision-makers: [owner]`, `issue: 11017`, `supersedes: ["0039"]` and `body-hash`.
- The body states the Vue start page of `dan-petty/homelab#1491`, the removal of the Homepage bundle from devops-cli, the hand-written styles item `dan-petty/homelab#1979` and the design base through `devops design export`.
- `## Considered Options` has one chosen option and one rejected option: keep the bundle for other Homepage instances, rejected because no workload loads it (`git grep -l 'homepage\.css'` on the base prints only `Makefile`, `docs/DESIGN.md` and `openspec/specs/design-tokens/spec.md`).
- `### Confirmation` names `tests/design/test_hosted.py`, `tests/design/test_design_spec.py` and `tests/invariants/test_adr_records.py`.
- `## More Information` names issue #11017 and the issues `dan-petty/homelab#1491` and `dan-petty/homelab#1979`.

ADR 0039 keeps its body and `body-hash` byte for byte. Change `status` at `:2` to `superseded`, add `superseded-by: ["0080"]`, and add the last line of `## Status History`: `<merge date>: Superseded by ADR 0080.`. The line has 5 words after its date. `docs/adr/README.md:55` and `src/devops_cli/docs/adr_records.py:206-214` show that a body edit fails the hash test, and `docs/adr/README.md:44` allows `status: accepted` and `body-hash` in the pull request that archives the change. `uv run devops docs generate` writes the index rows of both records into `docs/adr/README.md`.

### D4. Change the design spec and its test

In `docs/DESIGN.md`:

- Line 80: delete `, including the start page map \`src/devops_cli/design/css/hosted/homepage.css\` (#8882)` so the bullet ends `The hook \`ast-grep-scan\` scans both trees.`.
- Line 358, the `Start page` row: write `| Start page | The start page is the Vue start page in dan-petty/homelab (\`dan-petty/homelab#1491\`). Homelab does not use Homepage. The design base reaches the page through \`devops design export\` (\`dan-petty/homelab#1979\`). | #11017 |`.
- Line 359, the `Hosted service UIs` row: delete `, and \`homepage.css\` for the start page` from the bundle list, and change `(Gitea and the start page)` to `(Gitea)`.
- Line 370, the section intro: change `for Gitea and the start page` to `for Gitea`.

Add `test_the_design_spec_names_the_vue_start_page_and_no_homepage_stylesheet` to `tests/design/test_design_spec.py`. It reads `DESIGN_SPEC`, takes the target table with header `["Target", "Rules", "Item"]` through `tables(DESIGN_SPEC)`, and asserts that the `Start page` rules cell holds `Vue start page`, `dan-petty/homelab#1491` and `Homelab does not use Homepage`; that the `Hosted service UIs` rules cell holds `argocd.css` and `gitea.css` and no `homepage`; and that the whole text holds no `homepage.css`.

### D5. Change the `design-tokens` spec through its delta

The delta `specs/design-tokens/spec.md` modifies `Contrast and token-only maps for hosted service UIs` to name only the `argocd` and `gitea` maps. It removes `Hosted service UI token stylesheets`, because OpenSpec refuses a MODIFIED block that drops a scenario, and adds `Hosted service UI bundles for Argo CD and Gitea` with the two-service bundle rules and scenarios. It also adds three requirements: the two-service inventory and the `ValidationError` for `homepage`; the absence of the Homepage files and build output; and the Vue start page rule of `docs/DESIGN.md`. The capability holds 22 requirements on `origin/main`. The delta removes one requirement and adds four, so the capability holds 25, below the limit of 80. `uv run devops openspec archive 11017-the-homepage-bundle-has-no-user` applies the delta as the last commit of the pull request.

## Rejected alternatives

- **Keep the Homepage bundle for other Homepage instances.** `git grep -l 'homepage\.css'` on the base prints only `Makefile`, `docs/DESIGN.md` and `openspec/specs/design-tokens/spec.md`; `git grep -n 'hosted_css' -- src/` prints only its definition at `src/devops_cli/design/hosted.py:21`, its import and export at `src/devops_cli/design/__init__.py:18` and `:122`, and the tests. No manifest in this checkout names `homepage.css` or `custom.css`, and the issue evidence records no gethomepage workload in dan-petty/homelab. A bundle with no user adds build, test and document cost.
- **Amend ADR 0039 in place.** `docs/adr/README.md:55` says an edit of the body in place fails `body-hash`, and `src/devops_cli/docs/adr_records.py:214` reports `the body changed after acceptance`. The record would also hide the history of the decision. A superseding record keeps the old text and records the Vue start page.
- **Keep the stylesheet and state that other Homepage instances use it.** No deployed instance exists in the evidence, and an unnamed possible user does not meet the acceptance rule that a stylesheet names its user or goes. The Vue start page uses its own styles (`dan-petty/homelab#1979`) and takes the design base through `devops design export`.
- **Put the design spec check in a new capability.** `openspec list --specs` shows `design-tokens` holds the hosted UI and design spec requirements (`openspec/specs/design-tokens/spec.md:51-87`), so the delta belongs to that capability.

## Risks / Trade-offs

- **Pull request #11015 changes many of the same files.** The snapshot shows #11015 is open, not merged on `origin/main`; its files include `docs/DESIGN.md`, `tests/design/test_hosted.py`, `tests/design/test_contrast.py`, `openspec/specs/design-tokens/spec.md` and the Homepage maps. Whichever pull request merges second must rebase. This change uses no change of #11015 and keeps the Argo CD and Gitea interiors unchanged. → Mitigation: rebase on `origin/main`, keep the Argo CD/Gitea changes of the first merge, and remove only the Homepage map and its tests.
- **The removal gives the Vue start page no styles on its own.** The homelab item `dan-petty/homelab#1979` holds the hand-written styles of the Vue page. → Mitigation: the design spec row names `devops design export` as the route for the design base; this change does not edit dan-petty/homelab.
- **The new ADR can change the alternatives-check token count.** `docs/adr/README.md` "Length" gives the token cap and headroom rule. → Mitigation: keep the new ADR short (well under 1,000 words), update the comment at `src/devops_cli/config/constants.py:4251` to match the in-force count and newest ADR option tokens, and run `tests/invariants/test_adr_records.py` plus `tests/roadmap/test_roadmap_adr.py`.

## Migration Plan

1. Merge the change. The token build and the design tests use the two-service inventory after the merge.
2. Rollback is a revert of the merge commit, which restores the six Homepage files and the three `Makefile` lines.
3. The pull request archives the change as its last commit with `uv run devops openspec archive 11017-the-homepage-bundle-has-no-user`.

## Open Questions

- Which pull request merges first, #11015 or this change? The implementation must rebase on `origin/main` in either order. The answer changes no requirement, no task and no file of this plan.
