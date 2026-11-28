# `devops ci`

Run tests, linting, formatting, and type-checks. A run that selects test, security or typecheck first waits for a free gate slot, so the gates of parallel agents take turns. ci.gate_slots sets how many run at once.

```bash
devops ci [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--fix` / `--no-fix` | `boolean` | `True` | Auto-fix lint/format before reporting status. |
| `--check` | `boolean` | - | Run in check-only mode without automatically applying formatting or lint fixes. |
| `--cache` / `--no-cache` | `boolean` | `True` | Reuse a cached verdict when the codebase is unchanged. Results are recorded either way. |
| `--force`, `-f` | `boolean` | - | Bypass CI execution cache and force re-execution of all quality gates. |
| `--only` | `string` | - | Run only the specified check names (test, lint, format, typecheck, audit, security, actionlint, zizmor, docs, uv-check, lockfile, build, outdated, deps, constructs, devcontainer, hadolint, openspec, git, test-settings, bwrap, kube-linter, k8s, test-tree, startup-imports, swallowed-failures, domain, roadmap-eval-commits). Comma-separated or repeated. |
| `--skip` | `string` | - | Skip the specified check names (test, lint, format, typecheck, audit, security, actionlint, zizmor, docs, uv-check, lockfile, build, outdated, deps, constructs, devcontainer, hadolint, openspec, git, test-settings, bwrap, kube-linter, k8s, test-tree, startup-imports, swallowed-failures, domain, roadmap-eval-commits). Comma-separated or repeated. |
| `--shard` | `integer` | `1` | Number of the part of the test suite this run covers, from 1 to --shards. CI runs each part on its own runner. |
| `--shards` | `integer` | `1` | Number of parts the test suite splits into. Above 1, the run covers one part, checks no coverage floor and leaves no cached verdict. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

## Commands

## `devops ci test`

**Run the test suite, or only the tests covering the given source files.**

Run the test suite, or only the tests covering the given source files.

Passing paths narrows the run to the tests that import or conventionally cover them,
which is what makes this usable as a pre-commit hook on staged files.

```bash
devops ci test [OPTIONS] <paths>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<paths>` | `path` | No | Source or test files, or directories of src/ or tests/, to verify. Narrows the run to covering tests; a directory of tests/ runs its test modules. A directory that gives no test, and a path that does not exist, are refused. Omit to run the full suite. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--verbose`, `-v` | `boolean` | - | Enable detailed logging output. |
| `-k` | `string` | - | Filter tests by keyword expression. |
| `-x` | `boolean` | - | Stop after first failure. |
| `-n`, `--numprocesses` | `string` | - | Number of parallel worker processes. Unset, a run narrowed to one target module runs serially with no collection session; across two or more modules it runs serially up to 50 collected tests and on a few workers above them, never more than PYTEST_XDIST_AUTO_NUM_WORKERS, and the full suite on every logical CPU. |
| `--fallback` / `--no-fallback` | `boolean` | `True` | Run the full suite when a changed source has no covering tests, rather than reporting success without verifying it. |
| `--repeat` | `integer` | `0` | Run the selected test files N times, one run after another, each in a shuffled order, with seeds counting up from --seed. Each run uses the workers of -n, or else the workers that a narrowed run of the same files gets, with all tests of one file on one worker. 0 runs them once in file order. Refuses the whole suite. |
| `--seed` | `integer` | - | First shuffle seed for --repeat. Defaults to one derived from HEAD's commit hash; has no effect without --repeat. |
| `--run` | `integer` | - | Number of the one --repeat run to start, from 1 to --repeat, with the seed of that run. CI starts each run on its own runner. Default: all runs, one after another. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci coverage`

**Run pytest with parallel code coverage analysis over src/.**

```bash
devops ci coverage [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--html` | `boolean` | - | Generate HTML coverage report in .data/htmlcov/. |
| `--build-index` | `boolean` | - | Build on-demand coverage reverse index for fast test selection. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci lint`

**Run ruff linter across the project, automatically applying fixes by default.**

```bash
devops ci lint [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--fix` / `--no-fix` | `boolean` | `True` | Auto-fix violations where possible. |
| `--check` | `boolean` | - | Check linting without applying automated fixes. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci format`

**Format codebase with ruff format (or verify in check-only mode with --check).**

```bash
devops ci format [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--check` | `boolean` | - | Check formatting without writing changes to files. |
| `--fix` / `--no-fix` | `boolean` | `True` | Apply formatting changes in-place. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci typecheck`

**Run mypy static type-checker strictly targeting Python 3.14 over src/.**

```bash
devops ci typecheck [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci audit`

**Run uv audit and osv-scanner to check for known package vulnerabilities.**

```bash
devops ci audit [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci security`

**Run bandit static security analysis over src/ at low severity and over tests/ at --severity.**

```bash
devops ci security [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--severity`, `-s` | `string` | `medium` | Minimum severity for tests/ (low, medium, high); src/ is scanned at low. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci actionlint`

**Run actionlint to validate GitHub Actions workflows for syntax and schema errors.**

```bash
devops ci actionlint [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci docs`

**Verify (or update with --fix) that documentation is up to date with CLI commands and configuration.**

```bash
devops ci docs [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--fix` | `boolean` | - | Regenerate the documents with 'devops docs generate' before the check. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci uv-check`

**Run uv check for fast static type checking and project validation.**

```bash
devops ci uv-check [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci lockfile`

**Verify lockfile consistency and freshness via uv lock --check.**

```bash
devops ci lockfile [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci build`

**Build the wheel and the sdist via uv build.**

```bash
devops ci build [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci outdated`

**Display outdated dependencies and packages via uv tree --outdated.**

```bash
devops ci outdated [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci freshness`

**Parse a Renovate JSON file report and export dependency freshness gauges.**

```bash
devops ci freshness [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--report` | `path` | - | Path to the Renovate JSON report (--report-type=file). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci devcontainer`

**Validate devcontainer manifest configuration syntax.**

```bash
devops ci devcontainer [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci deps`

**Validate dependency hygiene and imports via deptry.**

```bash
devops ci deps [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci test-settings`

**Verify test configuration settings and environment variables.**

```bash
devops ci test-settings [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci maintain`

**Run automated toolchain, dependency freshness, and lockfile maintenance checks.**

```bash
devops ci maintain [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--fix` | `boolean` | - | Automatically synchronize dependencies and lockfile. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci mutate`

**Mutation-test functions with mutmut and show each mutant no test killed; never a gate.**

Mutation-test functions with mutmut and show each mutant no test killed; never a gate.

Each surviving mutant is shown with its diff, then the killed, survived, timeout and no-tests counts. There is no score, and the command exits 0 whatever survives. The first run copies the whole source tree into mutants/, mutates it and runs the test suite once, serially, which can take hours; later runs reuse mutants/ and its test stats. `rm -rf mutants` resets it. If none of the selected functions gives mutmut a mutant, as when their bodies are only `...`, mutmut fails with 'nothing matches'; on a first run, only after the test suite has run.

```bash
devops ci mutate [OPTIONS] <paths>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<paths>` | `path` | No | Source files or directories under src/ to mutate: every function in them, or with --changed only the changed ones. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--changed` | `boolean` | - | Mutate the functions the working tree changed since its merge base with --base, untracked files included unless git ignores them. |
| `--base`, `-b` | `string` | `main` | Base git branch to diff against (default: main). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci job-time`

**Fail when the last runs of a CI job average more than the limit. By default, reads the test job of ci.yml over 20 runs, and the jobs Build, Verify and Attest & Tag of the MCP Server and Runner images of release.yml over 10 runs, on main, each at the 360 s limit. An option narrows the run to one check. Reads the job times from GitHub's Actions API: one read serves the checks of one workflow and stops after a fixed count of runs. Fails when any mean is over the limit or a read is short.**

```bash
devops ci job-time [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Repository as owner/name. Default: the origin of the current checkout. |
| `--job` | `string` | - | Name of the check whose time is read, as the Actions API names the job, such as 'Runner Image / Build'. The time is the run time of the job of that name plus the run time of the slowest of its shard jobs named '\<name\> (...)'. Time in the queue is shown but not counted. By default, reads the test job and the six release image jobs. An option narrows the run to one check. |
| `--workflow` | `string` | - | Workflow file that holds the job. |
| `--branch`, `-b` | `string` | - | Branch whose push runs are read. |
| `--runs` | `integer` | - | How many of the last runs the mean covers. |
| `--limit` | `float` | - | Most seconds the mean of the runs may be. Default: the 300 s of AGENTS.md rule 5 and the 60 s of tolerance that the owner allows for the variation of the runners. |
| `--file-issue` | `boolean` | - | When the mean is over the limit, write the report into the body of the open issue of the check, or file one with the priority P0 when none is open. The report replaces the report of the last run, the text of a person stays, and no comment is posted. The search for the open issue reads the line that the command writes in the body of the issue, so a changed title or label files no second issue. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci durations`

**Write the mean seconds of each test module to tests/module_durations.json, from the JUnit reports of the test shards of the last push runs of a workflow on a branch. The split of the test shards weighs each module by these seconds. gh downloads the artifacts of each run. A run whose artifacts GitHub no longer holds is left out.**

```bash
devops ci durations [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Repository as owner/name. Default: the origin of the current checkout. |
| `--workflow` | `string` | `ci.yml` | Workflow file that holds the job. |
| `--branch`, `-b` | `string` | `main` | Branch whose push runs are read. |
| `--runs` | `integer` | `20` | How many of the last runs with an ended Tests & Coverage check to read. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci fail-to-pass`

**Replay added or modified tests against the merge-base tree to prove a defect fix's tests fail unpatched. A changed module under tests/gate/*_checks/ runs its gate row on the base and head trees: a case of that module that fails on base and passes on head proves the fix. A module that only loses checks, and a deleted module, run no gate row. A changed module directly under tests/gate/ runs on the plain base and head trees: a stderr problem line on base that disappears on head proves the fix. A fix that changes no source code and no module under tests/gate/, or only deletes checks, needs no proof.**

```bash
devops ci fail-to-pass [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--base`, `-b` | `string` | `main` | Base git branch to diff against (default: main). |
| `--head` | `string` | `HEAD` | Head git revision supplying the overlaid tests/ tree, the head replay tree and the head tree of a gate row run. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci zizmor`

**Run the zizmor check.**

```bash
devops ci zizmor [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci constructs`

**Run the constructs check.**

```bash
devops ci constructs [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci hadolint`

**Run the hadolint check.**

```bash
devops ci hadolint [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci openspec`

**Run the openspec check.**

```bash
devops ci openspec [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci git`

**Run the git check.**

```bash
devops ci git [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci bwrap`

**Run the bwrap check.**

```bash
devops ci bwrap [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci kube-linter`

**Run the kube-linter check.**

```bash
devops ci kube-linter [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci k8s`

**Run the k8s check.**

```bash
devops ci k8s [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci test-tree`

**Run the test-tree check.**

```bash
devops ci test-tree [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci startup-imports`

**Run the startup-imports check.**

```bash
devops ci startup-imports [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci swallowed-failures`

**Run the swallowed-failures check.**

```bash
devops ci swallowed-failures [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci domain`

**Run the domain check.**

```bash
devops ci domain [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops ci roadmap-eval-commits`

**Run the roadmap-eval-commits check.**

```bash
devops ci roadmap-eval-commits [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---
