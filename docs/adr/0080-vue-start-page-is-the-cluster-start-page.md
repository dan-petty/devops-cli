---
status: accepted
date: 2026-12-22
decision-makers: [owner]
issue: 11017
supersedes: ["0039"]
body-hash: 87bf100e2df3bed2b49af058bf935edcc83e6c6f5d47da16b0c8dbcf16b54757
---

# The Vue start page is the cluster start page

## Context and Problem Statement

ADR 0039 records Homepage as the cluster start page, and `make design-tokens` builds a Homepage bundle for it through `Makefile:90`, `Makefile:91` and `Makefile:96`. The start page of dan-petty/homelab is a Vue page since `dan-petty/homelab#1491`, and no workload loads the Homepage bundle (#11017). So the project builds, tests and documents a stylesheet with no user.

## Decision Drivers

- The cluster start page is the Vue page of `dan-petty/homelab#1491`.
- One design base serves each artifact of the project.
- A generated stylesheet names its user, or it goes.

## Considered Options

- **The Vue start page of dan-petty/homelab#1491, with no Homepage bundle in devops-cli**: chosen.
- **Keep the Homepage bundle for other Homepage instances**: rejected, because no workload loads it, and `git grep -l 'homepage\.css'` on the base prints only `Makefile`, `docs/DESIGN.md` and `openspec/specs/design-tokens/spec.md`.

## Decision Outcome

Chosen option: "The Vue start page of dan-petty/homelab#1491, with no Homepage bundle in devops-cli", because the cluster start page is the Vue page and no workload loads the bundle.

- The cluster start page is the Vue page of `dan-petty/homelab#1491`, and dan-petty/homelab holds the start page.
- The hand-written styles of the Vue page are the work of `dan-petty/homelab#1979`.
- The design base reaches the page through `devops design export`.
- devops-cli builds no Homepage stylesheet, token layer, Style Dictionary config or token-only map. `HOSTED_UIS` names `argocd` and `gitea` only.

### Consequences

- Good, because no stylesheet has no user, and the design tests and the documents agree with the build.
- Bad, because another Homepage deployment needs a new change to bring the bundle back.

### Confirmation

`tests/design/test_hosted.py` checks the two-service inventory, the rejection of `homepage` and the absence of the six Homepage files. `tests/design/test_design_spec.py` checks that `docs/DESIGN.md` names the Vue start page and no `homepage.css`. `tests/invariants/test_adr_records.py` checks this record.

## More Information

- Issue #11017, and the issues `dan-petty/homelab#1491` and `dan-petty/homelab#1979`.
- Change: `openspec/changes/11017-the-homepage-bundle-has-no-user/`.

## Status History

2026-12-22: Fact out of date: the change is `openspec/changes/archive/2026-12-22-11017-the-homepage-bundle-has-no-user/` (#11017).
