# Design

## Decisions

### 1. The packages of the rule
Each package of `package.json` was put back to its previous release in a copy of the repository, and `make web-ui` built the bundle again.

| Package | Bundle changed | In the rule | Reason |
| --- | --- | --- | --- |
| `vue`, `zod`, `@openuidev/vue-lang`, `@hummingbirdui/hummingbird` | yes | yes | `web/src` imports them, so their code is in the bundle. |
| `tailwindcss`, `@tailwindcss/vite` | yes | yes | They write `devops-ui.css`. |
| `vite`, `@vitejs/plugin-vue` | no, for this patch | yes | They compile and minify the bundle, so a release can change each byte. |
| `chart.js` | no | no | It is external to the build. The page loads the vendored copy, which only `make review-assets` writes. |
| `typescript` | no | no | The build is equal without the package. |
| `style-dictionary` | no | no | The build is equal without the package. It writes the token files, which git holds. |
| `@fission-ai/openspec`, `@conventional-commits/parser` | no | no | The build is equal without them. OpenSpec has a prefix rule of its own. |

### 2. A tool update that leaves the bundle as it is also releases
Renovate writes the title before a build exists. A needless patch release costs one changelog line. A `chore` title on a changed bundle fails the required check, and a later title does not reach `main`. So the rule has no condition for Vite and its Vue plugin.

### 3. The rule names packages and not a group
A group takes the prefix of its first update. The preset groups `tailwindcss monorepo` and `vue monorepo` can hold packages of the rule. Each member that `package.json` holds is in the rule, so each first update has the prefix. Lock file maintenance and security fixes have the prefix already.

### 4. A contract test holds the list
The test takes the packages of `package.json` minus a named set with reasons. It fails for a new package with no decision, and for a package of the set that `web/` imports. The imports alone are not sufficient, because Vite also loads optional packages that no file imports, such as a minifier. The test reads names and no version, so an update by Renovate needs no change of the test.

### 5. The bundle is built on the Renovate branch
The rule "do not push to `renovate/*`" has two reasons: no review of the new code, and a title that auto-merge keeps. The bundle is the output of a build, and the required check compares each byte. The title is correct from the start. So the bundle folder is the one exception. A change of `web/` needs its own pull request.

## Rejected alternatives

- **`semanticCommitType: "fix"`.** The preset sets `commitMessagePrefix`, and Renovate then ignores the semantic type.
- **Turn auto-merge off and on again after a new title.** It is a second manual step for each update.
- **One rule for all packages of the npm manager.** It releases updates of development tools that the product does not hold.
- **Renovate `postUpgradeTasks` that builds the bundle.** The owner did not choose this option in #11039.
