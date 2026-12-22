# Design

## Decisions

### 1. One target writes all packaged web assets
`make web-ui` writes the bundle and the Chart.js copy, and `make web-ui-check` compares the folder that holds both. The step, the annotation and the documents keep one command. The step adds no install, because `npm ci --ignore-scripts` installs `chart.js` already.

### 2. The version comes from a file of the same target
The package has no `package.json` at run time. The published path is a cache key, so the version must follow the file. The target writes the version of the installed package to `vendor/chart.js.version`, and `assets.py` reads this one line. A Renovate update thus needs no edit of a Python file.

### 3. `chart.js` gets the prefix of a release
Each update of `chart.js` changes the packaged version, so it always changes runtime data. The contract test no longer has a reason to leave it out.

## Rejected alternatives

- **Read the version from the banner of the copy.** It needs a pattern at each import, and it depends on a comment of the upstream build.
- **Put the version in the folder name of the copy.** It needs no second file, but each update moves the file, and the code must search the folder.
- **A contract test that compares the pin with the version.** It finds a wrong version and not a wrong file.
- **Build Chart.js into the bundle.** The docs site loads the same bundle and shows no chart, so each page would load more code.
