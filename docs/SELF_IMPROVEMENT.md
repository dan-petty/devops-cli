# AI feedback, review, and Self-Improvement loop

This document defines the architecture, operational workflows, and engineering conventions governing the DevOps CLI AI Feedback, Review, and Self-Improvement Loop.

---

## 1. the loop as it runs

This section describes the review and self-improvement loop as the code runs it. Each statement
names the file and line that does what it says, as `path:line`. Lines move as the code changes,
so read an anchor as the place to start looking. Paths under `src/devops_cli/` are written from
there: `ai/review/pipeline.py:2842` is `src/devops_cli/ai/review/pipeline.py`, line 2832.

The review is being redesigned so that findings come from tools and checked facts, and models
only explain and plan ([ADR 0053](adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md)). #1150
deleted the model verifier, the hallucination catalog, the model-claim guards and the mitigations
ledger, and #1151 deleted the persona stage.

```mermaid
flowchart TD
    A["devops review path / branch / pr"] --> B["1. Pre-analysis"]
    B --> C["2. Payloads: static scanners and their admission, dependencies, network references"]
    C --> D["3. Group analysis: bounded model analysis of admitted findings"]
    D --> G["4. Report: findings.json, candidates.json, review.md, profile.json"]
    G --> H["devops review verify: a person's verdict"]
    H --> K["Review history"]
    K --> M["devops review stats, the report's category baseline"]
    H --> N["devops review export-feedback"]
    N --> O["feedback_dataset.jsonl"]
    O --> P["devops ai prompt-eval"]
    S[".devops/review.toml: suppressions, severity caps"] --> C
    S --> L["Suppression warnings: branch and PR reviews, devops pr check-readiness"]
```

### A review

`devops review path`, `branch` and `pr` (`commands/review.py`) all run
`execute_review_workflow` (`ai/review/runner.py`). The analysis client is constructed
only when model stages are enabled (`ReviewStageFlags.needs_model()`), under a profiler,
through four stages:

1. **Pre-analysis** refreshes the metadata of each file under review: its purpose,
   symbols and dependencies, and for a branch or pull request the symbols the diff removed.
   It reads no other file of the checkout. A file whose content hash matches its cached
   metadata reuses that metadata. The stage calls no model.
2. **Payloads** run the static scanners over the files
   (Bandit, KubeLinter, Pluto, Trivy, Gitleaks and Semgrep) and admit
   each candidate: its location must be in the reviewed tree, a
   `[[suppressions]]` entry of `.devops/review.toml` read where the diff starts suppresses it, and
   its path class's `[severity_caps]` entry caps its severity unless a secret scanner reported it. They extract
   dependencies and network references, and look up their advisories and reputations.
3. **Group analysis** (`devops_cli.review.analysis`). Bounded per-group model analysis for admitted
   review findings, grouping findings by enclosing symbol or rule, Kubernetes `(namespace, kind, name)`,
   or package `purl`, grounding each group's single model call in installed-version rule documentation
   and secret-masked code excerpts.
4. **Report**. The session's directory, `<data dir>/reviews/<session id>/`, receives:
   - `findings.json`, the reported findings: VERIFIED, MITIGATED and UNVERIFIED, never INVALIDATED;
   - `candidates.json`, every finding the review raised with its verdict;
   - `review.md` and `profile.json`.

   `findings.json` and `candidates.json` also record the session's `checkout`: the commit of the
   checkout that holds the target, and whether its working tree was clean when the review
   started. A clean path review at a commit that `origin/main` holds is on merged code
   (`devops_cli.review.checkout`, #2415). `devops review intake <session>` hands the qualifying
   findings of such a session to roadmap intake (`devops_cli.review.handoff`, #2420), and
   `devops review path` names that command when it keeps a session of a clean tree that has
   qualifying findings.

   The table of skipped and errored files in `review.md` gives each coverage gap of the review:
   a file that pre-analysis, the admission of a finding or the threat-intelligence lookup could
   not read, or whose payload could not be built. Each row gives the stage and the reason.

   A report with no finding calls the result clean only when a static analyzer ran, no analyzer
   has a gap and no file was skipped. Otherwise `review.md` and the terminal say what the review
   left unchecked. They also say when the review looked up no dependency at OSV.dev and no network
   reference at Shodan or Cloudflare. osv-scanner checks the lock files, and the table of static
   analyzers gives its state.

No model gives a finding its verdict: a tool finding is reported UNVERIFIED
until a person judges it, and `--no-group-analysis` makes zero model calls.

### Verdicts

`devops review verify` records a verdict from a person or an agent and runs nothing (`commands/review.py:1162`). It
names one finding: `devops review verify --index` takes the number `devops review findings` shows, its place in
`findings.json` whatever filter the list applied, and `devops review verify --candidate` the number
`devops review findings --candidates` shows. A candidate given VERIFIED or MITIGATED moves into
`findings.json`, and a verdict on either copy is recorded on both
(`ai/review/adjudication.py:138-178`). When `is_agent_caller()` is true, every non-reset verdict records `verified_by="agent"`; otherwise it records `verified_by="human"`.

### What a verdict teaches

A verdict is a label on its session's files (`ai/review/adjudication.py:1-17`); it teaches later
reviews nothing. It ranks its session in review history: of the sessions that reviewed one
subject, history counts the one with the most human verdicts, the machine's breaking a tie
(`ai/review/history.py:133`). `devops review stats` (`commands/review.py:1332`), the report's
category baseline (`ai/review/category_metrics.py`), and the feedback exporter (`ai/review/exporter.py`)
read that history. An agent verdict counts in neither tier, a second agent check does not promote
it, and only a human verdict is ground truth.

A false positive that recurs is prevented by a commit: a `[[suppressions]]` entry in
`.devops/review.toml` with a rule, a path, a reason and an expiry, the tool's own configuration or
a rule-pack rule. A suppression's `path` is the code its reason holds for, so a branch or pull
request review, and `devops pr check-readiness`, list the unexpired suppressions whose path the
change touches (`review/suppression.py:95-125`, `ai/review/runner.py:2123`,
`perimeter_advisory` in `github/merge_readiness.py`). A rule that no review runs, because none of
its findings on this repository was valid, is left out by the tool's own configuration, by rule id
and with its reason: `_REVIEW_EXCLUDED_CHECKS` in `security/kubelinter.py` and
`_REVIEW_EXCLUDED_RULES` in `security/semgrep.py` (#1024). A scan outside a review runs every rule.

### The feedback dataset

`devops review export-feedback` (`commands/review.py:2566`) appends to one JSONL file,
`.data/feedback_dataset.jsonl` (`data.feedback_dataset_path`; `ai/review/exporter.py`), each
verdict in `findings.json` and `candidates.json` that the file does not hold yet. Without
`--status` it exports the INVALIDATED verdicts only; `--status ALL` exports every verdict. A
record's `verified_by` names its labeller, and only a person's verdict is labelled `human`.

A subject reviewed more than once is exported once (#877). The sessions of one subject share
their findings by fingerprint v2, and each finding is exported with one verdict: the newest
verdict a person gave it in any of those sessions, or else the verdict of the session that review
history counts for the subject. `--status` selects by that verdict, so a verdict that a person
later overturned is not exported. Each record carries its `subject_key` and `fingerprint_v2`. A
session that records no subject is a subject of its own, and a finding with no fingerprint v2 is
matched only in its own session, never by its title or location.

One command reads the dataset: `devops ai prompt-eval` (`commands/ai.py:1868`,
`ai/prompt_eval.py:104`). It counts the recorded INVALIDATED and VERIFIED verdicts of one producer's
findings, per labeller; the deterministic layer it once replayed is gone. Nothing indexes the
dataset for RAG and no prompt is built from it: a prompt changes when someone edits a file under
`ai/tasks/`, which each review's `prompt_digest` records
(`ai/review/profile.py`). Interactive chat personas live under `ai/personas/` (`ai/personas/__init__.py`).

### Where the loop keeps its data

| Data | Default path | Written by | Read by |
| :--- | :--- | :--- | :--- |
| Review sessions | `.data/reviews/<session>/` | each review, and `devops review verify` | `devops review findings`, `verify`, `stats`, `score`, `export-feedback`, `corpus score` |
| Suppressions and severity caps | `.devops/review.toml` | a reviewed commit | every review; `devops pr check-readiness` |
| Feedback dataset | `.data/feedback_dataset.jsonl` | `devops review export-feedback` | `devops ai prompt-eval` |

A relative data path resolves under the main worktree in devops-cli's own repository, and under
`~/.local/share/devops-cli` anywhere else (`core/repo.py`). `DEVOPS_CLI_DATA_DIR` moves the
sessions and the dataset; `.devops/review.toml` is read from the reviewed repository, at the
revision a branch or pull request diff starts from.

### What the loop does not do

These documents said otherwise once; the code does none of it.

- There is no `performance` or `sre` persona, and a review runs no persona and no ensemble:
  #1151 deleted the persona stage.
- `tasks/review.md` has four steps (ground, inspect, falsify, formulate), not five phases.
- `devops review verify` verifies nothing; it records the verdict a person gives.
- No model, criterion or keyword rule gives a finding a verdict, and no verdict teaches a later
  review: there is no learned catalog and no mitigations ledger.
- The feedback dataset reaches no RAG index and no prompt.

### Deterministic mechanical oracles & Closed-Loop feedback inversion

Self-improvement cannot rest on a model agreeing with itself. It needs deterministic oracles and a
feedback loop that changes what it does once the defects are gone:

1. **Reactive remediation**: while invariant violations, failing tests or verified findings
   exist, an agent works on nothing else, with minimal, surgical fixes.
2. **Proactive quality elevation**: once `make lint` and `make test` pass, the agent gives public
   interfaces complete docstrings and type hints. The agent also brings tests to the conventions in
   [`docs/TESTING.md`](TESTING.md).
3. **Continuous self-hardening**: each struggle, failure, inconsistency, bad pattern or useful
   idea becomes an issue through intake (`devops roadmap intake`), and a check that fails when
   the problem returns guards it. A rule goes into the document that owns its subject only when
   no check is possible; [`AGENTS.md`](../AGENTS.md) routes each subject to its document.
   The roadmap lives on GitHub, never in a document
   ([ADR 0042](adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)).

---

## 2. review protocol & guidelines

Interactive personas (`devsecops`, `architect`, `auditor`, `qa`, `pm`, and `challenger`) provide domain-specific perspectives for `devops ai chat`. Automated reviews use [`src/devops_cli/ai/tasks/review.md`](../src/devops_cli/ai/tasks/review.md)
(or a deterministic rule lens from `ai/review/profile.py`). Its protocol has four steps: ground the review in the target,
inspect, falsify before reporting, and formulate (`ai/tasks/review.md:1-3`). The notes below
follow those steps, and the calibration records under step 3 are what each session taught.

### 1. ground the review in the target

- Judge against universal standards (OWASP Top 10, CIS benchmarks, SOLID, DRY) and the target's own conventions (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`); one project's rules are never imposed on another (`ai/tasks/review.md:7`).
- Lockfiles record exact versions. Dependency advisories come from the scanners; a reviewer never cites a CVE or GHSA identifier from memory (`ai/tasks/review.md:8`).
- Distinguish production code from test fixtures, mocks (`tests/`), documentation, or configuration templates (`*.example.*`). A finding about a test itself is a test that cannot fail, while a real credential or a genuine vulnerability in a test file is still a finding. Changelogs, change folders, specs and decision records get no findings.
- The threat model is the project's when its conventions state one. Otherwise `review.md` states the default threat model (`ai/tasks/review.md:36`): network and fetched content, model output, PR and issue text, repositories under review, Kubernetes and cloud API data, server requests and MCP or tool-call arguments are untrusted; the operator, their config, environment and arguments, and values the code builds are trusted. A vulnerability is a path the reviewer can quote: the untrusted source, the sink and the missing check between them. When it cannot quote them, it returns no finding.

### 2. inspect

- `review.md` names what to trace (`ai/tasks/review.md:12-23`): execution flow and resource lifecycles, whether a symbol exists before calling it missing, state after an empty declaration, path containment, egress and SSRF across redirects, repeated expensive work and unbounded untrusted input, bounded error detail, secret hygiene, the language version the project declares, and the review tool's own `<masked-kind>` markers.
- What one project requires goes in its `.devops/review.toml` and project conventions, not in the shared prompts. Examples include read timeouts on HTTP clients, symlink-safe directory walks and error detail bounded to 256 characters.

### 3. falsify before reporting

- Search for what disproves the defect: surrounding guards, upstream sanitizers, lockfile pins, type guards, module exports, caller constraints. Report only what can be seen; when showing the defect needs code the reviewer was not given, there is no finding (`ai/tasks/review.md:25-31`).
- Review and analysis see no catalog of disproved claims. A false positive that recurs is a `.devops/review.toml` suppression with a reason and an expiry.
- Dismiss theoretical or already-mitigated alerts; prioritize high-signal, reproducible flaws.
- **Prefer the cheapest mechanical oracle over model judgement.** Before a finding is reported, ask which existing tool already decides it. A claim of a `None` dereference is decided by `mypy --strict`; a claim of invalid syntax by the parser; a claim that a symbol is missing by reading the module. A model asked to confirm something a tool has already disproved will sometimes confirm it.
- **A finding describes the code as it is now.** Claims that a guard was "removed", "no longer present", or "dropped" must be confirmed against the current file. An assertion about an earlier state, remembered or inferred, is not a finding.

> [!NOTE]
> The calibration records below are preserved as historical record. #1150 deleted the common hallucinations catalog they name; a lesson is now recorded as a `.devops/review.toml` suppression or a rule-pack rule, and candidate-generating persona stages are deleted by #1151.

See [the archived calibration records](agent/archive/calibration-records.md).

### 4. formulate

- Name the failure mechanism, the path to it and the blast radius (`ai/tasks/review.md:35`). Severity follows who can trigger the defect and what it costs. Trusted and untrusted input are what the project's conventions say; where they give no threat model, `review.md` states a default one (`ai/tasks/review.md:36-41`):
  - **CRITICAL**: an untrusted input reaches code execution, credential disclosure, or a write outside its root, and every step can be quoted.
  - **HIGH**: an untrusted input reaches harm under a stated precondition, or normal use corrupts or loses data.
  - **MEDIUM**: wrong behaviour on a path normal use reaches: a crash, an unhandled error, a leak in a long-running process.
  - **LOW**: hardening, defense in depth, a missing guard on trusted input that the project's conventions require. Without that requirement, it is no finding.
- `fix` is replacement code for the cited lines. A fix that says to verify, review or consider, or that matches the current code, means there is no finding.
- `observed_value` is copied exactly from the cited lines, so a mechanical check can find it there.
- Define 1–3 `verification_criteria` that pass only while the defect exists and 1–3 `invalidation_criteria` that pass only when it is absent. An executable check is a `python -c` command that imports the cited code and asserts the outcome; a check that only finds, imports or prints code is written as a sentence with `"executable": false`.
- Review output parses into `Finding` and `ReviewResult` (`ai/review_schema.py`), while the pipeline owns verdicts, criteria execution results, citations, and confidence scores.

---

## 3. Step-by-Step AI agent remediation Workflow

When an AI agent or automated workflow is tasked with addressing review findings, it works in this
order. The commands are the ones that exist; what each one changes is in section 1.

```mermaid
sequenceDiagram
    autonumber
    actor Person as Developer / User
    participant Agent as AI Agent
    participant GH as GitHub Issues
    participant Code as Workspace Code & Tests
    participant Session as Review Session
    participant Dataset as Feedback Dataset

    Person->>Agent: Request review remediation
    Agent->>GH: Hand findings on merged code to intake (devops review intake --confirm)
    Agent->>Session: devops review findings (and --candidates)
    Agent->>Code: Write failing tests from the finding
    Agent->>Code: Fix the cited code
    Agent->>Code: Run the targeted tests, then make lint
    Agent->>GH: Pull request that closes the issue
    Agent->>Session: devops review verify (evaluation verdict)
    Agent->>Dataset: devops review export-feedback --status ALL
```

### Step 1: read the findings

`devops review findings <session>` lists `findings.json`, the reported findings, numbered by their
place in the file (`commands/review.py:923-998`). The list holds VERIFIED, MITIGATED and
UNVERIFIED findings: an UNVERIFIED one was reported without a verdict and needs judging as much as
a VERIFIED one. `--details` prints each finding in full, `--severity` keeps one severity, and
`--candidates` lists `candidates.json`, every finding the review raised, the invalidated ones
included. The terminal summary of a review lists CRITICAL to MEDIUM findings and
only counts LOW and INFO ones (`ai/review/pipeline.py:3706-3729`); `review.md` holds them all.

### Step 2: ground the work in an issue

Every remediation of merged code has a GitHub issue, and roadmap intake files it:

- For a session on merged code, run `devops review intake <session> --plan`, read the plan, then
  run it with `--confirm`. The command refuses a session that is not on merged code and says why:
  not a path review, a working tree with a change, or a commit that `origin/main` does not hold.
- A finding qualifies when admission gave it a fingerprint v2 and no verdict invalidated or
  mitigated it. Each one becomes one candidate, which carries the finding's marker
  (`<!-- devops-review-finding: fingerprint_v2=... -->`). The command leaves out a finding that an
  open issue carries, or one closed as not planned or as a duplicate, so a later review files it
  no second time. A finding whose issue was closed as completed is filed again.
- A `--plan` or `--confirm` run calls the `intake` model one time and embeds one time for each
  finding that no issue carries. `--dry-run` makes no request.
- A finding about the diff of a branch or a pull request is fixed in that pull request, and gets
  no issue.

The pull request that delivers the work plans it as the OpenSpec change
`openspec/changes/<issue>-<slug>/` and archives that change in its last commit.

### Step 3: author regression tests first (Living contract)

Before altering implementation code in `src/`:
- Formulate tests from the finding's claim and its `verification_criteria` and `invalidation_criteria`, and watch them fail.
- Place each test where [`docs/TESTING.md`](TESTING.md) puts it: in the file of the behaviour it pins, never in a file named after the review, finding or session.
- Ensure mock hostnames strictly use `example.com` (no subdomains).

### Step 4: implement surgical remediation

- Implement clean, minimal fixes satisfying the tests.
- Ruthlessly remove legacy shims or zombie code (zero compatibility debt).
- Respect the Ruff `C901` complexity and `PLR1702` nesting caps from `pyproject.toml` ([Quality limits](../CONTRIBUTING.md#quality-limits)). Decompose multi-branch procedures into single-responsibility pure functions.

### Step 5: verify

- Run the targeted tests: `uv run pytest -n 4 <test-file>`.
- Push through the pre-push hook, which runs the fast static checks. The required checks of CI run the full suite before the merge. A plan-only pull request runs `tests/invariants` only (see [The Plan-Only Test Run](SDLC.md#the-plan-only-test-run-ciyml-test-shard-and-test)). Run `make lint` and `make test` by hand if you want every check before the push.

### Step 6: record the verdict and prevent a recurrence

- The automated review pipeline records no verdict on its own findings. When evaluating findings, an agent or a person records one on each finding the work settled:
  `devops review verify <session> --index <n> --status <STATUS> --reason "..."`, where `<n>` is
  the number the findings list shows, or `--candidate <n>` of `devops review verify` for a candidate. The status is
  VERIFIED for a real defect, MITIGATED when a guard now limits it, or INVALIDATED for a false
  positive. The verdict labels the session and ranks review history (section 1).
- `devops review export-feedback --status ALL` appends the verdicts the dataset does not hold yet
  to `.data/feedback_dataset.jsonl`, which `devops ai prompt-eval` reads. It changes no prompt and
  no later review.
- A false positive that recurs belongs in a reviewed `[[suppressions]]` entry in
  `.devops/review.toml`, with a rule, a path, a reason and an expiry, or in the tool's own
  configuration or a rule-pack rule, changed by a commit. No review stage reads a file of
  project rules for the model: tools originate the findings (ADR 0053).

---

## 4. observability, telemetry & key metrics

A review sends two metrics of its own over OTLP, registered with every other devops-cli metric in
`telemetry/instruments.py`, and only when it is not a dry run (`ai/review/runner.py:2149-2151`):

| Metric | Type | Labels | What it counts |
| :--- | :--- | :--- | :--- |
| `devops_cli_review_duration_seconds` | Histogram | `target_type` (`path`, `branch`, `pr`) | The review's wall time (`telemetry/instruments.py:77-83`). |
| `devops_cli_findings_total` | Counter | `producer`, `severity`, `status` | The findings `findings.json` reports, by status: VERIFIED, MITIGATED or UNVERIFIED, never INVALIDATED (`telemetry/instruments.py`, `ai/review/runner.py`). |

The `producer` label identifies the analyzer or scanner that reported the finding. The counter is sent once, when the report is written: a
later `devops review verify` changes no metric, and nothing counts verdicts, invalidations or
exports. Like every command, a review also counts in `devops_cli_command_total` and
`devops_cli_command_duration_seconds` (`main.py:158-182`).

The stages run inside trace spans (`trace_span` context managers): `review.session`
(`ai/review/runner.py:2324`), `review.pre_analysis` (`ai/review/pipeline.py:1932`), the scanners'
`security.*` spans (`ai/review/pipeline.py:2021-2236`), `review.init_payloads`
(`ai/review/pipeline.py:2472`), `review.inspection` and one `review.file_review` per file, `review.reranking`
and `review.report_generation` (`ai/review/pipeline.py:4093`). Token counts are in `profile.json`,
below.

### Review profiles & benchmarks

Every review writes `profile.json` next to its `findings.json`: wall time per stage (pre-analysis,
payloads, group analysis, report), the LLM calls, prompt and completion
tokens made during each stage, the backends the gateway routed them to, and the candidate,
verified and reported finding counts. The profile's session ID is an attribute of the session's
`review.session` span, so a slow stage can be followed into its trace. It also records how each
static analyzer took part (`static_analyzers`), why each that failed did, as review.md's Static
Analyzers table says, such as `timed out after 300 s` (`static_analyzer_reasons`), and how many
seconds each analyzer's scans ran (`static_analyzer_seconds`). `tool_versions_digest` is the digest
of the version and the binary digest of each tool that ran, so two runs used the same tools only
when theirs match. It is empty when no tool ran. `semgrep_registry_digest` is the digest of the cached registry ruleset that Semgrep read. It
is empty when Semgrep ran on the rule pack of devops-cli alone. The Static Analyzers table then
shows a coverage gap that names `devops review rules fetch`. `devops review score` lists the digests
of the sessions it scores. `prompt_digest` is the digest computed when the review started.
`code_changed_during_run` is true, with a warning printed, when devops-cli's checkout got a commit
or an edit, or its prompts changed, while the review ran. Benchmark arms refuse runs whose code or
prompts changed.

Semgrep names the files that it scanned in `paths.scanned`. A file of the review that is not in this
list is a file that Semgrep did not scan. Review.md shows such a file as `not scanned(...)` in its
Coverage table. The profile shows it in `coverage`. The Static Analyzers table shows a coverage gap
and the count of such files. The profile holds the same text in `static_analyzer_reasons`.

Each stage also counts its replies by the reason the provider gave for their end
(`finish_reasons`, with `unknown` when it gave none), and the replies cut at their token cap by
the backend that served them (`truncated`). When any reply hit the cap, the profile's summary line
says how many.

A single review is not a measurement: identical runs produce different numbers of candidate
findings, and the time of every stage after payloads follows them. `devops review benchmark <targets> -n 3` reviews the
same files several times with the response cache bypassed and saves the medians under
`.data/reviews/benchmarks/`, with seconds per candidate finding and a digest of the reviewed files.
Compare benchmarks only when their corpus digests match.

### Tool run records

`tool_runs` holds the record of each run of a review tool, in the order the runs started. A record
names the tool, its `version` and `binary_sha256`, and the `executor` that started it: `direct`
means no confinement, and `sandbox` means the bubblewrap sandbox (`SECURITY.md` lists the limits of
each). `network` names the network of the tool: `host` under the direct executor, `none` in the
sandbox, and `kube-api` for Polaris in the sandbox with that network profile. It holds `config_digest`, `ruleset_digest` and `targets_digest`, the `argv_template` of the
command, and the `commit` of the tree. The commit ends with `-dirty` when a target differs from it.
It is empty for a tree that is no git checkout, such as the files of a base revision that the review
writes to a scratch directory. A record also holds `repository_uri`, the `origin` remote of the
checkout with the userinfo removed, so a credential of the remote never reaches the record. It is
empty for a checkout with no `origin` remote, and for a remote that is not an absolute URI with a
host, such as a scp-style remote or a local path. A digest of files covers their content, not their
paths or their order. The digest of no files is `4f53cda18c2baa0c`. A digest is `unavailable` when
the direct executor could not read one of the files, because a scan must not fail for its record.
The template shows `{targets}`, `{config}` and `{ruleset}` where the command names those files by
path, so the same scan records the same template.

The run of the tool in `findings.sarif` holds a `versionControlProvenance` entry for each distinct
pair of `repository_uri` and clean `commit` among the records of the tool, in the order of the first
record of each pair. A clean commit is one that is set and does not end with `-dirty`. An entry with
no pair is not written, because SARIF requires a `repositoryUri` in each entry (section 3.23.3), and
a `-dirty` commit identifies no revision of the scanned files (section 3.23.4).

A record also says how its run ended: `exit_code`, and `success` as the code that ran the tool
decided it. The exit code alone does not tell success: Gitleaks and Semgrep exit with 1 when they
find a result. A scan succeeded when its outcome is `ran` or `coverage_gap`, and mypy when it ended
with exit code 0 or 1. A run that timed out, or that a signal ended, has no exit code. A record
with no success is a run that its scanner did not settle.

The `binary_sha256` of a native binary, such as Gitleaks, Trivy or the Ruff binary, is the SHA-256
of its file. A Python tool, such as Bandit or Semgrep, starts from a launcher script that its
installer writes from a console script, and the launcher holds the path of its interpreter. So its
record names the installed distribution that wrote the launcher, in the environment that holds the
launcher: `version` is the version of that distribution, and `binary_sha256` is the SHA-256 of the
file hashes that its `RECORD` lists, less the launcher scripts. Two environments that one
installer made from the same package thus record the same digest, also when their paths differ.
The digest does not cover the dependencies of the tool. It is `unavailable` for a distribution
without a `RECORD`.

Mypy runs as `python -I -m mypy` with the interpreter of the `.venv` of the checkout, else with the
interpreter that runs devops-cli, so that it imports what the reviewed project imports. The PATH
does not name that interpreter, so the request of the run names it as its program. The template
starts with the file name of the program, such as `python`, and not with its path. The record
names the mypy distribution in the environment of the interpreter, as the launcher of mypy in that
environment names it. When that environment has no mypy, `binary_sha256` is the SHA-256 of the
program file, and `version` is `unknown`. Mypy gets its cache directory through `MYPY_CACHE_DIR`, so
the template holds no path of the cache. The canary of each tool runs on the executor of the
review, as the tool does. A canary scans nothing of the review, so the review keeps no record of it.

`review.md` lists the distinct records in the Tool Runs table, each with its exit code, if it
succeeded, and its number of runs.
Gitleaks scans one file at a time, so one row can stand for hundreds of runs. The table leaves out
the targets digest and shows the first 16 digits of the binary digest. `profile.json` keeps every
record in full. The two digests cover these files:

| Tool | Config digest | Ruleset digest |
| :--- | :--- | :--- |
| Bandit | the `.bandit` file that devops-cli hands the tool | none: the rules are in the package |
| Gitleaks | the `gitleaks.toml` and the `.gitleaksignore` that devops-cli hands the tool | none: the default rules are in the binary |
| Semgrep | none | the rule files of the pack of devops-cli, and the cached registry ruleset or the local rules file that `--config` names |
| Trivy | the `trivy.yaml` and the `.trivyignore` that devops-cli hands the tool | the metadata file of the checks bundle for a `config` scan, else the metadata file of the vulnerability database, in the cache of Trivy |
| kube-linter | the `kube-linter.yaml` that devops-cli hands the tool | none: the checks are in the binary |
| Pluto | none | none: the deprecated APIs are in the binary |
| osv-scanner | the `osv-scanner.toml` in the directory of each lockfile | the `all.zip` file of each ecosystem in the `osv-scalibr` directory of the offline database |
| Ruff | each file named `.ruff.toml`, `ruff.toml` or `pyproject.toml` in the directory of each checked file and above it, up to the tree. Not a file above the tree, and not the user config file of Ruff | none: the rules are in the binary |
| mypy | the `pyproject.toml` of the tree, else of the checkout, that `--config-file` names | none: the checks are in the package |

Ruff does not stop its search at the tree. While the direct executor runs, Ruff also applies a
config file above the tree, and the user config file in `$XDG_CONFIG_HOME/ruff` when no project
config file exists. The record does not name these two files, so the config digest of Ruff does not
cover them. The digest also does not cover a base file that a config file names with `extend`, so a
change of that base file leaves the config digest the same.

The record reads a ruleset file below a data directory of the tool, such as the database of
osv-scanner, as a stream, whatever its size. Any other config file or ruleset file over 50 MiB
stops the run.

A review runs osv-scanner and Trivy in a sandbox with no network, so it reads the databases that
`devops review fetch-databases [PATH]` got before. The command runs outside the sandbox, into the
directories that the sandbox binds read-only. It fetches the osv-scanner database of each ecosystem
that the lockfiles of `PATH` use, and the Trivy vulnerability database and checks bundle. A scan
that lacks a database gives a coverage gap with the reason `Run devops review fetch-databases`. So
does an osv-scanner scan that read a database file older than 24 hours. The gap keeps the findings
of that scan. Trivy compares its own database with its `NextUpdate`, and in the sandbox it stops
when the database is old, which is the same gap. Run the command again to refresh them.

The record is read before the tool starts. Trivy fetches its checks bundle during a scan when the
cache is old, so Trivy may use newer rules than the record names.

The SARIF document of the review, `findings.sarif`, has a run for each tool that gave a result or
has a record. The property bag of the run holds each record in full under `tool_runs`. Each settled
record is one invocation of the run, with `executionSuccessful`, `exitCode` and `commandLine`. The
command line is the template, and the run lists the placeholders that its command lines hold in
`redactionTokens`. The driver of the run names the version of the records when no result names one.
A tool that gave no result has an empty `results` array only when each of its runs succeeded.
Otherwise its run has no `results`, which SARIF reads as null: the tool did not finish its analysis.
The module docstring of `src/devops_cli/security/tool_executor.py` tells why the record fills no
other SARIF 2.1.0 name.

### Project review rules

`.devops/review.toml` defines project-specific suppressions, path classes, and severity caps. Examples include an internal connector allowed to reach private networks or a path class that caps findings in tests and documentation.

To link design studies to roadmap items without storing study files in the repository, each issue body that a study informed holds one hidden comment line (`roadmap/signal_link.py`):

```markdown
<!-- devops-study: {"v":1,"date":"YYYY-MM-DD","topic":"<short topic>","decision":"<chosen option>"} -->
```

The line holds four typed fields: `"v"` (integer `1`), `"date"` (`YYYY-MM-DD` string), `"topic"` (short string), and `"decision"` (chosen option string). It holds no `.data/` path and no study prose. The agent that files or changes an issue from a design study writes the `devops-study` line in the issue body, and `study_lines` in `roadmap/project_review/readers.py` reads the lines from `ListingSnapshot` with zero GitHub requests.

### Synthetic defect corpora

A review of a real repository cannot say what it missed.
`devops review corpus generate <sources>` copies the files a review would read and injects one known
defect into each, recording where. It never writes into the sources. The templates:

| Template | Injection | Languages |
| :--- | :--- | :--- |
| `drop-bounds-check` | Removes a guard on an ordering test that raises, throws or returns early. | Python, TS/JS, Go, Rust, Java, C#, C/C++ |
| `drop-error-check` | Removes a guard that stops on an error or a missing value (`err != nil`, `== null`, `!ptr`, `is_none()`). | TS/JS, Go, Rust, Java, C#, C/C++ |
| `drop-path-containment` | Removes an `if not ...is_relative_to(...): raise` style guard. | Python |
| `drop-await` | Removes an `await`, leaving a coroutine, promise or task that is never awaited. | Python, TS/JS, C# |
| `unpin-image-tag` | Replaces a pinned image tag or digest with `latest`. | YAML, Dockerfile |
| `unpin-action-ref` | Replaces a pinned GitHub Action ref with `main`. | YAML |
| `disable-tls-verify` | Turns off certificate verification: `validate_certs`, `verify=`, `rejectUnauthorized`, `InsecureSkipVerify`, `danger_accept_invalid_certs`, an accept-any certificate callback, `curl --insecure`, `wget --no-check-certificate`. | Python, YAML, TS/JS, Go, Rust, C#, Dockerfile, shell, docs |
| `log-secrets` | Turns Ansible `no_log` off. | YAML |
| `widen-file-mode` | Widens a private file mode such as `0600` to `0666`, or `rw-------` to `rw-rw-rw-`, including `chmod`. | Python, YAML, TS/JS, Go, Rust, Java, C/C++, Dockerfile, shell, docs |
| `weaken-pod-security` | Flips `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation` or `privileged`. | YAML |
| `unbounded-string-copy` | Replaces `strncpy`, `strncat`, `snprintf` or `vsnprintf` with the unbounded form. | C/C++ |
| `expose-public-access` | Sets `publicly_accessible` or `map_public_ip_on_launch` true, turns S3 public access blocks off, makes an ACL `public-read`, or flips such a variable's default. | Terraform |
| `disable-encryption` | Sets `encrypted`, `storage_encrypted` and similar to false, or flips an encryption variable's default. | Terraform |
| `open-ingress` | Opens an ingress rule's source range to `0.0.0.0/0`. | Terraform |
| `run-as-root` | Changes `USER` to root. | Dockerfile |
| `unverified-download` | Drops `ADD --checksum`, or a `sha256sum -c` or `gpg --verify` check of a download. | Dockerfile, shell |
| `pipe-to-shell` | Pipes a downloaded install script into `sh` instead of saving it. | Dockerfile, shell, docs |
| `drop-strict-mode` | Removes `set -e`, `set -eu` or `set -euo pipefail`. | shell |
| `unquote-expansion` | Unquotes `"$var"` in a command, so the value splits. | shell |
| `enable-host-network` | Adds `hostNetwork: true` to a pod spec. | YAML |
| `mount-host-path` | Replaces an `emptyDir: {}` volume with the node's root (`hostPath`). | YAML |
| `drop-resource-limits` | Removes a container's `resources.limits`. | YAML |

Docs templates change example commands only inside fenced code blocks (and Hugo `highlight` or
`codeFromInline` shortcodes); prose is left alone. A removed checksum in a Dockerfile must be a
middle segment of a continued `RUN`, and in a shell script a statement of its own, so the chain
still joins. Code finders never touch comments: block comments spanning lines, and the code
examples in them, are blanked before a site is chosen. A guard is removed only as a whole
statement that fills its lines. Its body must only exit, no
`else` may follow, and it may not be the body of a braceless `if` or loop, so the mutated file
stays balanced and well formed. A Go error check is removed only when `err` is read again later,
or the file would not compile.

The mutated files sit under `files/`, and the manifest sits beside that directory rather than in it,
so the reviewer cannot read the answers. After `devops review path <corpus>/files`, run
`devops review corpus score <corpus>`. It reports:

- how many injections some candidate matched (`candidates.json`);
- how many were still reported (`findings.json`);
- how many findings the review raised, how many were invalidated and how many it kept. A review
  saved before #1150 counts its verifier's opinion as invalidated, not a label.

`--json` also gives, per session, the injections found and then dropped and the reported findings
that match no injection.

A finding matches an injection when it names the file and either:

- points into the injection's region, within the line tolerance. A dropped guard leaves no line
  behind, so its region runs from the enclosing function's start to ten lines past the guard.
- names the injection's evidence: the changed value, the key it was set on, or the guard's
  identifiers.

Review pages number their lines (#499), so a reported range can be matched to the region; the
evidence covers reports whose lines are still off. Both kinds of match can be wrong, so the score lists each
injection with the titles of the findings it matched. Every review also writes `candidates.json`:
all findings with their verification status, including the invalidated ones that `findings.json`
leaves out.

The score measures regression, not capability. A prompt can be tuned to find exactly the defects
this generator knows how to inject, so every score carries that caveat.

### Prompt benchmarking

Identical reviews find different defects, so one run of a prompt says little. An arm is k reviews
of one corpus run with the same prompts, and `devops review corpus score <corpus> --runs k` scores
the latest k reviews of the corpus together (`--session` names sessions instead, and is repeatable).
The score gives:

- for each injection, how many of the k runs found it and how many still reported it;
- pass@k, the share of injections found in at least one run, and pass^k, the share found in every
  run, among the candidates and among the reported findings;
- each run's recall, findings and tokens;
- the mean of each figure (`recall_found`, `recall_reported`, `candidate_findings`,
  `invalidated_findings`, `reported_findings`, `prompt_tokens`, `completion_tokens`), and its
  `[min, max]` across the runs as `spread`. One run measures no spread, so its `spread` is null.

Each review's `profile.json` records `prompt_digest`, a digest of every `.md` file under the
package's `ai/tasks/` when the review started. Prompts load only from the package, so each arm runs from
its own checkout, and the digest says which prompts a session ran. Sessions with different digests, or
whose profile records `code_changed_during_run: true`, are refused rather than scored as one arm.
The run record's setup names the prompt digest, k, each
task's model, temperature and `top_p`, and the gateway pool of each group the review used. When a group
serves more than one model, the report says `not model-pinned`: pin one model with a single-model
gateway group before comparing prompts.

Two arms are compared with `devops ai runs baseline set <A>` and `devops ai runs compare <B>`.
Beside each mean, the table shows each arm's range and whether the ranges `overlaps` or are
`apart`, or `—` when either run has no range. With k = 3 that is all the data supports: no
significance test is run. `devops ai runs check` still compares the means.

Both arms must read one configuration file. `config.yaml` is git-ignored and the config lookup
stops at a worktree's `.git`, so point both checkouts at a shared copy with `DEVOPS_CLI_CONFIG`,
and pin the analysis and verification models there. Run the base arm twice first: the A/A ranges
are the noise floor a prompt change is read against. A review learns nothing from verdicts: a
person's verdict labels its own session only (section 5.7). Add no `.devops/review.toml`
suppression between the runs of a comparison, or the runs after it admit fewer findings.

To compare models rather than prompts, run every arm from one checkout and pin each arm's model
from the shell. The model that `devops-review` serves has a gateway group of its own
(`qwen3.8:27b`), and each hosted model has one too.
`DEVOPS_CLI_AI_TASK_ANALYSIS_MODEL` names a group for the analysis task. `devops review benchmark
<targets> --no-static-scan` keeps scanner findings out of the model's recall. With `DEVOPS_CLI_DATA_DIR`
unset, `DEVOPS_CLI_DATA_REVIEWS_DIR` and `DEVOPS_CLI_DATA_ANALYSIS_DIR` give each arm its own
sessions and pre-analysis metadata, which also keeps its sessions out of `devops review stats`.

#### Measuring the threat-model and evidence-bar prompts (#951)

This change rewrote the review and verifier prompts after session `20261001-224227`, in which 87%
of 563 reported findings were false. An agent measures its effect with 1 run of each arm, because
the run needs models; the gate never runs it. A second agent checks the counts.

1. **Setup.** Check out two arms: A at the commit before the change, B at the change. Point both
   at one shared `DEVOPS_CLI_CONFIG` that pins the analysis and verification models to
   single-model gateway groups, or the report says `not model-pinned`. #475's per-model baseline
   is the model-side control.
2. **Corpus.** From A, run `devops review corpus generate src/devops_cli/security
   src/devops_cli/ai/review src/devops_cli/commands/k8s src/devops_cli/server k8s docs/commands
   tests --seed 413`. Both arms review this one corpus.
3. **A/A first.** Run arm A twice (`devops review path <corpus>/files`), and
   compare their scores with `devops ai runs compare`. Their difference is the noise floor a B
   result is read against. Every review in this protocol runs the default DevSecOps persona, not
   `--all`: the baseline session ran only that persona, and this change left the other four
   personas' own prompts as they were, so their findings would blur the counts in step 8.
4. **Interleave.** Run three reviews per arm, alternating A and B, so whatever changes between
   runs, such as the response cache warming, does not favour one arm. Each
   session's `profile.json` records its `prompt_digest`. Score each arm with explicit sessions:
   `devops review corpus score <corpus> --session <id> --session <id> --session <id> --json`.
   `--runs 3` takes the latest sessions and refuses mixed prompt digests, so it cannot pick an
   interleaved arm.
5. **Compare.** `devops ai runs baseline set <A>`, then `devops ai runs compare <B>`.
6. **Read the guards.** `recall_found`, `recall_reported`, `pass_at_k` and `by_template` must
   overlap A/A or be better. Watch the absence templates (`drop-error-check`,
   `drop-bounds-check`) and the guard templates on trusted inputs (`drop-path-containment`), since
   the prompts now say to report only what is visible and to treat operator input as trusted.
7. **Read the effects.** `candidate_findings`, `invalidated_findings`, `reported_findings`,
   `prompt_tokens`, and the mean of `scores[].unmatched_findings`, the reported findings that
   match no injection (the precision proxy).
8. **Count the failure signatures** in each session's `candidates.json`. The baseline session's
   values, all from the DevSecOps persona: `cve` 9, `tests` 87, `planning` 23, `masked` 36,
   `syntax` 97, `no_code_fix` 117, `crit_high` 534, `unverified_reported` 357,
   `find_only_criteria` 663. `masked` counts findings about the review tool's own markers
   (`<masked-kind>`). A bare `<masked>` is the file's own text, so the script lists those
   findings apart as the known-positive check: the baseline had 10, and B should report the
   `<masked>` default in `docs/commands/tls.md` and keep it through verification.

   ```python
   import json, re, sys
   from collections import Counter


   def kind(s):
       s = s.strip()
       if re.match(r"(git )?grep\b", s) or " grep " in s:
           return "find"
       if "pytest" in s:
           return "test"
       if not re.search(r"(from|import)\s+(src\.)?\w+", s) or "getsource" in s:
           return "find"
       return "test" if re.search(r"\bassert\b|\braise\b|pytest\.raises", s) else "find"


   for d in sys.argv[1:]:
       f = json.load(open(f"{d}/candidates.json"))["findings"]
       p = lambda x: x["location"].split(":")[0].lstrip("./")
       print(
           d,
           len(f),
           dict(
               Counter(
                   cve=sum(
                       any(r.upper().startswith(("CVE-", "GHSA-")) for r in x["references"]) for x in f
                   ),
                   tests=sum(p(x).startswith("tests/") for x in f),
                   planning=sum(bool(re.search(r"CHANGELOG|openspec/", p(x))) for x in f),
                   masked=sum("<masked-" in x["title"] + x["description"] for x in f),
                   syntax=sum("syntax" in (x["title"] + x["description"]).lower() for x in f),
                   no_code_fix=sum("`" not in (x["fix"] or "") for x in f),
                   crit_high=sum(x["severity"] in ("CRITICAL", "HIGH") for x in f),
                   unverified_reported=sum(x["status"] == "UNVERIFIED" for x in f),
                   find_only_criteria=sum(
                       bool(k) and "test" not in k
                       for k in (
                           [
                               kind(v["command"])
                               for v in x["verification_criteria"]
                               if v.get("executable") and v.get("command")
                           ]
                           for x in f
                       )
                   ),
               )
           ),
       )
       print(
           d,
           "bare <masked>:",
           sorted(
               f"{x['location']} {x['status']}"
               for x in f
               if "<masked>" in x["title"] + x["description"]
           ),
       )
   ```

9. **Planning documents** never enter a corpus, since they have no injection site. Measure them
   with a known-negative run from each checkout, where every finding is a false positive:
   `devops review benchmark CHANGELOG.md openspec -n 3`.

The prompt digest covers `ai/tasks/` and `ai/personas/`, not the `.devops` conventions file (`review.md`), so the
conventions swap in steps 3 and 4 is part of measuring B, not an option. To isolate the prompt
change instead, run both arms under B's `review.md`; to isolate the conventions, run B
under each file. Score every arm with explicit `--session` ids.

#### Scoring recall on known findings (#1015)

A corpus scores only the defects its templates inject. None of them injects a NetworkPolicy open
to every address, a broad `except` or a security claim the code does not bear out, and those are
what #951's prompts stopped finding: session `20261002-205520` answered each file that held one of
this repository's known real findings with no finding. So a fixed set of real findings is scored
beside the corpus A/B, and a prompt change is measured on both.

`tests/fixtures/review_recall/recall_set.json` lists each finding with its file, the revision that
holds it, its line range, its class and the issue that tracks its fix. The range spans the
defective construct, such as a whole ingress rule or a whole `try` statement, because a review can
cite any line of it: sessions S1 to S4 cited the monitoring policy's world-open rule at its port
list. The class is the label of the rule that names it: a bullet of the DevSecOps persona's *Where
to Look*, or of the page prompt for the file's kind. A test fails when no prompt that reaches a
file names its class, when the page prompt a file gets carries a rule that silenced the persona,
and, in a clone that holds the revision, when the cited lines no longer hold the finding's
evidence. The gate calls no model, so it cannot score recall; an agent runs this, 1 run of each
arm, and a second agent checks the counts.

1. **Setup.** Arm A is the commit to compare against (`38517a8`, #951's prompts, for #1015) and
   arm B the change. T, at the set's revision, holds the files both arms review and the
   `.devops` `review.md` both read. Pin the models with one shared `DEVOPS_CLI_CONFIG`, as in step 1
   above. The revision is on `release/v0.2.25`, which is squash-merged into `main`, so a clone
   made after that branch is gone has to fetch it by its id.

   ```sh
   R=/tmp/recall
   git worktree add --detach $R/a 38517a8
   git worktree add --detach $R/b <B>
   git worktree add --detach $R/t 38517a89ebd1439e245c08ce0d9ad9cd17932b74
   ```

2. **Review.** From T, review the set's files three times per arm, alternating arms. Each review
   is fresh (`--no-cache`), runs no scanners (`--no-static-scan`), so that every candidate is the
   model's, and runs the default DevSecOps persona. An arm at a revision before #1150 also runs no
   verification (`--no-verification`), so that each severity is the persona's own (after #846 the
   copy-back keeps the verifier's); a later revision has no verifier and no such flag. The persona
   is the one session `20261002-205520` ran. Pin both arms to one model: the first run
   (2026-10-02) let the pool mix gpt-oss and qwen3-coder per file, and gpt-oss cut two of B's replies. Each arm
   keeps its sessions in a data directory of its own, and `uv run --project` runs an arm's code on
   T's files. The paths are an array, expanded in quotes, so that bash and zsh both pass each one
   as its own argument against the target paths present at `T`.

   ```sh
   cd $R/t
   for sample in 1 2 3; do
     for arm in a b; do
       DEVOPS_CLI_DATA_DIR=$R/data-$arm uv run --project $R/$arm devops review path "${files[@]}" --no-cache --no-static-scan
     done
   done
   ```

3. **Score.** From a devops-cli checkout, score each arm's sessions with `devops review score`,
   as in `devops review score $R/data-b/reviews/2*/ --labels
   tests/fixtures/review_labels/labels.json`. The label file names the recall set, so the Recall
   Set table shows, for each finding of the set, how many samples reported it. A row matches when
   it names the file, as a repository path or through the file its cited code names, cites a line
   inside the set's range, and was raised on the file's own page rather than echoed from a
   fixture. A location without line numbers, as kube-linter gives, cites no line. The Unlabelled
   Rows table lists every row no label covers, those on the set's files among them. The score
   reads each session's reported rows (`findings.json`) only. The `score_recall.py` script this
   step ran until #1138 also counted the candidates before re-ranking and verification
   (`candidates.json`), and its bar counted a sample that found a set finding there; the protocol
   no longer measures candidates, so it no longer tells a finding lost after generation from one
   never generated, and the bar in step 4 counts reported rows.

4. **Read.** The bar counts a sample only when one of its matches describes the set's defect:
   read each title (`devops review findings <session>`), because a finding on the construct's
   lines can describe another defect. An unmatched row that describes a set's defect on other
   lines counts for it too; name it in the PR. Label every other row on the set's files valid,
   opinion or false: they are what the change adds on the set's own files. B passes when it
   reports each Network Exposure finding of the set in at least 2 of its 3 samples; the Error
   Handling and Security Claims findings are counted and reported, not gated. A path review shows
   no code to a docs page and no diff to a broad `except`, so those two classes are measured in
   branch reviews; #423 carries broad excepts and #921 the `docs/VISION.md` text. A's counts, read
   the same way, are the baseline.
5. **Precision guard.** Session `20261002-205520` reported 24 findings on 15 files, and 22 of them
   were false or opinion: all but the broad excepts at `pricing.py:55` and `:65`. Review the 15
   files of that session at `T` (substituting ADR 0001 for the task file that #1847 deleted) once
   from B, fresh, and label each finding in the session's `findings.json` valid, opinion or false.
   B passes with at most 33 false or opinion findings, 1.5 times 22. This review keeps the
   scanners, as that session did. Bandit failed in that session (#1009) and runs on those files,
   so count its findings apart. A path review reads whole files where that branch review read
   diffs, so when B misses the bar, the same review from A gives a like-for-like baseline.

   ```sh
   cd $R/t
   DEVOPS_CLI_DATA_DIR=$R/data-precision uv run --project $R/b devops review path "${precision_files[@]}" --no-cache
   ```

6. **Where the restored classes reach.** The files of step 5 hold no NetworkPolicy, Ingress,
   firewall rule or hand-written claim about a security control, so they cannot show what Network
   Exposure and Security Claims add. Review the NetworkPolicy, Ingress and Service manifests at `T`,
   the Terraform routes to `0.0.0.0/0` at `T`, and the hand-written documents that state security
   controls (`SECURITY.md`, `ARCHITECTURE.md`, `docs/VISION.md`), once from each arm, fresh and
   without scanners. Label each finding in each session's `findings.json` valid, opinion or false;
   a finding of the recall set is valid. Put each arm's false and opinion counts in the PR, and name
   each false finding B has and A does not.

   ```sh
   cd $R/t
   for arm in a b; do
     DEVOPS_CLI_DATA_DIR=$R/reach-$arm uv run --project $R/$arm devops review path "${reach[@]}" --no-cache --no-static-scan
   done
   ```

#### Group-analysis arm comparison (#4831, #5820)

Group analysis compares candidate prompt sections against the generic prompt before any section becomes the default. An arm is `k = 3` reviews of one corpus from one checkout, and its prompt is the one in that checkout. `devops_cli.ai.review.prompt_benchmark` scores the sessions of each arm and applies the rule below.

1. **Pin one model.** All arms read one shared `DEVOPS_CLI_CONFIG` file that pins the analysis model to a single-model gateway group. A group that serves several models reports `not model-pinned` and is not compared.
2. **Run the four arms.** Run `devops review benchmark <targets> -n 3` once for each arm from the root of one corpus repository: `baseline`, `A/A` (the same prompt again, for the noise floor), arm G (a producer grounding section) and arm L (the persona lens section of #4830). Give each arm its own `DEVOPS_CLI_DATA_REVIEWS_DIR`. The four runs share one corpus digest.
3. **Score.** The G10 accept rate of a producer is the dispatched groups that hold its findings and have status `verified`, over the dispatched groups that hold its findings. A group counts once for each producer in it, and a `skipped` group is left out. The A/A floor of a producer is the `[min, max]` of the A/A sessions' rates.
4. **Keep-or-delete rule.** An arm becomes the default only when all three conditions hold:
   - its G10 accept rate is above the A/A floor for both `mypy` and `semgrep`;
   - no producer's rate is below the lower bound of its floor;
   - its prompt tokens for each accepted group rise by 10 % or less over the baseline.
5. **Delete losing arms.** When an arm fails a condition, the pull request that records the comparison deletes that arm's section.

The corpus of the first comparison (#5820) is the files `utils.py`, `parser.py` and `_termui_impl.py` of the `click` sample (`devops review samples list`, pinned commit), copied into a scratch repository with `[tool.mypy] strict = true` and a `python_version`, and a `uv.lock`: the review runs mypy only when the lock file of the tree and of its checkout match. The model was `local/qwen3.8:27b` through one gateway group. Arm G added this section to the group-analysis prompt:

> Copy every `doc_quotes[i].key` verbatim from `received_keys` and every `doc_quotes[i].text` byte-for-byte from `references[key]`; copy every `code_quotes[i]` byte-for-byte from the anchor excerpt; never write a version number that `environment` does not hold; for `mypy` cite the reported error code, and for `semgrep` quote the matched line.

Arm L put the role text of the persona that `select_lens` chose in front of the generic prompt.

| Arm | A/A floor (mypy; semgrep) | mypy rate | semgrep rate | Prompt tokens per accepted group | Decision |
| --- | --- | ---: | ---: | ---: | --- |
| baseline | [0.20, 0.40]; [0.00, 0.67] | 0.20 | 0.33 | 9,451 | baseline |
| A/A | [0.20, 0.40]; [0.00, 0.67] | 0.27 | 0.33 | 8,401 | floor |
| G | [0.20, 0.40]; [0.00, 0.67] | 0.80 | 1.00 | 5,858 | delete: `c901` rate 0.33 is below its floor of 0.50 |
| L | [0.20, 0.40]; [0.00, 0.67] | 0.20 | 0.00 | 13,156 | delete: `mypy` and `semgrep` not above the floor, `c901` and `ruff` below it, tokens +39 % |

Both arms lose, so neither section is in the repository and group analysis keeps the generic prompt. Arm G beat the floor for `mypy` and `semgrep` and cut prompt tokens by 38 %. It failed only the producer gate, on `c901`, where each session holds 4 groups: one group of difference moves that rate by 0.25. A later measurement of arm G needs a corpus with more `c901` groups.

### Sample repositories

devops ai is meant for any technical project. `devops review samples list` shows a checked-in
catalog of open-source repositories:
- one or more per category: Python, TypeScript/JavaScript, Go, Rust, Java, C#/.NET, C/C++,
  Terraform, Kubernetes/Helm, Dockerfiles, shell and technical documentation;
- each pinned to a commit, with a permissive licence and the paths the tooling is run over.

`devops review samples fetch` takes each pinned commit into `.data/samples/`.

`devops review samples validate` runs the tooling over the fetched samples. It saves one JSON
report per category under `.data/reviews/sample-validations/<run>/`, recording:

- the language tree-sitter parsed each file as, if it has a grammar for it, and its symbols;
- what file analysis made of each file: its language, symbols and dependencies;
- how many files and symbols the multilingual repository map shows of each sample;
- with `--review`, a review of the category's synthetic defect corpus, scored as above.

Each report ends with its problems: files that yield no symbols, code types with no AST
support, code the analysis mislabels, an empty repository map, and a review that found nothing
or failed.

---

## 5. loop failure modes & calibration guardrails

The review loop can fail in ways that look like productivity. A session that emits many
findings is not necessarily a session that found many defects, and a suppression catalog
that grows steadily is not necessarily a catalog that is getting smarter. The failure
modes below were each observed in a real session and are now guarded mechanically, in
prompts, or both.

### 5.1 symptom Fan-Out (One root cause reported as many findings)

A single defect frequently surfaces as several findings, because each analyzer and file
segment encounters a different downstream consequence of it. One unassigned
attribute produced five findings: the unassigned attribute, the ineffective shutdown, the
un-joined thread, the delayed stream teardown, and the leaked resource.

**Guardrails**:
- **Prompt**: `ai/tasks/review.md:35` mandates reporting the root cause — the failure mechanism, the
  path to it and the blast radius — rather than separate findings for downstream symptoms.
- **Mechanical**: `consolidate_duplicate_findings` merges findings that name the same
  distinctive code symbol over overlapping lines, and merges near-identical titles in one
  file even when the cited line ranges differ (findings routinely cite different, and often
  both wrong, ranges for the same defect).
- **Deliberately conservative**: findings that merely share an enclosing function are never
  merged. Losing a real defect is far costlier than leaving a duplicate on the roadmap.

### 5.2 Segment-Boundary false positives (Asserting absence of unseen code)

Reviewers see a bounded slice of each file and then assert that a control is *absent*
because it is not in that slice. A FastMCP server was reported as unauthenticated and
internet-exposed on the strength of its constructor at lines 1–60, while the launch path
2,900 lines away defaults to stdio and hard-rejects non-loopback binds without an explicit
opt-in flag. The inverse error is identical in shape: help strings were reported as
referencing non-existent commands because the commands are registered in a different module.

**Guardrails**:
- **Prompt**: a *Report What You Can See* rule allows a missing control — authentication,
  validation, error handling, bounds checks, cleanup — only when the code in front of the
  model shows the path that needs it. A matching rule forbids declaring a symbol unused or
  dangling without locating its consumer. In both cases the model omits the finding. An
  earlier version let it report the unchecked assumption with a lower `confidence_score`
  instead; in session `20261001-224227` verification left 357 findings unverified and all
  of them were reported, so #951 reversed it.
- **Rule**: `review.md` carries an explicit check that a server object's
  constructor is not its security boundary; transport, bind address, and loopback
  enforcement live at the launch site.

### 5.3 suppression catalog poisoning (Self-Improvement that degrades itself)

This is the most dangerous failure mode, because it silently suppresses true positives and
leaves no trace in the output. Auto-learning synthesized each new signature from a *single*
keyword, so words such as `unvalidated`, `traversal`, `insecure`, `unbounded`, and
`validation` became complete suppression patterns — each matching nearly every genuine
security finding. The module's documented safety invariant ("no common English words may
flag findings as hallucinations") was enforced for `pattern_keywords` but not for
`signature_patterns`, so learning routed straight around it.

A two-keyword co-occurrence signature did not fix it. In session `20261001-224227` the learned
catalog held 35 entries, all `general` and all taught by the review's own deterministic checks,
pairing common words such as `exception` and `handling` or `insecure` and `configuration`. Their
`general` ground truth dispatched on id substrings, so none could pass; had it passed, they would
have invalidated 240 of that session's 903 candidates, 19 VERIFIED HIGH findings among them.

**Guardrail**: #1150 deleted the catalog. Nothing a review or a verdict does suppresses a later
finding. A suppression is a `[[suppressions]]` entry in `.devops/review.toml`: it names a rule and
a path, or one fingerprint, carries a reason and an expiry, and changes only through a reviewed
commit, read where the reviewed diff starts so a change cannot suppress its own findings.

### 5.4 silent baseline loss (Fail-Open calibration)

The builtin hallucination catalog was validated inside a single `try` around a list
comprehension, so one malformed record discarded all 27 entries and the failure was logged
only at debug level. Verification then ran on auto-learned entries alone — precisely the
entries most likely to be poisoned — with no visible signal.

**Guardrail**: #1150 deleted the catalog. A `.devops/review.toml` that does not parse is logged as
a warning and suppresses nothing, and an entry with no reason is no suppression. Calibration data
that fails to load must be loud, because its absence changes review outcomes without changing
review output.

### 5.5 unactionable findings

Both CRITICAL findings in session `20260920-124350` carried an empty `fix`. A finding
without a remediation is a report of unease, not an engineering artifact.

**Guardrail**: `fix` is mandatory and holds replacement code for the cited lines. A model that
cannot write that code does not yet understand the defect well enough to report it, and a fix
that says to verify, review or consider means there is no finding.

### 5.6 calibration metrics worth tracking

Finding counts measure volume, not value. The ratios below measure whether the loop is
actually improving. No command computes the first three: each is read from a session's files, as
the calibration records in section 2 read them.

| Signal | Interpretation | Where to read it |
| :--- | :--- | :--- |
| False positives per CRITICAL/HIGH finding | Precision where it matters most; the costliest errors to ship. | A person's INVALIDATED verdicts on the CRITICAL and HIGH findings of `findings.json`. `devops review stats` counts statuses and producers, not severities (`commands/review.py`). |
| Findings per distinct root cause | Symptom fan-out; approaching 1.0 means the loop reports defects, not symptoms. | A person's grouping of `findings.json`. Consolidation has already merged the duplicates it can tell apart (`ai/review_schema.py:1231`). |
| Share of findings with a non-empty `fix` | Actionability of the output. | The `fix` field of each finding; the failure-signature script of section 4 counts the ones with no code (`no_code_fix`). |
| Scanner findings suppressed per review | What reviewed suppressions keep out of the report; each has a reason and an expiry. | The Suppressed Findings section of `review.md`, and the admitted findings in the session's SARIF. |

### 5.7 Re-Reviews repeat what a person already disproved

Review session `20261002-214641` reported 24 findings, and 21 of them repeated session
`20261002-205520`'s, word for word, because their replies were replayed from the cache; a person
had judged nearly all of them false. A cold run rewords every one, and a scanner may report the
same line under another rule: S6 reported Semgrep's `exec` finding at a test's line 439 under
Bandit's B102 title.

**Guardrail**: #1150 deleted the judged-claim match that once invalidated a claim a person had
disproved. A person's verdict labels its own session only. A claim a tool keeps raising becomes a
`.devops/review.toml` suppression of its rule on its path, with the reason and an expiry, and a
branch or pull request review that changes that path lists the suppression for an agent to
re-check against its reason and expiry.

The feedback dataset is read honestly too. `devops review export-feedback` appends to the one
configured dataset, `.data/feedback_dataset.jsonl`, skipping each verdict it already holds, reads
findings.json and candidates.json, and leaves the file as it was when it finds nothing new. Each
record carries its session's subject, the finding's category and references, and the excerpt
of its cited code. `devops ai prompt-eval` reports its counts per labeller and leaves out the labels a
deterministic check wrote, a machine's labels rather than a person's (`--include-deterministic`
counts them). The benchmark's `--suite` option is gone: it sent empty
prompts from two task files that never existed and scored the fix as the code under test.

---

### Link an item to its signal

Each fix or tuning issue names the runtime signal that it aims to change using one or more `<!-- devops-signal {...} -->` HTML comment lines in its issue body (or in the optional **Signal** field of the GitHub issue templates):

- **`job_grade`**: `job`, optional `class`, optional `role` (`fix`, `guard`, `measure`)
- **`job_efficiency`**: `job`, `measure` (`tokens`, `seconds`, `cost`, `model_calls`, `gh_requests`)
- **`usage_error`**: `path`, optional `name`, optional `error_kind`
- **`tool_error`**: `row`, `tool`, optional `error_class`
- **`config`**: `setting`, `fact`, `expect` (`up`, `down`, `equal`), optional numeric or boolean `value`

When `devops roadmap intake` plans a candidate issue, it parses every `devops-signal` line with the schema and refuses invalid lines before filing. The project review (`self_improvement`) reads valid links from the cached listing snapshot with zero GitHub requests and checks whether their signal improved after release.

---

## 6. historical remediation case studies

Moved to [the archived historical remediation case studies](agent/archive/historical-remediation-case-studies.md).
