# Proposal: #11423

## Why

Two files pin Style Dictionary: `package.json` here and `npm/package.json` of dan-petty/devtools (#11423). The CI job `Design Tokens` runs the copy of the devtools image, 5.8.0 (#8137). The dev container runs the copy of `package.json`, 5.8.1, because its `npm ci` puts it first on `PATH`. So a person builds the token files with one version, and CI checks them with another one. The pin of `package.json` came first, when the CI job ran `npm ci` (#6409). #8137 moved the job to the image and left the pin.

Between 2026-12-06 and 2026-12-24, 40 commits changed `package-lock.json`. 17 of them moved only Style Dictionary or its overrides `glob` and `minimatch`. Each one started three image builds.

The stage `openspec` of the `Dockerfile` promises to keep OpenSpec alone. It deletes only Style Dictionary, so the packages of the UI bundle also go into the Service and MCP server images.

## What Changes

- `package.json` and `package-lock.json` hold no `style-dictionary`, no override of it and no `typescript`. No file of `web/` imports TypeScript, and no command runs it.
- `@fission-ai/openspec` is the one entry of `dependencies`. The packages of the UI bundle stay in `devDependencies`.
- The stage `openspec` runs `npm ci --omit=dev --omit=optional --ignore-scripts`. The steps `npm pkg delete` and `npm prune` go.
- The workflow `design-tokens.yml` no longer starts for a change of `package.json` or `package-lock.json`, because it reads neither.
- The documents name the devtools image as the one source of Style Dictionary.
- The two hints about a missing OpenSpec no longer call it a devDependency.

## Capabilities

- Modified: `container-image-layers` (how the stage `openspec` leaves out the other packages).
- Modified: `ci-dependency-audit` (what the root lockfile pins).

## Impact

- The lockfile goes from 257 to 155 packages. No version changes.
- `node_modules` of the stage `openspec` goes from 91 MB to 23 MB, so the Service image and the MCP server image each lose 68 MB.
- The token build follows the devtools image. `design-tokens.yml` holds that pin and is in its own path list, so an update of the image runs the job.
- A component of `web/` that takes an imported type in `defineProps` needs `typescript` again. The Vue compiler loads it only for that case, and its error names the package. No component has such a type.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `git grep -n style-dictionary -- .github Makefile` shows one caller, `make design-tokens`, which takes the command from `PATH`.
- `make design-tokens` gives the same files with 5.8.0 and with 5.8.1.
- `npm ci --ignore-scripts` with Node 24.24.0 and npm 11.21.3 in a new clone, then `make web-ui-check`: the bundle stays the same.
- `npm ci --omit=dev --omit=optional --ignore-scripts` in the root file system of the pinned Node image: 59 packages, 23 MB, and `openspec --version` prints 2.4.2.
- Not checked: a build of the images with BuildKit, and the full test suite.

## Existing Tool Considered

`npm ci --omit=dev` replaces `npm pkg delete` and `npm prune`. The change makes `package-lock.json` 1,655 lines shorter and adds no code.
