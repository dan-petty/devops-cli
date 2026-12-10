# Proposal: plain-word code search queries, and the reason of a refused search

## Why
Issue #9274. GitHub refused 108 of about 2,280 code searches of the row `alternatives` with HTTP 422 in the 7 days to 2026-12-09 (4.7%). Each refused search adds 1 to `devops_cli_brain_references_total{provider="github-code",result="failed"}`, and the step marks the links of the item as incomplete.

- `_plain` (`src/devops_cli/roadmap/references/queries.py`) removes only a colon and a quote. A rule query is a code span of the item body, so a query can hold PromQL text, parentheses, angle brackets, `!=`, `=~` and CLI flags that start with `-`. GitHub search gives a meaning to a word that starts with `-` and to parentheses. The module docstring says "A query is plain words", but `_plain` does not make that true.
- The warning of `_ask` (`src/devops_cli/roadmap/references/step.py`) names only the class of the error. For a 422 whose errors have the code `missing`, `missing_field`, `invalid` or `already_exists`, gidgethub 6.0.1 names only the fields (`Validation Failed for 'q'`) and keeps GitHub's reason in the `errors` attribute. `_refused_error` (`src/devops_cli/github/error_classifier.py`) copies only `str(error)`, so no log line holds the reason.

## What Changes
- `_plain` keeps only the words of a query. A word holds letters, digits, `_`, `.`, `/` and `-`. Each other character splits words, and the `-` at the start of a word leaves it. The words `AND`, `OR` and `NOT` leave the query in each case, because GitHub search reads them as operators. So `devops_cli_github_requests_total`, `pydantic-ai` and `src/devops_cli/config/defaults.py` stay as they are. `_usable` applies `_plain` to the rule queries and to the model queries, and a second pass keeps the form.
- `_reason` of the error classifier adds each `errors[].message` of a 422 that gidgethub leaves out of its message, at most `CONST_MAX_ERROR_DETAIL_LENGTH` characters. Every caller of the GitHub session gets the reason, not only the reference step.
- The warning of `_ask` names the class and the text of the error. For a refused search, the text holds `HTTP 422` and GitHub's reason.
- The warning text is observable in the log and the query form is observable at GitHub, so the change has a delta of the capability `roadmap-alternatives/search`.
- `docs/roadmap/alternatives.md` states the new query form and the new warning.

## Capabilities
- Modified: `roadmap-alternatives/search` (the requirement `Rule queries come from the item body`, and a new requirement for the warning of a failed search).

## Impact
The step sends no search syntax to GitHub code search, so it spends fewer of the 10 code searches a minute on refused requests, and fewer items get incomplete reference links. The text of every 422 of the GitHub session can get longer, up to the same bound. Code that looks for a part of such a message still finds it. A query can get shorter. `_usable` drops a query that has fewer than 3 characters or no letter or digit after the change. The live checks of the after-merge group watch the share of hits. The change fits one pull request.

## Acceptance criteria

- A test in `tests/roadmap/references/test_reference_queries.py` gives `rule_queries` a body with a PromQL span, a flag span (`git fetch --prune`) and a span with an angle-bracket placeholder (`<UTC time>`). No result holds `( ) < > { } [ ] = ! ~ |`, and no word of a result starts with `-`. The words `devops_cli_github_requests_total`, `fetch` and `prune` stay in the results.
- A test proves that `merged_queries` gives the same normal form for a model query with these characters.
- A test in `tests/roadmap/references/test_reference_step.py` makes a provider raise the `GitHubOperationError` of a 422 with `errors[].message` set. The warning of `_ask` holds the class name `GitHubOperationError`, `HTTP 422` and that message. A test with a gidgethub error of the code `invalid` proves the same.
- The docstring at `src/devops_cli/roadmap/references/queries.py:12-13` tells the new normal form.
- Live check, 24 h after the release is live in Deployment `roadmap-service`: `sum(increase(devops_cli_github_requests_total{job="roadmap-service",resource="code_search",row="alternatives",status="422"}[24h]))` is less than 1. In the last 7 days it was 7 to 23 a day (20.7 in the 24 h to 22:40Z).
- Live check, 24 h after the release: `sum(increase(devops_cli_brain_references_total{provider="github-code",result="failed"}[24h]))` is 5 or less. It was 20.7 in the 24 h to 22:40Z. In 7 days the 503 and 408 answers failed about 3 searches, because the session sends a GET again after a 503.
- Live check, 7 d after the release: the share of hits does not drop. `sum(increase(devops_cli_brain_references_total{provider="github-code",result="hit"}[7d])) / sum(increase(devops_cli_brain_references_total{provider="github-code",result=~"hit|empty"}[7d]))` is 0.9 or more. Today it is 0.93.
- Live check, 7 d after the release: the LogQL query `sum(count_over_time({namespace="devops",container="service"} |= "failed at github-code" |= "GitHubOperationError" !~ "HTTP [0-9]{3}" [7d]))` is 0. Thus each such warning names its status. If a line holds `422`, its reason goes into a comment on this issue.

## Feasibility
- Reproduction step 1 of the issue on `origin/main` at 9151c3ef6 gives `['sum by (status)(increase(devops_cli_github_requests_total{row= refine }[1d]))', 'devops roadmap pause --until <UTC time>', 'git fetch --prune']`: the rule queries keep parentheses, braces, brackets, angle brackets and `--` flags.
- gidgethub 6.0.1 `sansio.decipher_response` raises `InvalidField(errors, "Validation Failed for 'q'")` for a 422 that has an error with the code `invalid`, and keeps each `errors[].message` in `InvalidField.errors` only. The new test `test_a_422_names_each_reason_that_gidgethub_leaves_out` failed on the base with the message `GitHub refused GET /user/keys (HTTP 422): Validation Failed for 'q', 'q', 'per_page'`.
- `DevOpsCLIError.__init__` masks its message with `mask_secrets`, and `FailedRequest.__str__` and `_reason` bound the parts of a classified message, so the warning can log `exc.message` as it is.
- GitHub's page "Searching code (legacy)" says: "You can't use the following wildcard characters as part of your search query" and "The search will simply ignore these symbols". The list is ``. , : ; / \ ` ' " = * ! ? # $ & + ^ | ~ < > ( ) { } [ ] @``. Thus a query that drops them loses no match. The step keeps `.` and `/`, because they join the parts of a metric name and of a path. The page "Understanding the search syntax" says: "To exclude all results that are matched by a qualifier, prefix the search qualifier with a hyphen (`-`)."

## Existing Tool Considered
- gidgethub (Apache-2.0, maintained) holds GitHub's reason in `InvalidField.errors` and `ValidationError.errors`. The classifier reads that attribute and parses no answer of its own.
- No maintained library turns a code span into a valid GitHub code search query. The alternatives check of the issue found none: `search-query-parser` is a JavaScript package that only splits operators. The build uses the standard library `re`, one pattern and two lines. Cost to build: about 15k tokens and 30 minutes. Cost to keep: none past the tests of this change.
- Internal code that the change deletes: the two `str.replace` calls of `_plain`, and the two copies of `str(error)[:CONST_MAX_ERROR_DETAIL_LENGTH]` in `_refused_error` and `_refused_identity_error`, which now call `_reason`.
