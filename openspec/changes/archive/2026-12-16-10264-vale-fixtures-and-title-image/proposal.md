# Proposal: #10264

## Why

The fixtures of the Vale rules, `.vale/styles/STE/*.test.yml`, ran only by hand (#10264). No hook
and no CI job ran `vale test .vale`, so a change of a rule could break a fixture, and the three
defects of #10247 could return unseen.

## What Changes

- `.pre-commit-config.yaml` gets the hook `vale-test` with the entry `vale test .vale`. It runs when
  a changed file is under `.vale/` or is `.vale.ini`, in the stages `pre-commit` and `manual`.
- The `OpenSpec` job of `.github/workflows/ci.yml` runs the same hook over all files when the change
  touches `.vale/` or `.vale.ini`, also for a deletion. It checks out 2 commits, so the first parent
  of the commit gives the change.
- `Static Analysis` skips `vale-test` in `make lint`, because its host has no `vale`.
- The branch gate runs the hook in the group `lint-rest`, over all files. Only comments change in
  `k8s/devops/configmap-branch-gate.yaml`.
- `CONTRIBUTING.md`, `docs/SDLC.md`, `k8s/README.md` and the page of the CI quality gate name the
  hook.
- The change alters CI, a hook and documents, so it has no spec delta.

It fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The requirement `The rules carry fixtures` of `docs-ste-style` stays as it is.

## Impact

- A commit that changes a rule, a fixture or `.vale.ini` needs `vale` on `PATH`. The devtools image
  holds it.
- A commit that only deletes such a file skips the hook. CI finds the failure.
- For a change that touches neither path, the step of the `OpenSpec` job runs `git diff` only, and
  starts no `pre-commit`.
- No path under `src/` changes, apart from one document of the knowledge base. No dependency
  changes.

## Feasibility

- On `origin/main`, `git grep -n 'vale test'` found the command only in `CONTRIBUTING.md`, the spec
  `docs-ste-style` and archived changes. No hook and no workflow ran it.
- `vale --version` prints `vale version 3.31.0` in the devtools image that the `OpenSpec` job names.
  `vale test .vale` exits 0 there with `14 passed, 0 failed`, and exits 1 for a broken fixture.
- The fixtures read `.vale.ini`: without its `TokenIgnores` line, `vale test .vale` reports
  `8 passed, 6 failed`.

## Existing Tool Considered

Vale 3.31.0 runs the fixtures (`vale test`), and pre-commit selects the files and runs the hook. The
change builds no code.
