# roadmap-refine/investigation Specification

## Purpose
The investigation of an open question of a refine proposal: the read tools and the web search, the context window, and what refine keeps when the investigation stops.

## Requirements

### Requirement: Refine investigates a question that has no verified source
When a validated proposal has a fact or a decision with no verified source, or a body key question that no answer names, refine SHALL run one investigation for the item with read-only tools on the pinned commit, and with web search for a public repository with at least one configured search provider. Refine SHALL validate the proposal that the investigation returns as it validates the first. When nothing is open, refine SHALL make no investigation request.

#### Scenario: A fact that a file read settles
- **WHEN** the first proposal answers "Where is the sample function?" as a fact with no source, and the investigation reads `src/sample.py` and answers with the source `src/sample.py:1`
- **THEN** the item has no open question, and refine sets it to Ready

#### Scenario: A fact that a web search settles
- **WHEN** the repository is public, a search provider is configured, the investigation's web search returns `https://example.com/gitleaks`, and the investigation answers the fact with that URL as its source
- **THEN** the item has no open question, and refine sets it to Ready

#### Scenario: A proposal with nothing open
- **WHEN** the first proposal has no open question
- **THEN** refine makes one model request for the item and runs no investigation

### Requirement: A stopped investigation keeps the first proposal
When the investigation stops with no proposal, refine SHALL keep the first proposal. When a question that is not marked "(a person decides)" is still open, refine SHALL record a job failure with the failed check `investigation_stopped` and the first line of the error, and SHALL NOT keep that question as a wait on a person.

#### Scenario: The investigation stops with no proposal
- **WHEN** the investigation asks for more tool calls than its budget holds, and the first proposal holds only a `(proposed)` decision
- **THEN** refine keeps the first proposal, and the item is not a failed item

#### Scenario: The output retries run out
- **WHEN** the investigation of an item with a `(missing verified source)` question stops with `Exceeded maximum output retries (2)`
- **THEN** the item has the next step `retry`, its job record names the check `investigation_stopped` and holds the error, and no comment lists the question

### Requirement: The investigation reads the context window of the refine task
The investigation of an item SHALL pass the context window of the `refine` task to the run, so that the run offers no tool to a request when its messages and a quarter of the window reach the window. The window SHALL end the tools of a run before the counts of requests and tool calls do when the window is small. The run SHALL keep both counts as the loop guard of the job.

#### Scenario: A small window
- **WHEN** the window of the `refine` task is 6000 tokens and the model calls a tool in every reply
- **THEN** a request offers no tool before the count of requests, and the reply of the model ends the run with its proposal

#### Scenario: A large window
- **WHEN** the window is larger than any run can fill and the model calls a tool in every reply
- **THEN** the count of requests ends the tools, and the last request offers no tool

### Requirement: A source question is answered with the read tools or reports what they searched
When a question has no verified source after the investigation, refine SHALL treat it as a job failure with the failed check `missing_source`, and SHALL record in `refine.failure` the calls of the read tools that the investigation made. The item SHALL NOT wait on a person for it.

#### Scenario: A read tool finds the source
- **WHEN** the first proposal answers "Where is the sample function?" as a fact with no source, and the investigation reads `src/sample.py`
- **THEN** the item has no open question and no job failure

#### Scenario: No tool finds the source
- **WHEN** the investigation searches for a text that the repository does not hold and answers with no source
- **THEN** the item has the next step `retry`, `refine.failed_check` is `missing_source`, and `refine.failure` names the search call and its text

### Requirement: The plan says when web search is off for want of a provider
When refine had no web search in a round, the plan SHALL say so once, with the reason: the repository is private, its visibility could not be read, or no search provider is configured.

#### Scenario: No search provider
- **WHEN** refine plans a round on a public repository whose providers are all unconfigured
- **THEN** the report says that web search is off because no search provider is configured

#### Scenario: The keyless provider
- **WHEN** refine plans a round on a public repository with the default providers and no Firecrawl key
- **THEN** web search is on

### Requirement: The refine stop names the tool
When a refine investigation stops after a model response or tool call retry, the stop reason MUST record the tool name that failed or exceeded retries and the sorted list of registered tool names, with no raw reply text.

#### Scenario: A model calls a tool that the investigation did not register
- **WHEN** the investigation runs against a pydantic-ai `FunctionModel` that returns a tool call named `<text>` on every turn
- **THEN** the stop reason holds `tool=<text>` and the registered tool names

### Requirement: The refine stop records the output mode and the parts
When a refine investigation stops after a model response, the stop reason MUST record its structured-output mode and the `part_kind` values of each part in the last model response.

#### Scenario: The model returns text in place of the output call
- **WHEN** the investigation runs with `NativeOutput` against a pydantic-ai `FunctionModel` that returns a text part and no output tool call
- **THEN** the stop reason states `output_mode=NativeOutput` and `parts=[text]`

### Requirement: The search_code description identifies archive files as past plans
The `search_code` tool description in `src/devops_cli/roadmap/refine/refine_investigation.py` SHALL state that `openspec/changes/archive/` holds past plans and not the current state.

#### Scenario: Search description notes archive state
- **WHEN** the model of the investigation reads the description of `search_code` and searches `openspec/changes/archive/`
- **THEN** the model uses each match as a fact about a past plan, and not as a fact about the current state

### Requirement: A retry with a fact finding runs the investigation
When the request of a refine round holds a finding of the type `false_premise` or `ignores_existing_code` in `judge_findings`, refine SHALL run the investigation for the item, with the read tools on the pinned commit, even when every decision has its source. A round whose `judge_findings` is empty, or holds findings of other types and the failure text of an earlier try only, SHALL make no investigation request for that reason. The limit of tries and the soft-cap extension SHALL stay unchanged.

#### Scenario: A retry after a false premise
- **WHEN** a round retries an item whose `refine.judge_findings` holds a `false_premise` finding, and the proposal has no open question
- **THEN** refine makes one investigation request, whose document holds the finding in `judge_findings`

#### Scenario: A round with no fact finding
- **WHEN** a round retries an item whose findings are of the type `spec_delta_wrong`, or a first round has no finding, and the proposal has no open question
- **THEN** refine makes no investigation request

### Requirement: A parallel tool batch over the call limit gets one tool-less wrap-up turn
When a model reply in `investigate()` emits more parallel tool calls than remain in `tool_calls_limit` and at least one request remains in the budget, `investigate()` SHALL drop the unexecuted reply, record the `calls` limit hit, and send one wrap-up request with no function tools so the model can return its structured reply. If the wrap-up request still fails to produce a reply, `investigate()` SHALL keep the original `UsageLimitExceeded` stop.

#### Scenario: Parallel overshoot recovers on the wrap-up turn
- **WHEN** 5 tool calls have run out of a `tool_calls_limit` of 10 and the next reply emits 6 parallel tool calls
- **THEN** `investigate()` sends a wrap-up request with no function tools, records `RunLimit.CALLS` on the trace, and returns the structured reply

#### Scenario: Wrap-up refusal keeps the call-limit stop
- **WHEN** the model also calls a tool on the tool-less wrap-up request
- **THEN** `investigate()` stops with `UsageLimitExceeded` and `RunLimit.CALLS`

### Requirement: The search limit is an argument of InvestigationTools
`InvestigationTools` SHALL take the most web searches of one run as the constructor argument `max_searches`, with `CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES` (10) as its default, and `search_web` SHALL run at most `max_searches` searches. Refine's investigation SHALL construct `InvestigationTools` with no `max_searches` argument, so it keeps 10 searches.

#### Scenario: The default limit of the investigation
- **WHEN** `InvestigationTools` is constructed with no `max_searches` and the model sends 11 searches
- **THEN** the first 10 searches run and the 11th answers that the search limit for this item is reached

#### Scenario: A caller sets a limit of its own
- **WHEN** `InvestigationTools` is constructed with `max_searches=40` and the model sends 41 searches
- **THEN** the first 40 searches run and the 41st answers that the search limit for this item is reached

#### Scenario: Refine keeps its 10 searches and 3 fetches
- **WHEN** refine runs an investigation with the default settings
- **THEN** its `InvestigationTools` keeps 10 searches and its `PageFetch` keeps 3 page fetches, and the next call of each tool is refused
