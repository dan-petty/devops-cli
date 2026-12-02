# Proposal

## Why

An implement Job stopped at group 1 with `git add -A failed ... unable to create threaded lstat: Resource temporarily unavailable`, and the host refused a new thread to git. The stop classifier gives that stop the class `provider`, because its provider rule matches the words `temporarily unavailable`. The reason then names a model provider fault, and the fault is a resource limit of the runner host. A wrong class sends the item to the wrong action and hides the real cause. Issue #8036.

## What Changes

- Add the constant `_LOCAL_START_FAILURE` and one ordered `ci_infra` rule for a failed local thread or process start to `src/devops_cli/roadmap/failure.py`, before the provider rule and after the parser rule.
- Add three cases to `FROM_THE_JOB` in `tests/roadmap/test_roadmap_failure.py`: the thread text, the fork text and a provider text.
- Update the ordered rule list of the module docstring of `src/devops_cli/roadmap/failure.py`, so it names the new rule before the provider rule.
- Name the new rule in the failure-class section of `docs/ROADMAP_WORKFLOW.md`.
- The change carries a spec delta for `roadmap-failure-taxonomy`: the added requirement A local thread or process start failure is an infrastructure stop.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-failure-taxonomy`: A local thread or process start failure is an infrastructure stop

## Impact

- Code: `src/devops_cli/roadmap/failure.py`
- Documents: `docs/ROADMAP_WORKFLOW.md`
- Tests: `tests/roadmap/test_roadmap_failure.py`

## Feasibility

- The premise holds at the staging commit. `probes` gives word for word: `classify_failure` is defined at `src/devops_cli/roadmap/failure.py:424:def classify_failure(evidence: FailureEvidence) -> FailureClass:`, and `read_file` of lines 420 to 428 of that module showed the same line.
- `read_file` gave the ordered cause table at `src/devops_cli/roadmap/failure.py:313:_CAUSE_RULES: Final[tuple[tuple[FailureClass, re.Pattern[str]], ...]] = (` and the provider rule that holds `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`. The first rule that matches wins, so the staged tree holds the fault of the issue.
- `search_code` for `threaded lstat`, for `fork failed` and for `_LOCAL_START_FAILURE` gave no match at the staging commit, so the new rule, its cases and its constant are new.
- `read_file` gave the case table at `tests/roadmap/test_roadmap_failure.py:105:FROM_THE_JOB = [` and the test that reads it at `tests/roadmap/test_roadmap_failure.py:264:def test_the_classifier_maps_each_excerpt_to_its_class(`. `probes` names the two test modules that call `classify_failure`, and this test module is one of them.
- `read_spec` of `roadmap-failure-taxonomy` gave its requirement names, and none is the name of the added requirement. The base requirement `A pure classifier` states the mapping and the default `ci_infra` for input that no rule matches, and it states no rule for a local start failure, so the new rule is an added requirement.
- `read_file` gave the failure-class section at `docs/ROADMAP_WORKFLOW.md:214:A stop has a class` and the `ci_infra` row at `docs/ROADMAP_WORKFLOW.md:230:The infrastructure failed, and every failure that no other class matches`. The plan names the new rule in that section.
- `read_file` gave the rule for an error of no project code at `docs/CLUSTER.md:52:an error that is no error of the project is`. The plan takes `ci_infra` for a refused thread start of the host from that rule.
- `read_file` gave pilot 2 of ADR 0019 at `docs/adr/0019-a-decision-step-asks-jev-short-closed-questions-about-evidence-that-tools-extract.md:69:a rule beats a model call on a tail of this size`. The plan gives the class with a rule and no model call.
- The new rule matches each wording that a scenario asserts: `unable to create threaded lstat`, `fork failed` and `cannot fork`. A text that names a model provider fault and no local start, such as `provider returned 429: temporarily unavailable`, stays with the provider rule, which holds `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`.
- The plan calls one function only, `classify_failure`, at `src/devops_cli/roadmap/failure.py:424:def classify_failure(evidence: FailureEvidence) -> FailureClass:`. Its one argument is the named tuple of `src/devops_cli/roadmap/failure.py:233:class FailureEvidence(NamedTuple):`, and the caller builds that value in memory. The call needs no checkout of the repository, no client of a service and no network.
- The verify of group 1 is `uv run devops ci test tests/roadmap/test_roadmap_failure.py`, and the verify of group 2 is `uv run devops ci docs`. Both run `uv` and `devops`, and group 1 also runs `pytest`; the runner image lists each of these programs, so none is `NOT_IN_RUNNER`. Neither command makes a network request, a cluster call or a scan, so neither needs a failure class. The pod settings that apply are `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ALL` and `seccompProfile: RuntimeDefault`.
- The set of stop texts that name a failed thread or process start has no count from a tool of this run: the count is unverified. The census command is the verify of group 1, which runs the case table. The plan decides each member: the thread text `unable to create threaded lstat` is restricted to `ci_infra` by the new rule, the fork text `fork failed` is restricted to `ci_infra` by the new rule, and a text that names a model provider fault and no local start, such as `provider returned 429: temporarily unavailable`, is allowlisted as `provider` because the provider rule names it. The step stops when the census result differs from the plan.
- The second acceptance criterion needs the live runner host and its manifest, and no tool of this run reads the cluster: it is not checked here. The refine block of the issue body moves the cause of the runner limit to the new item #8054, and the plan writes no code for it.
- The context lists three open pull requests that change the path the issue cites, and `probes` gives "The path `docs/CLUSTER.md` is a file of the staging commit." The plan changes no line of that path, so each entry records the shared path and no ordering gate.
- The alternatives check of the issue body gives the verdict `none` and names no tool. The classifier is project code, so the change extends it and builds no separate program.

## Existing Tool Considered

The alternatives check of the issue found no open tool for a stop classifier, and `classify_failure` with `FailureClass` is project code. The added rule costs about 1500 tokens to build, keep and fix, and about 1 hour of elapsed time.

## Dependencies

- PR #8059 shares `docs/CLUSTER.md` with this item: the open pull request reaps the orphans that fill the pod process limit, and this plan changes no line of that path.
- PR #8060 shares `docs/CLUSTER.md` with this item: the open pull request reads page text through the Playwright browser, and this plan changes no line of that path.
- PR #8066 shares `docs/CLUSTER.md` with this item: the open pull request checks titles and commits with commitizen, and this plan changes no line of that path.
