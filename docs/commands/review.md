# `devops review`

AI-powered code review and security audits.

```bash
devops review [OPTIONS] COMMAND [ARGS]...
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--explain`, `-e` | `boolean` | - | Explain the review stages, severity levels and terms. |

## Commands

## `devops review path`

**Review source files directly (no git required).**

```bash
devops review path [OPTIONS] <targets>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<targets>` | `path` | No | File(s) or directory(ies) to review. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--pattern`, `-g` | `string` | `*` | Glob pattern for matching files. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |
| `--summary`, `-s` | `boolean` | - | Has no effect: every review runs the staged pipeline, which does not read it. |
| `--full` | `boolean` | - | Print the whole report to the terminal: every finding with its details, every dependency and every network reference. By default the terminal lists CRITICAL to MEDIUM findings, with details for CRITICAL and HIGH, and gives LOW and INFO findings, dependencies and network references one line each that points at review.md. |
| `--explain`, `-e` | `boolean` | - | Explain the review stages, severity levels and terms. |
| `--no-pre-analysis` | `boolean` | - | Disable pre-analysis and metadata refresh. |
| `--pre-analysis-only` | `boolean` | - | Run pre-analysis only and skip subsequent stages. |
| `--no-static-scan` | `boolean` | - | Disable the static scan: the security analyzers and the Ruff, mypy and complexity evidence. |
| `--static-scan-only` | `boolean` | - | Run static scanning only and skip subsequent stages. |
| `--no-group-analysis` | `boolean` | - | Disable model-driven group analysis. |
| `--no-reporting` | `boolean` | - | Disable consolidated report generation; the review keeps no session. |
| `--reporting-only` | `boolean` | - | Run report generation only. |
| `--no-cache` | `boolean` | - | Bypass LLM response cache and force fresh inference. |
| `--force`, `-f` | `boolean` | - | Force fresh review execution without cache. |
| `--append-cache` | `boolean` | - | Append cached response to the LLM prompt as context instead of using it directly as the final response. |
| `--watch`, `-w` | `boolean` | - | Continuously watch target paths for changes and review only the changed files. |
| `--debounce-ms` | `integer` | `500` | Debounce window in milliseconds for filesystem watcher. |
| `--concurrency`, `-c` | `integer` | - | Max concurrent workers for parallel review. Through the gateway it is capped at the gateway's backend slots. |
| `--parallel` / `--no-parallel` | `boolean` | `True` | Execute multi-file review stages concurrently using async worker pool. |
| `--logfire` / `--no-logfire` | `boolean` | - | Turn the local Logfire SDK on or off for the agent spans. Its spans go to the collector, never to Logfire's cloud. |

---

## `devops review branch`

**Review a git branch diff.**

```bash
devops review branch [OPTIONS] <branch_name>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<branch_name>` | `string` | No | Branch to review (default: current branch). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--base`, `-b` | `string` | `main` | Base git branch to diff against (default: main). |
| `--repo` | `path` | `.` | Repository root directory (default: current directory). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |
| `--summary`, `-s` | `boolean` | - | Has no effect: every review runs the staged pipeline, which does not read it. |
| `--full` | `boolean` | - | Print the whole report to the terminal: every finding with its details, every dependency and every network reference. By default the terminal lists CRITICAL to MEDIUM findings, with details for CRITICAL and HIGH, and gives LOW and INFO findings, dependencies and network references one line each that points at review.md. |
| `--explain`, `-e` | `boolean` | - | Explain the review stages, severity levels and terms. |
| `--no-pre-analysis` | `boolean` | - | Disable pre-analysis and metadata refresh. |
| `--pre-analysis-only` | `boolean` | - | Run pre-analysis only and skip subsequent stages. |
| `--no-static-scan` | `boolean` | - | Disable the static scan: the security analyzers and the Ruff, mypy and complexity evidence. |
| `--static-scan-only` | `boolean` | - | Run static scanning only and skip subsequent stages. |
| `--no-group-analysis` | `boolean` | - | Disable model-driven group analysis. |
| `--no-reporting` | `boolean` | - | Disable consolidated report generation; the review keeps no session. |
| `--reporting-only` | `boolean` | - | Run report generation only. |
| `--no-cache` | `boolean` | - | Bypass LLM response cache and force fresh inference. |
| `--force`, `-f` | `boolean` | - | Force fresh review execution without cache. |
| `--append-cache` | `boolean` | - | Append cached response to the LLM prompt as context instead of using it directly as the final response. |
| `--concurrency`, `-c` | `integer` | - | Max concurrent workers for parallel review. Through the gateway it is capped at the gateway's backend slots. |
| `--parallel` / `--no-parallel` | `boolean` | `True` | Execute multi-file review stages concurrently using async worker pool. |
| `--logfire` / `--no-logfire` | `boolean` | - | Turn the local Logfire SDK on or off for the agent spans. Its spans go to the collector, never to Logfire's cloud. |

---

## `devops review pr`

**Review a GitHub pull request.**

```bash
devops review pr [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-r` | `string` | - | Target repository in OWNER/REPO format. |
| `--post` | `boolean` | - | Post the review as one comment on the GitHub PR for its head commit. A rerun on the same head edits that comment, and a new head gets a new comment. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |
| `--summary`, `-s` | `boolean` | - | Has no effect: every review runs the staged pipeline, which does not read it. |
| `--full` | `boolean` | - | Print the whole report to the terminal: every finding with its details, every dependency and every network reference. By default the terminal lists CRITICAL to MEDIUM findings, with details for CRITICAL and HIGH, and gives LOW and INFO findings, dependencies and network references one line each that points at review.md. |
| `--explain`, `-e` | `boolean` | - | Explain the review stages, severity levels and terms. |
| `--no-pre-analysis` | `boolean` | - | Disable pre-analysis and metadata refresh. |
| `--pre-analysis-only` | `boolean` | - | Run pre-analysis only and skip subsequent stages. |
| `--no-static-scan` | `boolean` | - | Disable the static scan: the security analyzers and the Ruff, mypy and complexity evidence. |
| `--static-scan-only` | `boolean` | - | Run static scanning only and skip subsequent stages. |
| `--no-group-analysis` | `boolean` | - | Disable model-driven group analysis. |
| `--no-reporting` | `boolean` | - | Disable consolidated report generation; the review keeps no session. |
| `--reporting-only` | `boolean` | - | Run report generation only. |
| `--no-cache` | `boolean` | - | Bypass LLM response cache and force fresh inference. |
| `--force`, `-f` | `boolean` | - | Force fresh review execution without cache. |
| `--append-cache` | `boolean` | - | Append cached response to the LLM prompt as context instead of using it directly as the final response. |
| `--concurrency`, `-c` | `integer` | - | Max concurrent workers for parallel review. Through the gateway it is capped at the gateway's backend slots. |
| `--parallel` / `--no-parallel` | `boolean` | `True` | Execute multi-file review stages concurrently using async worker pool. |
| `--logfire` / `--no-logfire` | `boolean` | - | Turn the local Logfire SDK on or off for the agent spans. Its spans go to the collector, never to Logfire's cloud. |

---

## `devops review findings`

**Inspect structured findings for a review session.**

Inspect structured findings for a review session.

Each finding keeps its number, its place in findings.json, whatever filter the list
applies, and `devops review verify --index` takes that number. With `--candidates` the list
is candidates.json: every finding the review raised, the ones verification invalidated
included, numbered for `devops review verify --candidate`.

```bash
devops review findings [OPTIONS] <session>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<session>` | `string` | No | Session ID or substring (default: latest). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--session`, `-s` | `string` | - | Session ID or substring (default: latest). |
| `--status` | `string` | - | Filter by status: VERIFIED | UNVERIFIED | INVALIDATED | MITIGATED. |
| `--unverified` | `boolean` | - | Show unverified findings only. |
| `--invalidated` | `boolean` | - | Show INVALIDATED findings only; add --candidates to look among every finding the review raised. |
| `--verified` | `boolean` | - | Show verified findings only. |
| `--mitigated` | `boolean` | - | Filter findings by MITIGATED status |
| `--candidates` | `boolean` | - | List candidates.json: every finding the review raised, reported or not. |
| `--severity` | `string` | - | Show only findings of this severity: CRITICAL, HIGH, MEDIUM, LOW or INFO (repeatable). |
| `--details`, `-d` | `boolean` | - | Display full finding descriptions and fix recommendations. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review verify`

**Record a person's verdict on a review finding or candidate.**

Record a person's verdict on a review finding or candidate.

Name one finding: `--index` takes the number `devops review findings` shows, `--title` a
substring of exactly one title, and `--candidate` the number `review findings --candidates`
shows. There is no default verdict, so `--status` is required. A candidate given VERIFIED
or MITIGATED moves into findings.json, unless findings.json already reports its defect under
another title: give that finding the verdict instead.

A verdict on a finding in findings.json is recorded on the candidate it reports too, and a
verdict on a candidate on its copy in findings.json, so both lists agree. When that copy also
reports another candidate of the same persona, title, location and description, give the
verdict to the copy with `--index`. Verdicts given on one session at once take turns.

The verdict is a label on the session's files and ranks review history; later reviews do not
learn from it. To stop a false positive coming back, add a `[[suppressions]]` entry with a
reason and an expiry to `.devops/review.toml`.

```bash
devops review verify [OPTIONS] <session>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<session>` | `string` | No | Session ID or substring (default: latest). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--session`, `-s` | `string` | - | Session ID or substring (default: latest). |
| `--index`, `-i` | `integer` | - | Number `review findings` shows for the finding: its place in findings.json, whatever filter the list applied. |
| `--title`, `-t` | `string` | - | Substring of exactly one finding title in findings.json. |
| `--candidate` | `integer` | - | Number `review findings --candidates` shows; a VERIFIED or MITIGATED verdict moves the candidate into findings.json. |
| `--status` | `string` | - | Verdict to record (required): VERIFIED | INVALIDATED | MITIGATED | UNVERIFIED. |
| `--reason`, `-r` | `string` | `` | Explanation or justification for the status change. |

---

## `devops review intake`

**Hand the qualifying findings of a session on merged code to roadmap intake, one candidate for each finding. A finding that an issue already carries is left out.**

```bash
devops review intake [OPTIONS] <session>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<session>` | `string` | No | Session ID or substring (default: latest). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Repository to file the items in, as owner/name (default: the origin of this checkout). |
| `--dry-run` | `boolean` | - | Make no request and call no model: print the candidates, the issue search and the requests intake makes for each candidate. |
| `--plan` | `boolean` | - | Read GitHub and call the model for each candidate, and write nothing. The default. |
| `--confirm` | `boolean` | - | File and place each candidate as roadmap intake does. |

---

## `devops review stats`

**Compute and display review accuracy statistics across saved sessions.**

```bash
devops review stats [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--reviews-dir` | `path` | - | Directory containing review sessions. |

---

## `devops review benchmark`

**Review the same files several times and report median time, LLM calls, tokens and backend busy share per stage.**

```bash
devops review benchmark [OPTIONS] <targets>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<targets>` | `path` | Yes | File(s) or directory(ies) to review on every run; keep them fixed to compare benchmarks. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--runs`, `-n` | `integer` | `3` | Number of reviews to run; the report takes medians across them. |
| `--pattern`, `-g` | `string` | `*` | Glob pattern for matching files. |
| `--no-pre-analysis` | `boolean` | - | Disable pre-analysis and metadata refresh. |
| `--no-static-scan` | `boolean` | - | Disable the static scan: the security analyzers and the Ruff, mypy and complexity evidence. |
| `--concurrency`, `-c` | `integer` | - | Max concurrent workers for parallel review. Through the gateway it is capped at the gateway's backend slots. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review score`

**Score saved review sessions against a label file: precision, recall and stability, each with its n.**

```bash
devops review score [OPTIONS] <sessions>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<sessions>` | `path` | No | Review session directories to score. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--labels` | `path` | - | Label file: the labelled inputs, the row map of each mapped session and the labels, such as tests/fixtures/review_labels/labels.json. |
| `--materialise-golden` | `path` | - | Write the label file's golden set into this directory as a git repository with one fixed commit, for a path review, and list the defects no tool can express. Takes no sessions. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Output findings or metrics as JSON. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review export-feedback`

**Append review verdicts to the JSONL feedback dataset, which `devops ai prompt-eval` reads.**

Append review verdicts to the JSONL feedback dataset, which `devops ai prompt-eval` reads.

Each session's findings.json and candidates.json are read, and only the findings whose
verdict the dataset does not hold yet are appended. An export that finds none leaves the
dataset as it was. Without --status only INVALIDATED verdicts are exported. The dataset
changes no prompt and no later review.

A subject reviewed more than once is exported once: its sessions share their findings by
fingerprint v2. Each finding has the newest verdict a person gave it in any of those
sessions, or else the verdict of the session that review history counts. --status selects
by that verdict. A session that records no subject, and a finding with no fingerprint v2,
are exported on their own.

```bash
devops review export-feedback [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--output`, `-o` | `path` | - | JSONL dataset to append to (default: the configured data.feedback_dataset_path). |
| `--reviews-dir` | `path` | - | Directory containing review sessions. |
| `--status`, `-s` | `string` | `INVALIDATED` | Finding status to export: INVALIDATED, VERIFIED, MITIGATED, or ALL. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review fetch-databases`

**Fetch the osv-scanner and Trivy databases that a review binds read-only. The sandbox of a review has no network, so this is the one step that fetches them. Run it again when a review reports a coverage gap that names it.**

```bash
devops review fetch-databases [OPTIONS] <path>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<path>` | `path` | No | The tree whose lockfiles name the osv-scanner ecosystems to fetch. Trivy needs no tree. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review corpus`

```bash
devops review corpus COMMAND [ARGS]...
```

### `devops review corpus generate`

**Copy source files with one known defect injected into each, and record where.**

```bash
devops review corpus generate [OPTIONS] <sources>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<sources>` | `path` | Yes | Clean file(s) or directory(ies) to inject defects into; each becomes a folder of the corpus. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--out`, `-o` | `path` | - | Corpus directory to create (default: corpora/\<source\>-\<seed\> under the reviews directory). |
| `--seed` | `integer` | `1` | Seed choosing each file's defect; the same seed and files give the same corpus. |
| `--pattern`, `-g` | `string` | `*` | Glob pattern for matching files. |
| `--template`, `-t` | `string` | - | Defect template to inject (repeatable; default: all). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops review corpus score`

**Score one arm of reviews of a corpus: which injected defects each run found, and what verification kept.**

```bash
devops review corpus score [OPTIONS] <corpus_dir>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<corpus_dir>` | `path` | Yes | Corpus directory created by `devops review corpus generate`. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--session`, `-s` | `string` | - | Review session to score (repeatable; default: the latest review of the corpus). The sessions must have run the same review prompts. |
| `--runs`, `-n` | `integer` | - | Score the latest N reviews of the corpus together as one arm: how many runs found each injection, and each figure's mean and range across the runs. Refused with --session. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--json` | `boolean` | - | Output findings or metrics as JSON. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review samples`

```bash
devops review samples COMMAND [ARGS]...
```

### `devops review samples list`

**List the sample catalog, and whether each sample is fetched at its commit.**

```bash
devops review samples list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--category`, `-c` | `choice (python|typescript-javascript|go|rust|java|csharp-dotnet|c-cpp|terraform|kubernetes-helm|dockerfile|shell|documentation)` | - | Only samples of this category (repeatable). |

### `devops review samples fetch`

**Fetch samples at their pinned commits, verifying commit, licence files and paths.**

```bash
devops review samples fetch [OPTIONS] <names>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<names>` | `string` | No | Sample(s) to fetch (default: every sample, or every one in --category). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--category`, `-c` | `choice (python|typescript-javascript|go|rust|java|csharp-dotnet|c-cpp|terraform|kubernetes-helm|dockerfile|shell|documentation)` | - | Only samples of this category (repeatable). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops review samples validate`

**Run devops ai tooling over fetched samples and save a JSON report per category.**

```bash
devops review samples validate [OPTIONS] <names>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<names>` | `string` | No | Sample(s) to validate (default: every sample, or every one in --category). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--category`, `-c` | `choice (python|typescript-javascript|go|rust|java|csharp-dotnet|c-cpp|terraform|kubernetes-helm|dockerfile|shell|documentation)` | - | Only samples of this category (repeatable). |
| `--review` | `boolean` | - | Also review each category's synthetic defect corpus and score it (calls the configured LLM). |
| `--seed` | `integer` | `1` | Seed choosing each file's defect; the same seed and files give the same corpus. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review templates`

```bash
devops review templates COMMAND [ARGS]...
```

### `devops review templates list`

**List registered synthetic defect templates and their supported languages.**

```bash
devops review templates list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--format`, `-f` | `string` | `table` | Output format: table or json. |

### `devops review templates sweep`

**Sweep synthetic defect templates over sample repositories, validating syntax and comment isolation.**

```bash
devops review templates sweep [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `string` | - | Specific defect template(s) to check (default: all registered templates). |
| `--category`, `-c` | `choice (python|typescript-javascript|go|rust|java|csharp-dotnet|c-cpp|terraform|kubernetes-helm|dockerfile|shell|documentation)` | - | Only samples of this category (repeatable). |
| `--sample`, `-s` | `string` | - | Specific sample name(s) to check. |
| `--save` / `--no-save` | `boolean` | `True` | Save sweep results into the evaluation run store (default: true). |
| `--format`, `-f` | `string` | `table` | Output format: table or json. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops review templates check`

**Sweep synthetic defect templates over sample repositories, validating syntax and comment isolation.**

```bash
devops review templates check [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--template`, `-t` | `string` | - | Specific defect template(s) to check (default: all registered templates). |
| `--category`, `-c` | `choice (python|typescript-javascript|go|rust|java|csharp-dotnet|c-cpp|terraform|kubernetes-helm|dockerfile|shell|documentation)` | - | Only samples of this category (repeatable). |
| `--sample`, `-s` | `string` | - | Specific sample name(s) to check. |
| `--save` / `--no-save` | `boolean` | `True` | Save sweep results into the evaluation run store (default: true). |
| `--format`, `-f` | `string` | `table` | Output format: table or json. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops review rules`

```bash
devops review rules COMMAND [ARGS]...
```

### `devops review rules test`

**Run `semgrep --test` on the review rule pack and write or check `rules.lock` (#1145).**

```bash
devops review rules test [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--rules-dir` | `path` | - | Rule pack directory containing `<rule>.yaml`, `<rule>.test.yaml`, and `rules.lock`. |
| `--check` | `boolean` | - | Verify that `rules.lock` matches the tested rules, without writing it. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |

### `devops review rules fetch`

**Download a Semgrep registry ruleset into the user data root unless the cached one is current (#1144).**

Download a Semgrep registry ruleset into the user data root unless the cached one is current (#1144).

This is the one step that reaches the registry, and a review never runs it. A review,
`devops scan sast`, `devops scan report` and the agent tool read the cached ruleset offline.

```bash
devops review rules fetch [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--ruleset` | `string` | `p/default` | Registry id of the ruleset: `p/<pack>`, `r/<rule id>` or `s/<snippet>`. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---
