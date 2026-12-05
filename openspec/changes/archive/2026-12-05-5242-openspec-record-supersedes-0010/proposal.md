# Proposal: #5242

## Why

ADR 0010 is accepted, and its body contradicts the code (#5242). Its body has 9,120 words. It says that a plan is the first commit of the pull request of its item, but a plan pull request now merges before its code (#8349). It names `tools.lock` and the `devops ci` rows, which #6555 and #8042 deleted. `docs/adr/README.md` says that the next change supersedes a record whose body contradicts the code.

## What Changes

- Add ADR 0056 "OpenSpec changes plan each item" with `kind: tool`, `status: accepted` and the `body-hash` of its body. It writes again each rule and each rejected option of ADR 0010 that stays in force. It adds two rejected options that are new since ADR 0010: a custom plan gate, and an archive job after the merge. It has the section `Leaving the Tool`.
- Set `status: superseded` and `superseded-by: ["0056"]` on ADR 0010, and add its line `Superseded by ADR 0056` to its Status History. The body of ADR 0010 does not change.
- Move each citation of ADR 0010 in `src/`, `tests/`, `.github/`, `.gitignore`, `.pre-commit-config.yaml`, `openspec/config.yaml`, `docs/SDLC.md`, `docs/agent/README.md` and `docs/roadmap/alternatives.md` to ADR 0056, or to #1753 where the text is a measurement of the trial of ADR 0010. The census case of `tests/roadmap/test_roadmap_adr.py` reads ADR 0056.
- Write the new total of tokens in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
- Replace the label `openspec gate` of the hook diagram in `docs/SDLC.md` with `openspec validate`, the name of the check that remains.
- Modify the scenario "An ADR that adopts the tool" of the spec `roadmap-alternatives/verdicts`, so that it names no record.

No code changes behavior: the edits in `src/` are comments and docstrings.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives/verdicts`: the scenario that named ADR 0010 names "an ADR".

## Impact

- The alternatives check reads ADR 0056 and no longer reads ADR 0010. With ADR 0056 accepted, 37 records are in force with 10055 tokens under the cap of 11500, a margin of 1445 tokens. Before, 37 records held 10454 tokens, a margin of 1046 tokens. The entry of ADR 0056 has 264 tokens, and the entry of ADR 0010 had 662.
- `rejects` gives the same answers: OpenSpec is not rejected, and `npx` stays rejected.
- The hash of the decisions changes, so each checked item becomes due again.
- The change fits one pull request.

## Feasibility

- On origin/main edef39b93, `devops openspec check` and the files `src/devops_cli/openspec/gate.py` and `src/devops_cli/openspec/overlap.py` do not exist: #8042 deleted them. So the record does not say that a separate change must delete the gate.
- `npm exec -- openspec archive --help` of the pinned 2.3.0 says that the spec merge of the CLI is in maintenance mode, and it names Fission-AI/OpenSpec#2033.
- `_body_words` of `src/devops_cli/docs/adr_records.py` counts 953 words in the body of ADR 0056. The limit is 1,000.
- `uv run pytest -n 4 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py` checks the record rules and the citations.

## Existing Tool Considered

The record uses the MADR 4 form of `docs/adr/README.md`. `uv run devops docs generate` writes the index row, and the existing tests check the front matter, the body hash, the length limits, the token margin and the citations. The change builds no code, and it deletes no internal code.
