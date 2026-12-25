# decision-workflows Specification

## Purpose
A decision point is a named place in a Service workflow where the workflow picks one outcome of a closed set. This capability fixes the unit: the registry of points, the resolver chain (a rule, then a decision model, then the current behavior), the settings that switch a point, the records that join a decision with its outcome, and the one metric. The rules come from ADR 0044. They build on the rules of a decision step in `decision-steps`.

## Requirements

### Requirement: A decision point is a registered unit
Each decision point SHALL have one entry in a registry. The entry SHALL hold the name of the point, its closed question set, its evidence builder, its action bands and the path of its cuts file. The name SHALL be of the form `<area>.<what>`. A point SHALL return a band and SHALL NOT return a text.

#### Scenario: The registry holds the point
- **WHEN** a test reads the registry
- **THEN** each entry has a name of the form `<area>.<what>`, a question set that does not change with the input, and a cuts file in the repository

### Requirement: The resolver chain goes rule, decision model, current behavior
The registry SHALL resolve a point with the first resolver that answers, in this order: the deterministic rule of the point, if it has one; the decision model, if `ai.decision_model` is set and the mode of the point is `shadow` or `on`; the current behavior of the workflow. A point SHALL have a rule only when the rule meets the bar of the point on the half of the labelled cases that was not fitted. A point whose rule meets its bar SHALL have no model resolver.

#### Scenario: A rule answers first
- **WHEN** a point has a rule and a decision model, and the rule answers
- **THEN** the band is the band of the rule, the resolver is `rule`, and no request goes to the decision model

#### Scenario: The model answers when no rule does
- **WHEN** a point has no rule, `ai.decision_model` is set, the mode is `on`, and the model answers with a confidence at or above the floor
- **THEN** the band follows the cuts and the resolver is `model`

#### Scenario: Nothing answers
- **WHEN** no resolver answers
- **THEN** the workflow runs its current behavior and the resolver is `fallback`

### Requirement: No decision model configured means today's behavior
With `ai.decision_model` empty, a point that has no rule SHALL send no request to any model, SHALL count no decision and SHALL leave the workflow as it is without the point. A point that has a rule SHALL still run the rule when its mode is `shadow` or `on`. The setting `ai.decision_model` SHALL accept only the name of a System One decision model.

#### Scenario: Empty model name
- **WHEN** `ai.decision_model` is empty and a workflow reaches a point with the mode `on`
- **THEN** the fake decision model gets no request, no counter changes, and the result of the workflow is the same as with the mode `off`

#### Scenario: A name that is not a decision model
- **WHEN** the settings load with `ai.decision_model` set to the name of a model that writes text
- **THEN** the load fails and the error names the setting

### Requirement: The mode of each point is a setting
The setting `roadmap.decisions` SHALL map the name of a point to a mode: `off`, `shadow`, `rule` or `on`. A point that is not in the mapping SHALL be `off`. A key that is not the name of a registered point SHALL make the settings fail to load. The registry SHALL accept `off` and `rule` without a cuts file in the repository, SHALL refuse `shadow` and `on` when a point has no fitted cuts in the repository, and SHALL refuse `on` when a fit-bar-gated point fails the fit bar.

#### Scenario: A key that names no point
- **WHEN** the settings load with a key of `roadmap.decisions` that is not a registered point
- **THEN** the load fails and the error names the key and the registered points

#### Scenario: Rule without cuts succeeds
- **WHEN** the settings load with the mode `rule` for a point with no cuts file
- **THEN** settings load succeeds and leaves `rule` mode active

#### Scenario: On without cuts
- **WHEN** the settings load with the mode `on` for a point that has no fitted cuts
- **THEN** the load fails and the error names the point

### Requirement: Shadow records and changes nothing
In the mode `shadow`, the chain SHALL run, the registry SHALL record its answer, and the workflow SHALL act as with the mode `off`. A decision SHALL have an identifier of the point, the subject and a sequence number. Its record SHALL hold the identifier, the mode, the resolver, the band, the model, the date of the cuts and the answers. A digest of text SHALL be in the record only as a hash. A digest of counts MAY be in the record.

#### Scenario: Shadow leaves the result alone
- **WHEN** a workflow runs a point in `shadow` with the fake decision model
- **THEN** the workflow result equals the result with the mode `off`, one record and one counter increment name the band, and the record holds no text of the digest

### Requirement: A point fails back
A point SHALL fall back to the current behavior when the decision model raises an error, times out, leaves a question unanswered (`UnexpectedModelBehavior`), answers below the cut floor, or when the digest holds a secret. It SHALL NOT raise `KeyError` or propagate errors, and SHALL count resolver `fallback` and band `none`.

#### Scenario: The model fails
- **WHEN** The fake decision model raises an error
- **THEN** The current behavior runs, one log record names the error, and the counter has one increment with the resolver `fallback`

#### Scenario: An error that no class names
- **WHEN** The fake decision model raises `RuntimeError` inside the chain
- **THEN** The decision is the fallback with the band `none`, no error reaches the caller, and the failed counter adds one count with `error` equal to `other`

#### Scenario: Partial reply of a decision point
- **WHEN** `JevFake` omits one of two asked questions from its reply
- **THEN** `ResolverChain.adecide` returns a `DecisionRecord` with `band=None`, `resolver=Resolver.FALLBACK`, and `FailureClass.PARSE` without raising `KeyError`

### Requirement: Cuts and rule parameters are data with their provenance
The cuts of a point, and the parameters of its rule, SHALL be read from a data file in the repository. The file SHALL record the model, the date, the cases, the split of the cases and the numbers that gave the values. A cut in a constant SHALL NOT be used.

#### Scenario: The cuts file names its fit
- **WHEN** a test loads the cuts file of each registered point
- **THEN** each file names the model, the date, the number of cases and the report of the fit

### Requirement: A decision joins with its outcome
The workflow SHALL write one outcome record with the identifier of the decision when the real result is known. A helper SHALL join decision records and outcome records by identifier and SHALL return labelled cases for the fit. A decision with no outcome SHALL stay out of the labelled cases.

#### Scenario: The join
- **WHEN** a test gives the helper three decision records and two outcome records with matching identifiers
- **THEN** it returns two labelled cases and reports one decision with no outcome

### Requirement: One bounded metric counts the decisions
The counter `devops_cli_decision_point_total` SHALL count the decisions with the labels `point`, `resolver` (`rule`, `model` or `fallback`), `band` (`continue`, `review`, `flag` or `none`) and `mode` (`shadow` or `on`). A point with the mode `off` SHALL count no decision. The documents SHALL state the series count of the catalogue.

#### Scenario: The labels are bounded
- **WHEN** a test runs every registered point in every mode with every resolver
- **THEN** the counter has at most 14 series for each point, 8 for a point with one resolver besides the fallback, and no label value is outside the sets above

### Requirement: A point has its bar before it is built
The record of a decision point SHALL give, before the point is built, its question set, its evidence fields, its baseline rule, its label source and its success bar. The bar SHALL be checked against the oracle of the labelled data, and a bar above the oracle SHALL NOT be set.

#### Scenario: The catalogue is complete
- **WHEN** a reviewer reads the catalogue in `docs/roadmap/decision-points.md`
- **THEN** each point that is built or planned has the five items above

### Requirement: The two settings of the decision points have variables
The variable `DEVOPS_CLI_AI_DECISION_MODEL` SHALL set `ai.decision_model`. The variable `DEVOPS_CLI_ROADMAP_DECISIONS` SHALL set `roadmap.decisions` from a JSON object of point names and modes, and `devops config set roadmap.decisions` SHALL take the same JSON object. A value that is no JSON object SHALL make the settings fail to load, and the error SHALL name the setting.

#### Scenario: The variable sets the mode of a point
- **WHEN** the settings load with `DEVOPS_CLI_ROADMAP_DECISIONS` set to `{"brain.reference_relevance": "shadow"}` and `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`
- **THEN** `roadmap.decisions` maps `brain.reference_relevance` to `shadow` and `ai.decision_model` is `typesafe/jev-1.14`

#### Scenario: A value that is no JSON object
- **WHEN** the settings load with `DEVOPS_CLI_ROADMAP_DECISIONS` set to `shadow`
- **THEN** the load fails and the error names `roadmap.decisions`

### Requirement: The registry bounds the series of its catalogue
The registry SHALL refuse a catalogue of points whose label sets of `devops_cli_decision_point_total` are more than the bound that `CONST_ROADMAP_DECISION_POINT_MAX_SERIES` holds. A point SHALL list the label sets that it can write across its supported modes.

#### Scenario: Too many points
- **WHEN** a test builds a catalogue whose label sets are more than the constant
- **THEN** the registry raises an error that names the bound that the constant holds

#### Scenario: The catalogue at the bound
- **WHEN** a test builds a registry whose label sets are at the bound
- **THEN** the registry loads and its series count does not exceed the constant

### Requirement: The settings check the modes without the points
The settings SHALL check the keys and the modes of `roadmap.decisions` against a table of the name and the cuts file of each point, and SHALL NOT import `pydantic_ai` or a point module to do it. The table SHALL hold the same names and cuts files as the registry. The settings SHALL accept `off` and `rule` without a cuts file and SHALL refuse `shadow` and `on` for a point whose cuts file is not in the repository, with the error naming the point and the path.

#### Scenario: The table and the registry agree
- **WHEN** a test reads the table and the registry
- **THEN** the names and the cuts files of the two are equal

#### Scenario: On without a cuts file
- **WHEN** a test checks the mode `on` for a point of a table whose cuts file does not exist
- **THEN** the check fails and the error names the point and the file

#### Scenario: Shadow without a cuts file
- **WHEN** a test checks the mode `shadow` for a point of a table whose cuts file does not exist
- **THEN** the check fails and the error names the point and the file

#### Scenario: Rule without a cuts file
- **WHEN** a test checks the mode `rule` for a point of a table whose cuts file does not exist
- **THEN** the check passes without error

### Requirement: An async caller awaits the decision
`ResolverChain` SHALL provide `adecide`, awaiting `build_agent(...).run(...)` inside an active event loop without raising `RuntimeError`, while sync `decide` uses `build_agent(...).run_sync(...)` without a blocking portal or `asyncio.run`. Both SHALL write the same decision record and counts.

#### Scenario: A caller awaits adecide
- **WHEN** A coroutine awaits `chain.adecide(given, subject=1)` with a fake decision model
- **THEN** It returns the decision of the model, writes one decision record and raises no error

### Requirement: Each decision adds its duration
Each decision SHALL add one observation to the histogram `devops_cli_decision_point_duration_seconds`, with the labels `point` and `resolver`. A point SHALL add at most 3 series to the histogram, one for each resolver of the chain.

#### Scenario: One decision, one sample
- **WHEN** A point decides one case with the model and its cuts
- **THEN** The histogram holds one sample for that point with the resolver `model`

#### Scenario: A fallback is timed too
- **WHEN** The chain gives the fallback for a case
- **THEN** The histogram holds one sample for that point with the resolver `fallback`

### Requirement: Each failed request counts by class
Each failed request of a point SHALL add one to the counter `devops_cli_decision_point_failed_total`, with the labels `point` and `error`. The value of `error` SHALL be one of `timeout`, `model_error`, `parse`, `secret`, `no_cuts`, `model_mismatch` or `other`, so a point SHALL add at most 7 series to the counter.

#### Scenario: A timeout
- **WHEN** The decision model does not answer within the timeout of the point
- **THEN** The counter adds one count for that point with `error` equal to `timeout`

#### Scenario: A secret in the digest
- **WHEN** The digest of a case holds a secret, so no request leaves the process
- **THEN** The counter adds one count for that point with `error` equal to `secret`

#### Scenario: An error that no class names
- **WHEN** The decision model raises `RuntimeError` inside the chain
- **THEN** The counter adds one count for that point with `error` equal to `other`

### Requirement: The record holds the dated model that answered
The decision record SHALL hold the model name that the decision model answered with, so the record names the dated snapshot that served the request. The record SHALL hold the configured model name only when the answer names no model.

#### Scenario: A reply names its dated model
- **WHEN** The decision model answers with the model name `typesafe/jev-1.14-20261014`
- **THEN** The record holds that dated name, not the configured name

### Requirement: A cuts file of another model gives the fallback
The chain SHALL load the cuts of a point before it sends the request. When the `model` of the cuts file differs from the model target of `ai.decision_model`, which is the name after a provider prefix such as `litellm:` or the whole name when it has no prefix, the chain SHALL give the fallback with the band `none`, SHALL send no request, and SHALL add one count with `error` equal to `model_mismatch` to the failed counter.

#### Scenario: Cuts of model A, model B in use
- **WHEN** The cuts file names `typesafe/jev-1.13` and `ai.decision_model` names `typesafe/jev-1.14`
- **THEN** The decision is the fallback with the band `none`, no request reaches the model, and the failed counter adds one count with `error` equal to `model_mismatch`

#### Scenario: A gateway route of the model of the cuts
- **WHEN** The cuts file names `typesafe/jev-1.14` and `ai.decision_model` names the gateway route `litellm:typesafe/jev-1.14`
- **THEN** The model answers, and the cuts give the band

### Requirement: The example ConfigMap names the decision model
`k8s/devops/configmap.yaml` SHALL set `ai.decision_model` to `typesafe/jev-1.14` once the Service, runner and MCP server images know the key, so a render of the stack keeps the setting.

#### Scenario: A render of the stack names the decision model
- **WHEN** `devops k8s deploy-stack` renders the devops ConfigMap from the example template
- **THEN** the settings hold `ai.decision_model` as `typesafe/jev-1.14` and no error

#### Scenario: The three images know the key
- **WHEN** a person asks `devops config get ai.decision_model` in the Service, in a runner Job and in the MCP server
- **THEN** each prints an empty value and no error, so the key is safe to set

### Requirement: Guards run before rule and model in fixed order
A `DecisionPoint` MAY declare ordered `Guard` checks evaluated before rule and model in fixed order (`service_draining`, `hard_ceiling`, `outer_limits`, `loop_guard`). On the first failing guard, `ResolverChain` SHALL stop, send zero model requests, and return `Resolver.FALLBACK` with `band=None` and `guard` naming that guard.

#### Scenario: First failing guard short-circuits rule and model
- **WHEN** `service_draining` and `loop_guard` both fail on an input
- **THEN** `ResolverChain` stops at `service_draining`, records `resolver=Resolver.FALLBACK`, `band=None`, `guard="service_draining"`, and sends zero model requests

#### Scenario: Ceiling, outer limits, and loop guards short-circuit in order
- **WHEN** service is not draining, `hard_ceiling` passes, and `outer_limits` fails (or `loop_guard` fails with `4` identical call+answer repeats or `3` identical failing calls)
- **THEN** `ResolverChain` stops at that guard, records its name in `DecisionRecord.guard`, and sends zero model requests

### Requirement: Fit bar gates mode on
Before a fit-bar-gated point (such as `brain.reference_relevance`) can run in mode `on`, its cuts file SHALL satisfy the fit bar: at least `30` labelled outcomes, at least `10` cases per label, and a passing halves evaluation (`report` with passing halves metrics). No default constant cut SHALL substitute for fitted cuts. Both `check_modes` at settings load and `ResolverChain` at runtime SHALL refuse or block `on` activation without fitted cuts meeting the fit bar.

#### Scenario: Unfitted or undersized cuts fail the fit bar for mode on
- **WHEN** `check_modes` checks `{"brain.reference_relevance": "on"}` with a missing file, fewer than `30` cases, fewer than `10` per label, or a failed halves report
- **THEN** `check_modes` refuses the configuration with an error naming the point

#### Scenario: Fitted cuts meeting the fit bar pass
- **WHEN** a cuts file has at least `30` cases, at least `10` per label, and passing halves evaluation in `report`
- **THEN** `Thresholds.fit_bar_problems()` returns `[]`

#### Scenario: A refused clamped cut keeps mode on refused
- **WHEN** a test runs the fit on the 40-case fixture of the scenario `The clamped cut misses the bar`, writes the thresholds that it returned to a cuts file, and calls `check_modes` with `{"brain.reference_relevance": "on"}` and that file
- **THEN** the cuts file reports `halves_passed` false and `check_modes` raises an error that names the point

### Requirement: Rule stands, rule mode collects answers, and model errors fall back to rule
`DecisionRecord` SHALL record `rule_band`, `model_band`, and `guard`. When a rule returns a non-None `Band`, it SHALL stand across `shadow`, `rule`, and `on`. In mode `rule`, `ResolverChain` SHALL need no cuts file, SHALL record any model answers with `model_band=None` within timeout, and SHALL fall back to the rule on model error or timeout, safely inside an active asyncio loop.

#### Scenario: Rule mode collects model answers with model_band None
- **WHEN** a point runs in `Mode.RULE` with no cuts file and a configured fake decision model
- **THEN** `DecisionRecord.answers` records the model probabilities, `DecisionRecord.model_band` is `None`, and the rule behavior determines whether the action occurs

#### Scenario: Timeout or model error falls back to the rule inside a running event loop
- **WHEN** `decide` or `adecide` runs inside `asyncio.run(...)` with a holding or failing fake model at `5.0 s` (or shorter test timeout)
- **THEN** it raises no `RuntimeError`, counts the failure under `devops_cli_decision_point_failed_total`, and returns the fallback/rule outcome cleanly

### Requirement: Unprefixed and gateway Jev targets require a version digit
`is_jev_model_target` and `is_decision_model_name` in `src/devops_cli/config/settings.py` SHALL accept a Jev target only when a digit follows `jev-` (`^(?:typesafe/)?jev-\d`). `is_decision_model_name`, `_is_jev_decision_name`, and `_model_prefix_and_target` in `src/devops_cli/ai/pydantic_ai_bridge.py` SHALL use this rule so unversioned router names do not pass validation or resolve to `SystemOneModel`.

#### Scenario: Unprefixed and prefixed router targets are refused while versioned targets pass
- **WHEN** a test calls `is_jev_model_target` and `is_decision_model_name` with `typesafe/jev-router` and `jev-router`, calls `is_decision_model_name` with `openai-chat:jev-router`, and calls both helpers with `typesafe/jev-1.14` and `jev-1.13`
- **THEN** all router calls return `False` and all versioned calls return `True`

#### Scenario: Settings loader refuses router decision model
- **WHEN** `load_settings()` loads a config with `ai.decision_model: typesafe/jev-router`
- **THEN** validation fails with `ConfigurationError` naming `ai.decision_model`

#### Scenario: Bridge route keeps chat router off SystemOneModel
- **WHEN** `resolve_pydantic_ai_model("openai-chat:jev-router", settings=...)` runs with a chat provider, and `_model_prefix_and_target("typesafe/jev-router", ai_cfg)` runs with `provider="ollama"`
- **THEN** `_is_jev_decision_name("openai-chat:jev-router")` is `False`, the resolved model is not a `SystemOneModel`, and `_model_prefix_and_target` does not select the gateway route

### Requirement: Decision spans omit prompt and question content
When telemetry runs with `InstrumentationSettings(include_content=False)`, the `decide` span of a Jev call SHALL record question names, probabilities, thresholds, and token usage, and SHALL record neither state text nor question text.

#### Scenario: Span privacy check
- **WHEN** A test runs one decision with `InstrumentationSettings(include_content=False)` and inspects captured spans
- **THEN** The `decide` span includes question names, answers/probabilities, thresholds, and usage tokens, and excludes state text and question text

### Requirement: Outcome floor keeps the default
The fit SHALL keep a decision point at its default value when the point holds fewer than 30 labelled outcomes.

#### Scenario: Twenty-nine labelled outcomes
- **WHEN** A fixture holds 29 labelled outcomes for one decision point.
- **THEN** The fit writes the source as default for that point and changes no cut value.

### Requirement: Label floor keeps the default
The fit SHALL keep a decision point at its default value when one label of the point holds fewer than 10 outcomes.

#### Scenario: Nine outcomes in one label
- **WHEN** A fixture holds 40 labelled outcomes with 9 in the review label.
- **THEN** The fit writes the source as default for that point.

### Requirement: Held-out half keeps the default
The fit SHALL keep the default when the cut fitted on one fixed half misses the point's bar on the other half.

#### Scenario: Held-out half misses the bar
- **WHEN** A fixture fits a cut on the first half that misses the point's bar on the second half.
- **THEN** The fit keeps the default and writes the held-out result to the log.

### Requirement: Cap-stopped runs are censored
The soft-value fit SHALL count a run that a cap stopped as a right-censored observation in SurvfuncRight.

#### Scenario: One cap-stopped run
- **WHEN** A fixture holds passed runs and one run that a cap stopped at a lower value.
- **THEN** The fitted 0.95 soft value is not lower than the quantile of the passed runs alone.

### Requirement: Soft-value floor
The fit SHALL fit a soft value only when the window holds at least 59 runs for the signal.

#### Scenario: Fifty-eight runs
- **WHEN** A fixture holds 58 runs for one signal.
- **THEN** The fit writes the source as default for that signal.

### Requirement: Per-run clamp
A fitted value SHALL move at most 25% from its previous value in one run. For the cuts of a decision point, the fit SHALL check the cuts after the clamp against the point's bar with `evaluate_cuts` on all labelled fit cases. When they miss the bar, the fit SHALL report `halves_passed` false and write one log line. It SHALL write those cuts when they lose no more cases that must run, and no more weight, than the previous cuts, else keep the previous cuts.

#### Scenario: A fit jump of 60%
- **WHEN** A fixture produces a fitted value 60% above the previous value.
- **THEN** The fit writes the previous value times 1.25 and writes a log line for the clamp.

#### Scenario: The clamped cut misses the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.5 and `flag_at` 0.9, 20 cases that must run (4 at 0.35 and 16 at 0.9) and 20 cases that must not run at 0.1, so that the raw cut of 0.225 clamps to 0.375 and loses 4 cases that must run while the previous cut loses 4.
- **THEN** The fit writes the clamped cuts with `continue_below` 0.375, reports `halves_passed` false and `changed` true, and writes one log line that names the failed clamp check with `lost=4`.

#### Scenario: The clamped cut misses the bar and loses more cases
- **WHEN** A fixture holds two questions with previous cuts `continue_below` 0.5 and `flag_at` 0.9 on both, 20 cases that must run at `q1` 0.52 and `q2` 0.1 and 20 cases that must not run at `q1` 0.52 and `q2` 0.05, so that the clamped cuts 0.625 and 0.375 lose 20 cases that must run while the previous cuts lose none.
- **THEN** The fit keeps the previous cuts, reports `halves_passed` false and `changed` false, and writes one log line that names the failed clamp check with `lost=20`.

#### Scenario: The clamped cut misses the bar and loses more weight
- **WHEN** A fixture holds two questions with previous cuts `continue_below` 0.5, and the clamped cuts lose 10 cases of weight 5 while the previous cuts lose 10 other cases of weight 1.
- **THEN** The fit keeps the previous cuts and reports `changed` false.

#### Scenario: The previous cuts and the records hold other questions
- **WHEN** The previous cuts hold a question that the records do not answer, or the records answer a question that the previous cuts do not hold, and the clamped cuts miss the bar.
- **THEN** The fit keeps the previous cuts, reports `halves_passed` false and `changed` false, and stops with no error.

#### Scenario: The clamped cut meets the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.8 and `flag_at` 0.95, 20 cases that must run (10 at 0.72 and 10 at 0.95) and 20 cases that must not run at 0.1, so that the raw cut of 0.41 clamps to 0.6 and loses no case that must run.
- **THEN** The fit writes the clamped cuts, reports `halves_passed` true and `changed` true, and the clamped cuts lose no case that must run.

#### Scenario: Six weekly fits reach the correct cut
- **WHEN** A test runs the fit 6 times on the 40-case fixture of the scenario `The clamped cut misses the bar`, each run taking the cuts that the run before returned.
- **THEN** `continue_below` is 0.375 after the first run, 0.2812 after the second and 0.225 after the third, `halves_passed` is false after the first run and true after the second and the third, and no run writes cuts that lose more cases that must run than the cuts that the run before wrote.

### Requirement: Pinned value wins
A pinned setting MUST win over a fitted value.

#### Scenario: Pinned point
- **WHEN** A fixture pins a point and the fit produces a different value.
- **THEN** The fit writes the pinned value and writes the source as pinned to the log.

### Requirement: Wilson fix rate
The fit SHALL refit each per-code fix rate with a Wilson interval from proportion_confint.

#### Scenario: Twenty-two fixes in 25 attempts
- **WHEN** A fixture holds 22 fixes in 25 attempts for one code.
- **THEN** The fit writes the point 0.88 and the interval [0.70, 0.96].

### Requirement: Hard ceiling stays reviewed
The fit SHALL keep each hard ceiling at its reviewed repository value and only propose a new ceiling in the pull request.

#### Scenario: Soft value above the ceiling
- **WHEN** A fixture gives a soft value above the hard ceiling.
- **THEN** The fit output keeps the ceiling and the pull request body proposes the new ceiling.

### Requirement: No pull request under the hold
The fit SHALL open no pull request for a job that does not hold 80%.

#### Scenario: Job grade 70
- **WHEN** A fixture gives the job a grade of 70.
- **THEN** The fit opens no pull request and writes to the log that the job is under the hold.

### Requirement: Fit runs at the hold
The fit SHALL run for a job that holds 80% or more.

#### Scenario: Job grade 80
- **WHEN** A fixture gives the job a grade of 80 and 40 labelled outcomes that move one cut.
- **THEN** The fit writes one pull request with the new cut.

### Requirement: Rule resolver at the last value
The fit SHALL leave each point of a job that lost its hold at its last value and SHALL let its rule resolver answer.

#### Scenario: Hold lost between runs
- **WHEN** A fixture moves the job grade from 80 to 70 between two runs.
- **THEN** Each point of the job keeps its last value and the rule resolver answers for it.

### Requirement: One log line per signal
The fit SHALL write one log line per signal with its value, its source, n and the window.

#### Scenario: One signal
- **WHEN** The fit runs on a fixture with one signal.
- **THEN** The log line holds the value, the source fitted or default, n and the window.

### Requirement: Pull request holds the change
The fit MUST write each value change in a pull request and never on the default branch.

#### Scenario: One cut change
- **WHEN** The fit changes one cut on a fixture with a fake GitHub client.
- **THEN** The fake records one pull request and no push to the default branch.

### Requirement: Window widens when samples are few
The fit SHALL join decision and outcome lines over 14 days, and over 28 days when the 14-day window holds fewer than 30 labelled outcomes.

#### Scenario: Few outcomes in 14 days
- **WHEN** A fixture holds 20 labelled outcomes in 14 days and 40 in 28 days.
- **THEN** The fit uses the 28-day window and writes that window to the log.

### Requirement: One Wilson implementation
The weekly fit SHALL call wilson_interval from job_grade.py for each Wilson interval and MUST NOT define a second Wilson function.

#### Scenario: One Wilson implementation
- **WHEN** The change adds the weekly fit.
- **THEN** A source test finds the call to job_grade.wilson_interval and no second Wilson function.

### Requirement: Join of decision and outcome lines
The fit SHALL join the decision line and the outcome line of each attempt in the window.

#### Scenario: One attempt with both lines
- **WHEN** A fixture holds one decision line and one outcome line for the same attempt.
- **THEN** The fit counts one labelled outcome for that attempt.

### Requirement: resolve.question_class registered point
`resolve.question_class` SHALL be registered in `REGISTRY` and `POINT_CUTS`, have a committed cuts file containing thresholds for `{K_TOOL, K_REC, K_DOC, K_BP, P_STEP, OWNER}`, and have a registered catalogue entry in `docs/roadmap/decision-points.md`.

#### Scenario: Registry and settings validate resolve.question_class
- **WHEN** registry and decision-table invariant tests run
- **THEN** `resolve.question_class` loads its cuts file, accepts `shadow` and `on` settings, and keeps total registered series within `CONST_ROADMAP_DECISION_POINT_MAX_SERIES`

### Requirement: The decision counter series exist when the Service starts
The Service SHALL send a zero sample of `devops_cli_decision_point_total` for each label set that the points of the registry can count, when the Service starts and before the process resolves a decision point. The label sets SHALL come only from the registry. A zero sample SHALL NOT change a count.

#### Scenario: The series exist before the first decision
- **WHEN** the Service starts and sends its metrics before any decision of the process
- **THEN** the counter holds one zero sample for each label set that the registry lists for each of its points, and each point has at least one label set with the resolver `fallback`

#### Scenario: The first decision adds to its primed series
- **WHEN** a point resolves with the `fallback` resolver after the Service has primed the counter
- **THEN** the label set of that point and the resolver `fallback` holds the zero sample first and the count 1 after, with the same labels

#### Scenario: A catalogue of one point primes only its label sets
- **WHEN** a test primes the counter from a registry that holds one point
- **THEN** the counter holds a zero sample for each label set of that point and no series for a point or a resolver that the registry does not hold

### Requirement: Refused clamped cut is named in the fit report
The fit report that the weekly pull request shows SHALL name each point whose cuts after the clamp missed the fit bar, with the count of the cases that must run that those cuts lose. When the fit writes such cuts for a point of `FIT_BAR_POINTS`, the report SHALL tell that mode `on` refuses the file and that the point must leave `on` before the merge.

#### Scenario: One refused clamped cut in the report
- **WHEN** a test builds the fit report from a cut result whose cuts after the clamp missed the bar and lost 4 cases that must run.
- **THEN** the report text names the point and holds `lost=4`.

#### Scenario: A written refused cut of a gated point
- **WHEN** a test builds the fit report from a written refused cut of `brain.reference_relevance` and one of `refine.max_tries`, which is not in `FIT_BAR_POINTS`
- **THEN** only the line of `brain.reference_relevance` tells to take the point out of `on` before the merge
