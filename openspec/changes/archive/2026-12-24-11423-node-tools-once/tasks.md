# Tasks

## 1. Pin Style Dictionary only in the devtools image

Kind: configuration. Changes: `package.json`, `package-lock.json`, `.gitignore`, `.github/workflows/design-tokens.yml`, `.github/renovate.json`, `Makefile`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 `package.json` holds no `style-dictionary` and no `typescript`, and `NOT_IN_BUNDLE` names neither
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py -k bundle`
- [x] 1.2 The UI bundle does not change
  - Verification: `$ npm ci --ignore-scripts && make web-ui-check`
- [x] 1.3 The token files do not change
  - Verification: `$ make design-tokens && git diff --exit-code -- docs/assets/css src/devops_cli/design`

## 2. Install only OpenSpec in the images

Kind: configuration. Changes: `Dockerfile`.

- [x] 2.1 The stage `openspec` leaves out the development packages
  - Verification: `$ npm ci --omit=dev --omit=optional --ignore-scripts && node_modules/.bin/openspec --version`

## 3. Correct the documents

Kind: documents. Changes: `ARCHITECTURE.md`, `CONTRIBUTING.md`, `docs/DESIGN.md`, `docs/DEVCONTAINER_USAGE.md`, `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, the status history of ADR 0024 and ADR 0062, two hints in `src/devops_cli/lang/en/messages.py` and three comments below `src/devops_cli/`.

- [x] 3.1 No document names Style Dictionary as a package of `package.json`
  - Verification: `$ ! git grep -n -E 'Style Dictionary (is a|are) devDependenc' -- '*.md' ':!docs/adr' ':!openspec' ':!CHANGELOG.md'`
- [x] 3.2 The generated documents agree with the new texts
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
