## MODIFIED Requirements

### Requirement: An async caller awaits the decision
`ResolverChain` SHALL provide `adecide`, awaiting `build_agent(...).run(...)` inside an active event loop without raising `RuntimeError`, while sync `decide` uses `build_agent(...).run_sync(...)` without a blocking portal or `asyncio.run`. Both SHALL write the same decision record and counts.

#### Scenario: A caller awaits adecide
- **WHEN** A coroutine awaits `chain.adecide(given, subject=1)` with a fake decision model
- **THEN** It returns the decision of the model, writes one decision record and raises no error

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

## ADDED Requirements

### Requirement: Decision spans omit prompt and question content
When telemetry runs with `InstrumentationSettings(include_content=False)`, the `decide` span of a Jev call SHALL record question names, probabilities, thresholds, and token usage, and SHALL record neither state text nor question text.

#### Scenario: Span privacy check
- **WHEN** A test runs one decision with `InstrumentationSettings(include_content=False)` and inspects captured spans
- **THEN** The `decide` span includes question names, answers/probabilities, thresholds, and usage tokens, and excludes state text and question text
