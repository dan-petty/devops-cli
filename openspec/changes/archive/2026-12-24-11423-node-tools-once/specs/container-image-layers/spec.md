# container-image-layers Specification

## MODIFIED Requirements

### Requirement: The Service image runs OpenSpec of the root lockfile
The `openspec` stage SHALL build FROM the `node` stage, copy `package.json` and `package-lock.json` and run `npm ci --omit=dev --omit=optional --ignore-scripts`. OpenSpec SHALL be the one entry of `dependencies` in `package.json`, so the tree holds OpenSpec at the version of `package-lock.json` and only the packages that it needs. The official Node binary of the `node` stage SHALL run it, because the Service image is on trixie.

#### Scenario: OpenSpec runs in the Service image
- **WHEN** a person runs `docker run --rm --entrypoint openspec <service image> --version`
- **THEN** the command prints the `@fission-ai/openspec` version of `package-lock.json` and exits 0

#### Scenario: The stage holds no Style Dictionary
- **WHEN** a person builds `--target openspec` and lists `node_modules` of `/usr/local/lib/openspec` in the result
- **THEN** the list holds `@fission-ai` and no `style-dictionary`

#### Scenario: The stage holds no package of the UI bundle
- **WHEN** a person builds `--target openspec` and lists `node_modules` of `/usr/local/lib/openspec` in the result
- **THEN** the list holds no `vite`, `vue` or `chart.js`
