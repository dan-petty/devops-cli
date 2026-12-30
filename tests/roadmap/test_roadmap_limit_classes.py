"""Every numeric limit of the roadmap jobs has a class, and the limits fit the windows (#3206).

The jobs carry limits in `config/constants.py` (`CONST_ROADMAP_*`) and `config/defaults.py`
(`DEFAULT_ROADMAP_*`). A limit cuts work, so each one is in the table below with the decision that
was made about it and the reason. The test fails when a limit is added with no entry, and when an
entry names a limit that no longer exists, so the table stays in step with the code.

The classes:

- `raised`: a cap that cut work short and now sits far above the old value.
- `guard`: the loop guard of a job, a high count of requests or tool calls that ends a model that
  loops before the Job deadline does. It is raised a lot and not removed.
- `window`: a share of the context window of the task, or a number that must fit the window.
- `setting`: a number that a person tunes, so it is a setting with a variable and a default.
- `kept`: a limit that an outside system sets, or a size that protects a person, a log, the memory
  or the secret masking. The reason says which.
- `other`: a schedule, an identifier or a policy value that no run is cut by.
"""

from __future__ import annotations

from typing import Final

import pytest

from devops_cli.config import constants, defaults
from devops_cli.config.defaults import (
    DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW,
    DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS,
)

CLASSES: Final = frozenset({"raised", "guard", "window", "setting", "kept", "other"})

REGISTRY_COUNTS: Final[tuple[tuple[str, str, str], ...]] = (
    ("prefix", "CONST_ROADMAP_", "tests/roadmap/test_roadmap_limit_classes.py"),
    ("prefix", "DEFAULT_ROADMAP_", "tests/roadmap/test_roadmap_limit_classes.py"),
)

# Constants that the change took out. A test holds that none comes back.
REMOVED: Final[tuple[str, ...]] = (
    # The output tokens of a stage run are in its messages, which the window holds.
    "CONST_ROADMAP_STAGE_MAX_OUTPUT_TOKENS",
    # The output cap of a reply is a share of the window: `CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE`.
    "CONST_ROADMAP_IMPLEMENT_MAX_OUTPUT_TOKENS",
    # The time limits are settings: `DEFAULT_ROADMAP_IMPLEMENT_*_TIMEOUT_SECONDS`.
    "CONST_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS",
    "CONST_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS",
    "CONST_ROADMAP_IMPLEMENT_MONITOR_TIMEOUT_SECONDS",
    # The default ceiling follows the loaded step budget: `CONST_ROADMAP_IMPLEMENT_CEILING_FACTOR`.
    "DEFAULT_ROADMAP_IMPLEMENT_STEP_TOKEN_CEILING",
    # The returns of a refused stage reply are a setting: `DEFAULT_ROADMAP_STAGE_GATE_RETURNS`.
    "CONST_ROADMAP_STAGE_GATE_RETURNS",
    # The repair rounds of the review are a setting: `DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS`.
    "CONST_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS",
    # The limits that end an attempt are settings (#5440): `DEFAULT_ROADMAP_*` of the same job. The
    # ceiling of a setting is `CONST_ROADMAP_LIMIT_CEILING_FACTOR` times its default.
    "CONST_ROADMAP_STAGE_GATE_RETURNS_CEILING",
    "CONST_ROADMAP_STAGE_GATE_RETURN_EXTENSIONS",
    "CONST_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS_CEILING",
    "CONST_ROADMAP_STAGE_PLAN_DEFECT_LIMIT",
    "CONST_ROADMAP_STAGE_MAX_REQUESTS",
    "CONST_ROADMAP_STAGE_TOOL_MAX_CALLS",
    "CONST_ROADMAP_STAGE_PLAN_CALLS_ADVISED",
    "CONST_ROADMAP_STAGE_PLAN_CALLS_NOTICE",
    "CONST_ROADMAP_STAGE_REVIEW_CALLS_ADVISED",
    "CONST_ROADMAP_STAGE_REVIEW_CALLS_NOTICE",
    "CONST_ROADMAP_IMPLEMENT_MAX_REQUESTS",
    "CONST_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS",
    "CONST_ROADMAP_IMPLEMENT_MAX_REFUSALS",
    "CONST_ROADMAP_IMPLEMENT_MAX_CONSECUTIVE_REFUSALS",
    "CONST_ROADMAP_IMPLEMENT_TOOL_RETRIES",
    "CONST_ROADMAP_IMPLEMENT_MODEL_RESENDS",
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_CALLS",
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_MAX_REFUSED",
    "CONST_ROADMAP_FIX_PLAN_HEAD_ATTEMPTS",
    "CONST_ROADMAP_FIX_PLAN_REVISIONS",
    # Unread stage budget constant deleted (#8431).
    "DEFAULT_ROADMAP_STAGE_STEP_TOKENS",
    # Replaced by DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES (#5024)
    "DEFAULT_ROADMAP_STAGE_READY_INTERVAL_MINUTES",
    "DEFAULT_ROADMAP_PR_CONFLICTS_INTERVAL_MINUTES",
    # The review reads no page of runs (#6603), so the page cap of 1,000 is gone. It splits a slice
    # at the count cap `CONST_ROADMAP_REVIEW_RUN_COUNT_CAP`.
    "DEFAULT_ROADMAP_REVIEW_RUN_RESULT_CAP",
    # Shell refusal limits removed when implement switched to the stock shell (#6527).
    "DEFAULT_ROADMAP_IMPLEMENT_MAX_REFUSALS",
    "DEFAULT_ROADMAP_IMPLEMENT_MAX_CONSECUTIVE_REFUSALS",
    "DEFAULT_ROADMAP_IMPLEMENT_EXTENSION_MAX_REFUSED",
    # `read_issue` uses `#6167` window-fit and paged full comment reads (#6189).
    "CONST_ROADMAP_STAGE_ISSUE_COMMENTS",
    "CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS",
    # Removed when `retitle` moved to a status-lane sweep step (#5507).
    "DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES",
    # Moved to `roadmap.finding_issues` settings without completed-issue bonus (#8890).
    "CONST_ROADMAP_FINDING_ISSUE_RUN_CAP",
    "CONST_ROADMAP_FINDING_ISSUE_WEEKLY_CAP",
    "CONST_ROADMAP_FINDING_ISSUE_MAX_FINDINGS",
)

LIMITS: Final[dict[str, tuple[str, str]]] = {
    # ── Refine investigation ──────────────────────────────────────────────────────────────
    "DEFAULT_ROADMAP_INHERIT_INTERVAL_MINUTES": (
        "other",
        "schedule interval of the priority-inheritance row (#5510)",
    ),
    "DEFAULT_ROADMAP_RECOVER_INTERVAL_MINUTES": (
        "other",
        "schedule interval of the checkout recovery poll row (#5524)",
    ),
    "CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS": (
        "guard",
        "was 12; the window ends the run first",
    ),
    "CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS": (
        "guard",
        "was 20; the window ends the run first",
    ),
    "CONST_ROADMAP_REFINE_RUN_SECONDS": (
        "kept",
        "half of the 3,600 s of the refine Workflow, so a late proposal run leaves time for the judge (#11390)",
    ),
    "CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS": (
        "guard",
        "the requests of one review of a refine proposal; a review reads a few files",
    ),
    "CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS": (
        "guard",
        "the tool calls of one review of a refine proposal",
    ),
    "CONST_ROADMAP_REVIEW_RUN_MAX_REQUESTS": (
        "guard",
        "the requests of one run with read tools of a review, as measured",
    ),
    "CONST_ROADMAP_REVIEW_RUN_MAX_TOOL_CALLS": (
        "guard",
        "the tool calls of one run with read tools of a review, as measured",
    ),
    "CONST_ROADMAP_REFINE_INVESTIGATION_TURN_CALLS": (
        "kept",
        "the calls one turn can make; sets when the tools go",
    ),
    "CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES": (
        "kept",
        "retries for a reply that breaks the schema; a stuck model fails again",
    ),
    "DEFAULT_ROADMAP_STAGE_PLAN_DEFECT_LIMIT": (
        "setting",
        "stops a stage job that refuses the plan of one body again and again, so the item returns to New and the model lane goes to the other items; a setting since #5440",
    ),
    "CONST_ROADMAP_STAGE_REFUSED_REPLY_MAX_BYTES": (
        "kept",
        "the size of a refused reply that the job keeps for a person; protects the data volume",
    ),
    "CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS": (
        "kept",
        "the size of the problem text of a refused reply that the job keeps for a person",
    ),
    "CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN": (
        "kept",
        "the violations that a failure line, a log line and the refused file name; protects a log",
    ),
    "CONST_ROADMAP_STAGE_VIOLATION_TEXT_MAX_CHARS": (
        "kept",
        "the size of the text of one violation; protects a log and the secret masking",
    ),
    "CONST_ROADMAP_REFINE_TOOL_MAX_LINES": (
        "raised",
        "was 120; a tool answer, bounded by the window",
    ),
    "CONST_ROADMAP_REFINE_TOOL_MAX_CHARS": (
        "raised",
        "was 4000; a tool answer, bounded by the window",
    ),
    "CONST_ROADMAP_INVESTIGATION_REPLY_WINDOW_SHARE": (
        "window",
        "the share of the window kept for the reply",
    ),
    "CONST_ROADMAP_INVESTIGATION_COMPACT_FRACTION": (
        "window",
        "the share of the window at which a run compacts its history (#10678)",
    ),
    "CONST_ROADMAP_INVESTIGATION_COMPACT_TARGET_FRACTION": (
        "window",
        "the share of the window that a compaction leaves (#10678)",
    ),
    "CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES": (
        "kept",
        "the size of an incident body: the error lines of each failed job (#11588)",
    ),
    "CONST_ROADMAP_INCIDENT_FAILED_LOGS": (
        "kept",
        "the logs that an incident reads below the deadline of its Job (#11588)",
    ),
    "CONST_ROADMAP_INCIDENT_LOG_LINE_CHARS": (
        "kept",
        "the size of an incident body: one error line of a log (#11588)",
    ),
    "CONST_ROADMAP_INCIDENT_LOG_TIMEOUT_SECONDS": (
        "kept",
        "5 log reads stay below the deadline of the Job (#11588)",
    ),
    "CONST_ROADMAP_INVESTIGATION_MAX_BLOB_BYTES": ("kept", "the memory of one tool answer"),
    "CONST_ROADMAP_PHASE_PATCH_MAX_BYTES": (
        "guard",
        "the most bytes of the patch of the agent phase that publish reads as data (#6601)",
    ),
    "CONST_ROADMAP_PHASE_JSON_MAX_BYTES": (
        "guard",
        "the most bytes of each JSON output of the agent phase that publish reads as data (#6601)",
    ),
    "CONST_ROADMAP_REFINE_STATE_MAX_BYTES": (
        "kept",
        "the memory of a refine phase that reads a file of a phase with the App key (#10265)",
    ),
    "CONST_ROADMAP_DOCS_AUDIT_GROUPS_MAX_BYTES": (
        "guard",
        "the most bytes of the docs-audit groups that publish reads as data (#9270)",
    ),
    "CONST_ROADMAP_INFRA_OUTPUT_MAX_BYTES": (
        "guard",
        "the most bytes of the output of an infra row that publish reads as data (#9286)",
    ),
    "CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS": (
        "kept",
        "the lychee default for one request; a Pages server answers in less than 1 s (#8889)",
    ),
    "CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES": (
        "kept",
        "retries of one lychee request after a network fault; a 404 is not retried (#8889)",
    ),
    "CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS": (
        "guard",
        "ends a lychee run that hangs with a named error before the Workflow deadline (#8889)",
    ),
    "CONST_ROADMAP_REFINE_MAX_BODY_CHARS": (
        "kept",
        "GitHub: an issue body holds 65,536 characters",
    ),
    "CONST_ROADMAP_REFINE_MAX_SEARCH_QUERIES": ("raised", "was 3; web searches of one item"),
    "CONST_ROADMAP_REFINE_SEARCH_RESULTS_PER_QUERY": (
        "kept",
        "the size of the answer of one search; the cap on characters bounds it",
    ),
    "CONST_ROADMAP_PAGE_FETCH_MAX": (
        "kept",
        "page fetches of one item; each one loads a page in the browser server",
    ),
    "DEFAULT_ROADMAP_RESEARCH_MAX_CALLS_PER_RUN": (
        "setting",
        "the most ask-mode research tool calls one roadmap run may make (#3915)",
    ),
    "DEFAULT_ROADMAP_RESEARCH_ANSWER_EXPIRY_DAYS": (
        "setting",
        "the days a research answer stays fresh in the index before a refresh (#3915)",
    ),
    "CONST_ROADMAP_PAGE_FETCH_MAX_CHARS": (
        "kept",
        "the size of one page answer; the same as another tool answer, bounded by the window",
    ),
    "CONST_ROADMAP_REFINE_MAX_PATHS_PER_SYMBOL": (
        "kept",
        "paths in the context; the context says how many it left out, and the tools read the rest",
    ),
    "CONST_ROADMAP_REFINE_DEFINITIONS_PER_SYMBOL": (
        "kept",
        "definition lines in the context; the context says how many it left out, and the tools read the rest",
    ),
    "CONST_ROADMAP_REFINE_CONTEXT_MAX_TOKENS": (
        "window",
        "context of the proposal request; fixed, so a larger window gives no larger request",
    ),
    "CONST_ROADMAP_REFINE_MAX_SPECS": ("raised", "was 5; specs named in the context"),
    "CONST_ROADMAP_REFINE_MAX_REQUIREMENTS_PER_SPEC": (
        "raised",
        "was 40; requirement names that a plan needs for MODIFIED",
    ),
    "CONST_ROADMAP_REFINE_MAX_COMMENTS_PER_ITEM": (
        "kept",
        "stops a loop of replies between refine and another bot",
    ),
    "CONST_ROADMAP_REFINE_COMMENT_CAP_WINDOW_HOURS": ("kept", "the period of the cap above"),
    "CONST_ROADMAP_REFINE_MAX_REPLIES": ("raised", "was 5; replies of people that reach the model"),
    "CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS": ("raised", "was 1024; one reply of a person"),
    "CONST_ROADMAP_REFINE_MAX_BLOCK_PATHS": ("kept", "bounds the GitHub reads of each round"),
    "CONST_ROADMAP_REFINE_MAX_WAIT_CHECKS": ("kept", "bounds the GitHub reads of each round"),
    "CONST_ROADMAP_REFINE_MAX_TRIES": (
        "kept",
        "stops a refine job that fails on the same body, so the item waits on a body edit",
    ),
    "CONST_ROADMAP_REFINE_MAX_TRIES_CEILING": (
        "kept",
        "hard ceiling of tries when judge open findings keep falling (#4867)",
    ),
    "CONST_ROADMAP_REFINE_MIN_OPTIONS": (
        "other",
        "a policy value: the review of options of SECURITY.md (Agent Steps) compares 2 or more",
    ),
    "CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS": (
        "kept",
        "bounds the steps of one agent route that a person runs in order",
    ),
    # ── Stage ─────────────────────────────────────────────────────────────────────────────
    "CONST_ROADMAP_LIMIT_CEILING_FACTOR": (
        "other",
        "the ceiling of each setting that ends an attempt, as a factor of its default (#5440); it bounds a setting, no run is cut by it",
    ),
    "CONST_ROADMAP_STAGE_LOG_MAX_COUNT": ("raised", "was 20; commits of one `git_log` answer"),
    "CONST_ROADMAP_STAGE_MAP_MAX_FILES": ("raised", "was 20; files of one `repo_map` answer"),
    "CONST_ROADMAP_STAGE_MAP_LINE_CHARS": (
        "kept",
        "one line of the map; the lines of the map fit one tool answer",
    ),
    "CONST_ROADMAP_STAGE_SPEC_MAX_CHARS": ("raised", "was 8000; one `read_spec` answer"),
    "CONST_ROADMAP_STAGE_CONTEXT_MAX_TOKENS": (
        "window",
        "context of the first plan request; fixed, so a larger window gives no larger request",
    ),
    "CONST_ROADMAP_STAGE_BODY_MAX_TOKENS": (
        "window",
        "body of the item in the first plan request; fixed, as the context cap is",
    ),
    "CONST_ROADMAP_STAGE_COMMENTS_MAX_TOKENS": (
        "window",
        "comments of the item in the first plan request, out of the room of the body and the "
        "context; the older ones go to an index",
    ),
    "CONST_ROADMAP_STAGE_REFERENCE_NAME_MAX_CHARS": (
        "kept",
        "the text `references` searches for; a name is short, and a longer text is no name",
    ),
    "CONST_ROADMAP_STAGE_REFERENCE_MAX_FILES": (
        "kept",
        "files of one `references` answer; the answer says how many it left out",
    ),
    "CONST_ROADMAP_STAGE_REFERENCE_LINES_PER_FILE": (
        "kept",
        "line numbers shown for a file; the count of the file is exact",
    ),
    "CONST_ROADMAP_STAGE_ISSUE_BODY_CHARS": (
        "kept",
        "GitHub text in one `read_issue` answer; the tool cuts data it did not write",
    ),
    "CONST_ROADMAP_STAGE_ISSUE_TITLE_CHARS": (
        "kept",
        "GitHub text in one title or label of a tool answer",
    ),
    "CONST_ROADMAP_STAGE_FIND_MAX_RESULTS": (
        "kept",
        "items of one `find_issues` answer; one request to the search of GitHub",
    ),
    "CONST_ROADMAP_STAGE_FIND_TERMS_MAX_CHARS": (
        "kept",
        "the terms of one search; the search of GitHub reads a short query",
    ),
    "CONST_ROADMAP_STAGE_SEARCH_LIMIT": (
        "kept",
        "web searches of one stage run; protects the web search service",
    ),
    "CONST_ROADMAP_STAGE_PROBE_MAX_COMMANDS": (
        "kept",
        "git commands of one premise probe; the probe runs in the process of the job",
    ),
    "CONST_ROADMAP_STAGE_PROBE_DEFINITION_LINES": ("kept", "lines of definition the probe shows"),
    "CONST_ROADMAP_DEFINITION_READ_FILES": (
        "kept",
        "files of other languages that one definition lookup reads whole; protects the memory of the job, and a lookup that leaves files out and finds no definition is undecided",
    ),
    "CONST_ROADMAP_STAGE_VERIFY_BODY_MAX_TOKENS": (
        "kept",
        "a review task that sets no window has the default of 32,768 tokens, which is already under the 51,000 tokens that the three caps give",
    ),
    "CONST_ROADMAP_STAGE_VERIFY_FILE_MAX_TOKENS": ("kept", "same reason as the body cap"),
    "CONST_ROADMAP_STAGE_VERIFY_MAX_FILES": ("kept", "same reason as the body cap"),
    "CONST_ROADMAP_STAGE_ORPHAN_AGE_SECONDS": (
        "kept",
        "the age of a pending mark before the stage job judges it; a younger mark can belong to a run that still pushes",
    ),
    "CONST_ROADMAP_STAGE_JOB_DEADLINE_SECONDS": (
        "kept",
        "the activeDeadlineSeconds of CronJob roadmap-stage, which a gate check holds equal; the p99 of a stage round was 6,547 s (#5483)",
    ),
    "CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS": (
        "kept",
        "the time between the end of the time budget of a stage Job and its deadline, for the publish (#5483, #8522)",
    ),
    "CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS": (
        "kept",
        "the least time of the budget for the check of a plan and its repair; the longest check of the trial took 754 s (#12055)",
    ),
    "CONST_ROADMAP_STAGE_JOB_OVERRUN_SECONDS": (
        "kept",
        "the time past the recorded deadline before the stage row deletes a stage Job that still runs; the Job controller and the check-in of the pod come first (#4559)",
    ),
    "CONST_ROADMAP_FIX_CHECKS_JOB_MARGIN_SECONDS": (
        "kept",
        "the time between the step limit of a fix-checks Job and its deadline: the pod start, the clone, tier 1, the push and the request at the limit (#5027)",
    ),
    "CONST_ROADMAP_FIX_CHECKS_JOB_MIN_MARGIN_SECONDS": (
        "guard",
        "the least time between the step limit of a fix-checks Job and its deadline, by ADR 0048: the start of a pod takes up to 108 s (#5027)",
    ),
    "CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS": (
        "other",
        "a schedule: the first wait before the next attempt of a fix unit whose Job left no result line (#5027)",
    ),
    "CONST_ROADMAP_FIX_CHECKS_RETRY_CAP_SECONDS": (
        "other",
        "a schedule: the longest wait before the next attempt of a fix unit (#5027)",
    ),
    "CONST_ROADMAP_IMPLEMENT_FREE_SKIPS": (
        "kept",
        "the implement Jobs of one item in a row that leave it out and stop nothing; the next one stops the item, so a lasting disagreement makes no Job without end (#8001)",
    ),
    "CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS": (
        "kept",
        "the implement Jobs of a repository in a row that fail at their start before the Service holds the lane; the next stops would have the same cause (#11389)",
    ),
    "CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS": (
        "kept",
        "the time after the last start failure when one test Job may run on the same runner image, so a held lane makes at most one Job an hour (#11389)",
    ),
    "CONST_ROADMAP_STAGE_FREE_EVICTIONS": (
        "kept",
        "the evicted stage Jobs on one body that cost no failure wait; a later eviction counts toward the split of the item (#4559)",
    ),
    "CONST_ROADMAP_VERIFY_RECALL_FLOOR": (
        "other",
        "the recall that the verify eval must reach; a score bar, not a limit of a job",
    ),
    "CONST_ROADMAP_VERIFY_GOOD_RETURNING_CEILING": (
        "other",
        "the mean of the findings that return a good plan in the verify eval; a score bar, not a limit of a job (#5411)",
    ),
    "DEFAULT_ROADMAP_BRANCH_RUNS": (
        "setting",
        "default runs of one item at the same time (#5533, AW-J5); already a setting",
    ),
    "DEFAULT_ROADMAP_STAGE_LIMIT": ("setting", "items of one stage round; already a setting"),
    "DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT": (
        "setting",
        "open Planned items at which the stage job plans only P0 and P1 items; already a setting",
    ),
    "DEFAULT_ROADMAP_STAGE_ENGINE_SHARE": (
        "setting",
        "percentage of stage attempts routed to the Kilo engine (#7269); already a setting",
    ),
    # ── Alternatives ──────────────────────────────────────────────────────────────────────
    "CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES": ("raised", "was 3; web searches of one item"),
    "CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT": (
        "kept",
        "the cost of the fast lane for new P0 and P1 items: 4 items a round at 0.0034 USD each (#9817)",
    ),
    "CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS": (
        "other",
        "a delay, not a cut: a new item waits for its Priority to settle, 15 of 17 drops come within 10 minutes (#9817)",
    ),
    "CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS": (
        "raised",
        "was 6; deps.dev and GitHub reads of one item",
    ),
    "CONST_ROADMAP_ALTERNATIVES_SEARCH_RESULTS": ("kept", "the size of the answer of one search"),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_MAX_CODE_SEARCHES": (
        "kept",
        "GitHub answers 10 code searches a minute, and the items of a round share them",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_MAX_FACT_READS": (
        "kept",
        "the requests of one item to GitHub, deps.dev and a documentation host",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_SECONDS": (
        "kept",
        "the time that the reference step of one item adds to a round",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_MAX_LINKS": (
        "kept",
        "the links of a kind that a person reads in the block of an issue",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_SEARCH_RESULTS": (
        "kept",
        "the size of the answer of one code search",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_SPAN_LINES": (
        "kept",
        "the lines of one permalink that a person reads",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_QUERY_CHARS": (
        "kept",
        "GitHub refuses a search query over 256 characters",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_DOC_TIMEOUT_SECONDS": (
        "kept",
        "the one request of a documentation page ends inside the time bound of the step",
    ),
    "CONST_ROADMAP_ALTERNATIVES_REFERENCE_RELEVANCE_SECONDS": (
        "kept",
        "the decision requests of 3 links end inside the time bound of the step",
    ),
    "CONST_ROADMAP_ALTERNATIVES_MAX_BODY_TOKENS": (
        "raised",
        "was 4096; a quarter of the planner window",
    ),
    "CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS": (
        "window",
        "an eighth of the planner window; the options of the ADRs",
    ),
    "CONST_ROADMAP_ALTERNATIVES_MAINTAINED_DAYS": (
        "other",
        "the policy that says a tool is maintained",
    ),
    # ── The brain index of the alternatives results (#4676) ───────────────────────────────
    "CONST_ROADMAP_RUN_RECORD_TTL_SECONDS": (
        "other",
        "30 days (#4589); the record of a run expires, and no run is cut by it",
    ),
    "CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS": (
        "other",
        "45 days; an entry with no write expires, and the next sync writes it again",
    ),
    "CONST_ROADMAP_BRAIN_SYNC_MAX_ISSUES": (
        "kept",
        "issues that one sync copies; the watermark keeps the rest for the next round",
    ),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_REFS": ("kept", "references of one item entry (ADR 0072 item 1)"),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_NEAR": ("kept", "near items of one item entry (ADR 0072 item 1)"),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_USES": ("kept", "used entries that one item entry names"),
    "CONST_ROADMAP_BRAIN_DIGEST_MAX_TOKENS": (
        "window",
        "the brain digest of one check (ADR 0071 item 1); a quarter of the ADR cap",
    ),
    "CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_ENTRIES": (
        "kept",
        "entries of one job digest (#11724); the log line counts the entries that it leaves out",
    ),
    "CONST_ROADMAP_BRAIN_JOB_DIGEST_MAX_BYTES": (
        "kept",
        "bytes of one job digest (#11724); the brain store has a cap over all of its hashes",
    ),
    "CONST_ROADMAP_BRAIN_JOB_DIGEST_TTL_SECONDS": (
        "other",
        "3 days; a digest with no write expires, and the next repair step writes it again",
    ),
    "CONST_ROADMAP_BRAIN_PROPOSALS_MAX_BYTES": (
        "kept",
        "bytes of the proposals file of one agent; the wrapper drops and counts a longer file (#9695)",
    ),
    "DEFAULT_ROADMAP_RETITLE_LIMIT": ("setting", "items that one retitle run examines"),
    "CONST_ROADMAP_RETITLE_FORMS_CACHE_SIZE": (
        "kept",
        "repositories whose issue forms one process holds",
    ),
    "CONST_ROADMAP_RETITLE_FORMS_CACHE_SECONDS": (
        "other",
        "the age at which held issue forms are read again",
    ),
    "CONST_ROADMAP_METRICS_CLONE_MAX_AGE_SECONDS": (
        "other",
        "the age of the shared clone at which the labels file is read from GitHub again (#11680)",
    ),
    "DEFAULT_ROADMAP_ALTERNATIVES_LIMIT": ("kept", "items of one round"),
    "DEFAULT_ROADMAP_ALTERNATIVES_FIRST_PASS_LIMIT": (
        "setting",
        "items of one round while an item has no check",
    ),
    "DEFAULT_ROADMAP_ALTERNATIVES_RECHECK_DAYS": ("other", "the age at which a check is old"),
    "DEFAULT_ROADMAP_ALTERNATIVES_RETRY_DAYS": (
        "other",
        "the wait before a failed check is tried again",
    ),
    "CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES": (
        "other",
        "the tries soon after a failure of the infrastructure; each later try waits the setting",
    ),
    "DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES": ("other", "a schedule"),
    # ── Implement ─────────────────────────────────────────────────────────────────────────
    "DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS": (
        "setting",
        "was 80; the loop guard of a step, with the Job deadline as the only other stop of a looping model; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS": (
        "setting",
        "was 240; the loop guard of a step, with the Job deadline as the only other stop of a looping model; a setting since #5440",
    ),
    "CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE": (
        "window",
        "the output cap of a reply is the window divided by this",
    ),
    "CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS": ("raised", "was 3000; a sixteenth of the window"),
    "CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS": (
        "window",
        "comments of the item in the inputs of a step, as much as one packed file and never more "
        "than the room under the window",
    ),
    "CONST_ROADMAP_COMMENT_INDEX_CHARS": (
        "kept",
        "the label of a line of the index of the comments",
    ),
    "CONST_ROADMAP_IMPLEMENT_OUTPUT_TAIL_LINES": (
        "kept",
        "lines of command output in a stop report",
    ),
    "CONST_ROADMAP_IMPLEMENT_LOG_CHARS": (
        "raised",
        "was 6000; the log of a failed check for the fix step",
    ),
    "CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS": (
        "kept",
        "the rule of the project: a pull request body holds 1,000 characters",
    ),
    "CONST_ROADMAP_IMPLEMENT_LAST_MESSAGE_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person",
    ),
    "CONST_ROADMAP_IMPLEMENT_REASON_PATHS": ("kept", "paths in a stop reason, read by a person"),
    "CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person; the end of a log holds the failure",
    ),
    "CONST_ROADMAP_IMPLEMENT_REASON_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person",
    ),
    "CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS": (
        "kept",
        "one Job log line that Loki reads; the stop comment keeps the whole reason",
    ),
    "CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS": (
        "kept",
        "fits the reason above with the line that names the stage",
    ),
    "CONST_ROADMAP_IMPLEMENT_PLAN_CHARS": (
        "kept",
        "the end of the output of openspec validate in a reason, read by a person",
    ),
    # ── The shared keys of valkey-roadmap (#4563) ─────────────────────────────────────────
    "CONST_ROADMAP_DELIVERY_MARK_SECONDS": (
        "kept",
        "the 24 hours in which GitHub can send a delivery again; a later repeat is a new delivery",
    ),
    "CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS": (
        "other",
        "the most time before a waiting request reads the windows again; it cuts no request",
    ),
    "CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS": (
        "other",
        "the least wait for a full window, so a request does not read it again at once",
    ),
    "CONST_ROADMAP_WINDOW_WAIT_LOG_SECONDS": (
        "other",
        "the wait of a request after which the log names the full window; it cuts no request",
    ),
    "CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS": (
        "kept",
        "the deadline of the Workflow `roadmap-task` sets it: 5 minutes less than 3600 seconds",
    ),
    "CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES": ("kept", "lines of the Job log in a comment"),
    "DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS": (
        "setting",
        "was 600; under the router timeout of the gateway",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_COMMAND_TIMEOUT_SECONDS": ("setting", "was 900"),
    "DEFAULT_ROADMAP_MCP_TIMEOUT_SECONDS": (
        "setting",
        "the time a remote MCP tool call can run before timing out",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_STALL_SECONDS": (
        "setting",
        "was 2400; above the longest silent wait (the watch of 3600 s) by 600 s",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS": (
        "setting",
        "was 3600; above the stall by a row and a tick",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_DEADLINE_CEILING_SECONDS": (
        "kept",
        "the cap of the admission policy of the Service's Jobs",
    ),
    "CONST_ROADMAP_IMPLEMENT_DEADLINE_CAP_SECONDS": (
        "kept",
        "the cap of the admission policy of the Service's Jobs",
    ),
    "CONST_ROADMAP_IMPLEMENT_DEADLINE_LOG_LINES": (
        "kept",
        "the lines of the log whose digest shows progress",
    ),
    "CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS": (
        "guard",
        "the wait of an unschedulable pod before the Service frees its lane slot (#10615)",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS": (
        "setting",
        "already a setting; the repair turns of a step",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS": (
        "setting",
        "a setting (#3053); above one verification command (1800 s) and a few model calls",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM": (
        "setting",
        "already a setting; the Jobs that continue the run of one item",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_LIMIT": ("kept", "items of one round"),
    "DEFAULT_ROADMAP_IMPLEMENT_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS": (
        "setting",
        "was 1; parallel implement Jobs for disjoint items of one repository",
    ),
    # ── Shared by the jobs ────────────────────────────────────────────────────────────────
    "CONST_ROADMAP_RUN_ERROR_CHARS": ("kept", "the error text in a log and a reason"),
    "CONST_ROADMAP_RUN_ERROR_READ_CHARS": ("kept", "the secret masking is slower than linear"),
    "CONST_ROADMAP_RUN_TRACE_ARGUMENT_CHARS": ("kept", "the argument of a tool call in a trace"),
    "CONST_ROADMAP_INBOX_CLAIM_DAYS": ("other", "the age at which a claim of an item ends"),
    "CONST_ROADMAP_INBOX_LABEL_NAMES": ("kept", "labels of an item in the inbox"),
    "CONST_ROADMAP_INTAKE_FIXED_WINDOW_DAYS": (
        "window",
        "age of a fix that intake compares with a candidate (#5509)",
    ),
    "CONST_ROADMAP_INTAKE_FLAG_HOLD_DAYS": (
        "kept",
        "how long the stage job leaves out an item that intake flagged as fixed before (#5509)",
    ),
    "DEFAULT_ROADMAP_INTAKE_SHORTLIST": (
        "kept",
        "candidates the model judges; sized with the embedding model of intake",
    ),
    "DEFAULT_ROADMAP_INTAKE_TEXT_CHARS": (
        "kept",
        "the text that intake embeds; sized with the embedding model",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS": (
        "kept",
        "members of a shortlist that the model of the consolidation job reads",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_JUDGED": (
        "kept",
        "shortlists that one consolidate run judges with the model; the option --limit sets it",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_TEXT_CHARS": (
        "kept",
        "the text of one item that the judge of the consolidation job reads",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD": (
        "kept",
        "the USD that one judge call costs; the model gateway sets the price (#6596)",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION": (
        "other",
        "open items that may cite one path before the citation shows no shared cause",
    ),
    "CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS": (
        "kept",
        "an Alertmanager read with no answer fails the incident step before its Job deadline (#9469)",
    ),
    "CONST_ROADMAP_INCIDENT_PROMETHEUS_TIMEOUT_SECONDS": (
        "kept",
        "a Prometheus read with no answer fails the incident step before its Job deadline (#10320)",
    ),
    "CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES": (
        "other",
        "how long a release runs before its live check reads it (#12179)",
    ),
    "CONST_ROADMAP_RELEASE_CHECK_DUE_MINUTES": (
        "other",
        "how long a release stays due, so each release gets 2 runs of the live check (#12179)",
    ),
    "CONST_ROADMAP_RELEASE_CHECK_DEPLOYMENTS": (
        "kept",
        "one page of deployments holds each deployment of the last 90 minutes (#12179)",
    ),
    "CONST_ROADMAP_RELEASE_CHECK_TAGS": (
        "kept",
        "one page of tags holds each release of the last day (#12179)",
    ),
    "CONST_ROADMAP_RELEASE_CHECK_PROMETHEUS_TIMEOUT_SECONDS": (
        "kept",
        "a Prometheus read with no answer fails the live check before its Job deadline (#12179)",
    ),
    "CONST_ROADMAP_CONSOLIDATE_RUN_BUDGET_SECONDS": (
        "kept",
        "ends a consolidate run before the 900 s MCP tool limit (#4856)",
    ),
    "CONST_ROADMAP_CONSOLIDATE_REQUEST_TIMEOUT_SECONDS": (
        "kept",
        "caps one model request within the consolidate run budget (#4856)",
    ),
    "CONST_ROADMAP_CONSOLIDATE_MARGIN_SECONDS": (
        "kept",
        "safety margin reserved before the consolidate run budget ends (#4856)",
    ),
    "CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT": (
        "kept",
        "maximum shortlists accepted by consolidate to prevent timeout (#4856)",
    ),
    "CONST_ROADMAP_RECOVER_MAX_CLAIM_RELEASES": (
        "kept",
        "maximum idle agent claims released in one recover run (#8937)",
    ),
    "DEFAULT_ROADMAP_INTAKE_EXCERPT_CHARS": (
        "kept",
        "the excerpt of a candidate that the model reads",
    ),
    "DEFAULT_ROADMAP_INTAKE_REASON_CHARS": ("kept", "the reason of a decision in a comment"),
    "DEFAULT_ROADMAP_INTAKE_SNAPSHOT_MAX_AGE_HOURS": (
        "other",
        "a policy value (#4448): the age of the issue listing snapshot that makes a run read in full",
    ),
    "DEFAULT_ROADMAP_INTAKE_SNAPSHOT_OVERLAP_SECONDS": (
        "other",
        "a policy value (#4448): the overlap of the read of the changed issues; it cuts no work",
    ),
    "DEFAULT_ROADMAP_INTAKE_LIMIT": ("kept", "candidates of one round"),
    "CONST_ROADMAP_REVIEW_RUN_COUNT_CAP": (
        "kept",
        "GitHub sets it (#6603): the total_count of a filtered list of Actions runs stops at "
        "2,500; the review splits a slice at the cap, so it cuts no run",
    ),
    "DEFAULT_ROADMAP_REVIEW_OPENSPEC_WORKERS": (
        "other",
        "a policy value (#4692): the workers of the openspec show calls of a review; it cuts "
        "no work",
    ),
    "DEFAULT_ROADMAP_REFINE_LIMIT": ("raised", "was 3; items of one round"),
    "DEFAULT_ROADMAP_INBOX_DRAFT_DAYS": (
        "setting",
        "the age from which the inbox lists a draft of a job; roadmap.inbox.draft_days",
    ),
    "DEFAULT_ROADMAP_INBOX_WAIT_DAYS": (
        "setting",
        "the age from which the inbox marks a wait; roadmap.inbox.wait_days",
    ),
    "DEFAULT_ROADMAP_INTAKE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S": (
        "setting",
        "per-call timeout for an intake proposal request; roadmap.intake.call_timeout_s",
    ),
    "DEFAULT_ROADMAP_INTAKE_MAX_ATTEMPTS": (
        "setting",
        "maximum attempts on retryable 5xx in intake; roadmap.intake.max_attempts",
    ),
    "DEFAULT_ROADMAP_INTAKE_BACKOFF_S": (
        "setting",
        "backoff delay between retryable 5xx attempts in intake; roadmap.intake.backoff_s",
    ),
    "DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S": (
        "setting",
        "time budget of the model calls of one issue in intake; roadmap.intake.total_timeout_s",
    ),
    "CONST_ROADMAP_JEV_TIMEOUT_SECONDS": (
        "kept",
        "the wait for one Jev request; a stuck call falls back to the triage model",
    ),
    "CONST_ROADMAP_DECISION_POINT_MAX_SERIES": (
        "kept",
        "the bound on devops_cli_decision_point_total series: 92 from ADR 0044 section 7 "
        "(60 first catalogue, 24 three brain.* points, 8 resolve.question_class) plus 36 for "
        "the 3 soft-cap points, 12 each (#9116); protects the metrics store without cutting runs",
    ),
    "CONST_ROADMAP_DECISION_POINT_FIT_MIN_CASES": (
        "other",
        "minimum labelled outcomes required before fitting a soft-cap point for mode on (#4847)",
    ),
    "CONST_ROADMAP_DECISION_POINT_FIT_MIN_PER_LABEL": (
        "other",
        "minimum labelled outcomes per label required before enabling mode on (#4847)",
    ),
    "CONST_ROADMAP_STAGE_JEV_TIMEOUT_SECONDS": (
        "kept",
        "the wait for the Jev request of the verify screen; a stuck call runs the review",
    ),
    "CONST_ROADMAP_STAGE_JEV_USD_PER_MILLION_INPUT_TOKENS": (
        "other",
        "the price of Jev for the cost line of the screen evaluation; no run is cut by it",
    ),
    "CONST_ROADMAP_STAGE_SCREEN_BAR_SKIP": (
        "other",
        "the share of reviews that the bar of pilot 1 asks the screen to skip; no run is cut by it",
    ),
    "CONST_ROADMAP_JEV_EVAL_MAX_CALLS": (
        "kept",
        "the calls of one Jev comparison; protects the spend of an on-demand run",
    ),
    "DEFAULT_ROADMAP_REFINE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STALL_HOURS": (
        "setting",
        "the hours an item may remain in one phase before the alert counts it; a setting since #5495",
    ),
    "DEFAULT_ROADMAP_VERDICT_PARTIAL_SCORE": (
        "other",
        "the score of the verdict needs fix in the report of eval grades (#5968); a score, not a "
        "limit of a job",
    ),
    "CONST_ROADMAP_RELEASE_COMMENTS_WINDOW_HOURS": (
        "kept",
        "the releases that the first run of the release_comments row comments on",
    ),
    "CONST_ROADMAP_RELEASE_COMMENTS_LIST": ("kept", "the releases of one read"),
    "DEFAULT_ROADMAP_RELEASE_COMMENTS_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_CLEANUP_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_FIX_CONFLICT_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP": (
        "setting",
        "new (#5019); the soft cap of conflicting files for automated conflict resolution",
    ),
    "DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP": (
        "setting",
        "new (#5019); the hard cap of conflicting files for automated conflict resolution",
    ),
    "DEFAULT_ROADMAP_REVIEW_ROUNDS": (
        "setting",
        "new (#5969); the verdicts of one pull request, by the owner direction of 2026-11-16: "
        '"Repeat 2 or 3 times"',
    ),
    "DEFAULT_ROADMAP_REVIEW_INFRA_WAIT_HOURS": (
        "setting",
        "new (#6024); the hours that a head waits on CI infrastructure before a person decides",
    ),
    "DEFAULT_ROADMAP_REVIEW_TOKEN_BUDGET": (
        "setting",
        "new (#5969); the cap of the model call of one review, by the owner direction of "
        "2026-11-16 that gives each job a generous limit",
    ),
    "CONST_ROADMAP_TASK_MAX_REQUESTS": (
        "guard",
        "new (#11368); twice the count of a refine investigation; the token budget ends a run first",
    ),
    "CONST_ROADMAP_TASK_MAX_TOOL_CALLS": (
        "guard",
        "new (#11368); twice the count of a refine investigation, which ended an audit of 27 files",
    ),
    "DEFAULT_ROADMAP_TASK_TOKEN_BUDGET": (
        "setting",
        "new (#10748); the cap of the new tokens of one task run, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_READ_MAX_CHARS": (
        "setting",
        "new (#10768); the cap of the characters of one GitHub read answer, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_TIME_LIMIT_MINUTES": (
        "setting",
        "new (#10748); the cap of the minutes of one task run, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_MAX_ACTIONS": (
        "setting",
        "new (#10747); the cap of the actions of one task reply, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_PAGE_FETCH_MAX": (
        "setting",
        "new (#12081); the cap of the page fetches of one task run, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_MAX_SEARCH_QUERIES": (
        "setting",
        "new (#12081); the cap of the web searches of one task run, set in `roadmap.task`",
    ),
    "DEFAULT_ROADMAP_TASK_ALERTS_TOKEN_BUDGET": (
        "setting",
        "new (#12183); the cap of the new tokens of one alert run, set in `roadmap.task.alerts`",
    ),
    "DEFAULT_ROADMAP_TASK_ALERTS_TIME_LIMIT_MINUTES": (
        "setting",
        "new (#12183); the cap of the minutes of one alert run, set in `roadmap.task.alerts`",
    ),
    "DEFAULT_ROADMAP_TASK_ALERTS_MAX_RUNS_PER_DAY": (
        "setting",
        "new (#12183); the cap of the alert runs of one day, set in `roadmap.task.alerts`",
    ),
    "CONST_ROADMAP_ALERT_MAX_RANGE_HOURS": (
        "kept",
        "new (#12183); the window of one live read, so a query loads no long range from Prometheus or Loki",
    ),
    "CONST_ROADMAP_ALERT_MAX_SERIES": (
        "kept",
        "new (#12183); the series of one answer; the notice tells the model to select by labels",
    ),
    "CONST_ROADMAP_ALERT_MAX_LOG_LINES": (
        "kept",
        "new (#12183); the lines of one Loki answer; the character cap of the answer cuts first",
    ),
    "CONST_ROADMAP_ALERT_RANGE_POINTS": (
        "kept",
        "new (#12183); the points of one series that Prometheus computes for a read",
    ),
    "CONST_ROADMAP_ALERT_LOG_LINE_CHARS": (
        "kept",
        "new (#12183); one log line in an answer, after the masker",
    ),
    "CONST_ROADMAP_ALERT_MAX_EVIDENCE": (
        "kept",
        "new (#12183); the cited queries of a reply, which code runs again",
    ),
    "CONST_ROADMAP_ALERT_WAIT_HOURS": (
        "kept",
        "new (#12183); the wait of refine for the first result of an alert issue",
    ),
    "DEFAULT_ROADMAP_OPEN_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STAGE_TIME_BUDGET_SECONDS": (
        "setting",
        "new (#5483); the deadline of the stage Job less the margin, above the p99 of a stage round",
    ),
    "DEFAULT_ROADMAP_MODEL_JOBS": (
        "setting",
        "new (#5027); the model Jobs of every row together; the semaphores implement and agent hold 1 each (#11248)",
    ),
    "DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES": (
        "setting",
        "new (#6018); the wait of a suspended fix-checks Job, above the 4 hours of the deadline cap",
    ),
    "DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS": (
        "setting",
        "new (#9492); the soft cap of the rounds of the step fix-checks, in a setting of its own",
    ),
    "DEFAULT_ROADMAP_FIX_CONFLICT_TOKEN_BUDGET": (
        "setting",
        "new (#5028); maximum new tokens per fix-conflict Job, owner decision O5 (2M)",
    ),
    "DEFAULT_ROADMAP_FIX_CONFLICT_MAX_WAIT_MINUTES": (
        "setting",
        "new (#5028); the wait of a suspended fix-conflict Job, above the 4 hours of the deadline cap",
    ),
    "DEFAULT_ROADMAP_STAGE_JOBS": (
        "setting",
        "new (#4559); one stage Job at a time keeps one model call in flight and one request budget",
    ),
    "CONST_ROADMAP_STAGE_GITHUB_INDEX_MAX_ISSUES": (
        "kept",
        "the maximum open issues written to `work/github/issue-index.jsonl` (#6831)",
    ),
    "CONST_ROADMAP_STAGE_GITHUB_INDEX_BODY_CHARS": (
        "kept",
        "characters of each issue body kept in `work/github/issue-index.jsonl` (#6831)",
    ),
    "CONST_ROADMAP_STAGE_PULL_FILE_PATCH_CHARS": (
        "kept",
        "characters of each changed-file patch kept in `work/github/pull-files/` (#6831)",
    ),
    "CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES": (
        "kept",
        "merged changes that name the alert of an issue in the task of the stage agent (#10319)",
    ),
    "CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES": (
        "kept",
        "Prometheus series of the alert rule in the task of the stage agent (#12054)",
    ),
    "CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS": (
        "kept",
        "characters of the Prometheus series text in the task of the stage agent (#12054)",
    ),
    "CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS": (
        "other",
        "the window of the range read of the alert expression in the task of the stage agent "
        "(#12054)",
    ),
    "CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS": (
        "kept",
        "the default query timeout of Prometheus, below the 3-hour deadline of the stage Job "
        "(#12054)",
    ),
    "DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_TRIGGER": (
        "setting",
        "new (#4714); 1 h SLO burn-rate incident trigger threshold (owner value 2026-11-11: 14.4)",
    ),
    "DEFAULT_ROADMAP_PROJECT_REVIEW_BURN_RATE_HOURS": (
        "setting",
        "new (#4714); sustained hours for 1 h burn-rate trigger (owner value 2026-11-11: 1.0)",
    ),
    "DEFAULT_ROADMAP_PROJECT_REVIEW_MIN_EVENTS": (
        "setting",
        "new (#4714); low-sample event threshold before triggers fire (owner value 2026-11-11: 20)",
    ),
    "DEFAULT_ROADMAP_PROJECT_REVIEW_BUDGET_USED_PERCENT": (
        "setting",
        "new (#4714); error budget used percentage trigger threshold (owner value 2026-11-11: 50.0)",
    ),
    "DEFAULT_ROADMAP_PROJECT_REVIEW_ALERT_MINUTES": (
        "setting",
        "new (#4714); critical alert / NodeNotReady firing minutes trigger (owner value 2026-11-11: 30.0)",
    ),
    "CONST_ROADMAP_FINDING_ISSUE_CLOSE_WINDOW_DAYS": (
        "kept",
        "30-day closed-issue search window for not-planned and completed finding checks (#5153)",
    ),
    "DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT": (
        "setting",
        "ADR 0048 hard cap of 20 findings per filed finding issue (#8890)",
    ),
    "DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT": (
        "setting",
        "ADR 0048 hard per-repository run cap of 3 new finding issues (#8890)",
    ),
    "DEFAULT_ROADMAP_FINDING_ISSUES_WEEKLY_ISSUE_LIMIT": (
        "setting",
        "ADR 0048 hard rolling 7-day cap of 10 new finding issues per repository (#8890)",
    ),
    "CONST_ROADMAP_FINDING_ISSUE_WEEKLY_DAYS": (
        "kept",
        "7-day rolling window for finding issue soft-cap checks (#5153)",
    ),
    "DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES": (
        "other",
        "7-minute prime cadence for status-lane redeliver row (#4560)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_INTERVAL_MINUTES": (
        "other",
        "13-minute prime cadence for status-lane incident row (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_BURN_RATE": (
        "setting",
        "1 h SLO burn-rate trigger threshold for incident detection (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_BURN_RATE_HOURS": (
        "setting",
        "sustained hours for SLO burn-rate incident trigger (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_MIN_EVENTS": (
        "setting",
        "minimum qualifying events before SLO burn trigger fires (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_BUDGET_USED_PERCENT": (
        "setting",
        "28-day error budget spent percentage incident trigger threshold (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_CRITICAL_ALERT_MINUTES": (
        "setting",
        "unsilenced critical Alertmanager alert firing duration trigger (#5477)",
    ),
    "DEFAULT_ROADMAP_INCIDENT_WARNING_ALERT_MINUTES": (
        "setting",
        "unsilenced warning Alertmanager alert firing duration trigger (#8872)",
    ),
    # ── Resolve answer step (#4808) ───────────────────────────────────────────────────────
    "DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS": (
        "setting",
        "the questions of one item that one run answers; a later question waits for a later run",
    ),
    "DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS": (
        "setting",
        "the loop guard of the answer run of one item; requests and tool calls",
    ),
    "DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS": (
        "setting",
        "the tokens of the answer run of one item",
    ),
    "DEFAULT_ROADMAP_RESOLVE_RUN_CAP_USD": (
        "setting",
        "a hard USD ceiling of one run (ADR 0048); the settings load refuses a higher value",
    ),
    "CONST_ROADMAP_RESOLVE_GOLD_ANSWERS": (
        "other",
        "the size of the gold set that the live-run gate scores; cuts no run",
    ),
    "CONST_ROADMAP_RESOLVE_GOLD_MIN_MATCHES": (
        "other",
        "the policy bar of the live-run gate: gold answers that must match",
    ),
    "CONST_ROADMAP_RESOLVE_GOLD_P_STEPS": (
        "other",
        "the person steps of the gold set that must each become a criterion",
    ),
    "CONST_ROADMAP_RESOLVE_GOLD_OWNER_QUESTIONS": (
        "other",
        "the owner questions of the gold set that must get no answer",
    ),
    "CONST_ROADMAP_USEFUL_DAYS": (
        "other",
        "the window of the useful-share metric after an answer or a split; cuts no run",
    ),
    "CONST_ROADMAP_RESOLVE_ROTATION_SECONDS": (
        "other",
        "the period of the resolve schedule that moves the start of the row (#9456); cuts no run",
    ),
    "DEFAULT_ROADMAP_RESOLVE_LIMIT": (
        "setting",
        "the items with open questions that one scheduled resolve run answers (#4809)",
    ),
    # ── Split run bounds (#4819, #8884) ──────────────────────────────────────────────────
    "CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN": (
        "kept",
        "the stalled items that one split run takes over all its repositories, so that the parts "
        "that one run files stay few enough for a person to read",
    ),
    "CONST_ROADMAP_RESOLVE_GOLD_RUN_CAP_USD": (
        "kept",
        "the USD of one gold run of `devops roadmap eval resolve`: 68 cases cost 0.27 to 0.37 USD",
    ),
    "CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD": (
        "kept",
        "a hard USD ceiling of one split run over all its repositories (ADR 0048)",
    ),
    # ── Phase B weekly outcome fit (#4871) ───────────────────────────────────────────────
    "CONST_ROADMAP_FIT_SOFT_VALUE_MIN_RUNS": (
        "other",
        "minimum sample floor of 59 runs before fitting a 0.95 soft-cap quantile (#4871)",
    ),
    "CONST_ROADMAP_FIT_SOFT_VALUE_QUANTILE": (
        "other",
        "target 0.95 survival quantile for Phase B soft-cap fits (#4871)",
    ),
    "CONST_ROADMAP_FIT_CLAMP_RATIO": (
        "other",
        "maximum 25% per-run movement clamp on fitted values (#4871)",
    ),
    "CONST_ROADMAP_FIT_WINDOW_DAYS": (
        "other",
        "primary 14-day observation window for joining decisions and outcomes (#4871)",
    ),
    "CONST_ROADMAP_FIT_WIDENED_WINDOW_DAYS": (
        "other",
        "fallback 28-day observation window when 14d holds fewer than 30 outcomes (#4871)",
    ),
    "CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES": (
        "kept",
        "maximum draft watch cycles on a Ready item pull request before stopping (#5505)",
    ),
    "CONST_ROADMAP_PREMISE_CAP": (
        "kept",
        "at most five triage items judged per premise pass (#5508)",
    ),
    # ── Daily project brain upkeep (#4687) ───────────────────────────────────────────────
    "DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_MAX_CHANGES": (
        "kept",
        "per-run cap on consolidate brain entry mutations (#4687)",
    ),
    "DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_PAIR_CASES": (
        "kept",
        "per-run cap on the nearest entry pairs that consolidate sends to the review (#9640)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_RUN_SECONDS": (
        "kept",
        "ends the brain review before the 3000 s deadline of the daily pod (#11723)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_REQUEST_SECONDS": (
        "kept",
        "caps one model request within the time of the brain review (#11723)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_REQUEST_TOKENS": (
        "kept",
        "a longer brain entry gets no review call, because its cost has no bound (#11723)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_FILES": (
        "kept",
        "files of the repository in one case of the brain review (#11742)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_FILE_BYTES": (
        "kept",
        "a larger file gives the brain review the parts about the entry only (#11742)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_CASE_BYTES": (
        "kept",
        "keeps the files of a case below the token limit of a review request (#11742)",
    ),
    "CONST_ROADMAP_BRAIN_REVIEW_PART_LINES": (
        "kept",
        "the lines of a file that the gate of the brain keeps out together (#11742)",
    ),
    "DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD": (
        "setting",
        "daily spend ceiling for brain upkeep tasks (#4687)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_AGGREGATE_SECONDS": (
        "kept",
        "duration bound for the weekly brain aggregate task (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS": (
        "setting",
        "hard weekly cap on area tool checks in brain-weekly (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD": (
        "setting",
        "hard weekly USD spend ceiling in brain-weekly (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_ENRICH": (
        "setting",
        "hard weekly cap on enriched entries in brain-weekly (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_IMPROVE_SECONDS": (
        "kept",
        "duration bound for the weekly brain improve task (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WEEKLY_PROPOSALS": (
        "setting",
        "hard weekly cap on intake proposals filed by brain-weekly (#4693)",
    ),
    "DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_ENTRIES": (
        "kept",
        "per-run cap on entries scored by evaluate (#4687)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRY_MAX_BYTES": (
        "setting",
        "hard cap `roadmap.brain.entry_max_bytes`: most bytes of the body of one brain entry or proposal (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_VARIANT_MAX_BYTES": (
        "setting",
        "hard cap `roadmap.brain.variant_max_bytes`: most bytes of the body of one variant of a job topic (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_WS_PER_DAY": (
        "setting",
        "hard cap `roadmap.brain.ws_per_day`: most brain proposals of one workstation client in a day (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_PER_DAY": (
        "setting",
        "hard cap `roadmap.brain.job_per_day`: most brain proposals of the jobs of one repository in a day (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_PER_RUN": (
        "setting",
        "hard cap `roadmap.brain.job_per_run`: most brain proposals of one job run (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_WRONG_PER_RUN": (
        "setting",
        "hard cap `roadmap.brain.job_wrong_per_run`: most `wrong` flags of one job run (#11727)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_HOLDOUT_PERCENT": (
        "setting",
        "`roadmap.brain.job_holdout_percent`: percentage of the runs with no brain digest (#9695)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_DIGEST_MAX_TOKENS": (
        "setting",
        "hard cap `roadmap.brain.job_digest_max_tokens`: most tokens of the brain digest of one run (#9695)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_PREPARE_SECONDS": (
        "setting",
        "`roadmap.brain.job_prepare_seconds`: most seconds that a run waits for its brain digest (#9695)",
    ),
    "DEFAULT_ROADMAP_BRAIN_JOB_PUBLISH_SECONDS": (
        "setting",
        "`roadmap.brain.job_publish_seconds`: most seconds that a run sends its brain proposals (#9695)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_WS_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_ws_max`: most pending workstation proposals in the hash of one scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_JOB_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_job_max`: most pending job proposals in the hash of one scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_curator_max`: most pending curator proposals in the hash of one scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_MAX": (
        "setting",
        "hard cap `roadmap.brain.entries_owner_max`: most durable entries in the hash of the owner scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_MAX": (
        "setting",
        "hard cap `roadmap.brain.entries_repo_max`: most durable entries in the hash of one repository scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.entries_bytes_max`: most bytes of all durable entries (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRIES_OWNER_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.entries_owner_bytes_max`: most bytes of the entries hash of the owner scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_ENTRIES_REPO_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.entries_repo_bytes_max`: most bytes of the entries hash of one repository scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_WS_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_ws_bytes_max`: most bytes of all pending workstation proposals (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_WS_SCOPE_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_ws_scope_bytes_max`: most bytes of the pending workstation proposals of one scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_JOB_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_job_bytes_max`: most bytes of all pending job proposals (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_job_scope_bytes_max`: most bytes of the pending job proposals of one scope (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PENDING_CURATOR_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.pending_curator_bytes_max`: most bytes of all pending curator proposals (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_TOTAL_BYTES_MAX": (
        "setting",
        "hard cap `roadmap.brain.total_bytes_max`: most bytes of all brain hashes that the caps measure (#9691)",
    ),
    "DEFAULT_ROADMAP_BRAIN_TIER_TIMEOUT_SECONDS": (
        "setting",
        "`roadmap.brain.tier_timeout_seconds`: most seconds that one tier of a brain read waits (#9692)",
    ),
    "DEFAULT_ROADMAP_BRAIN_EMBED_TIMEOUT_SECONDS": (
        "setting",
        "`roadmap.brain.embed_timeout_seconds`: most seconds that the embedding call of a brain read waits (#9692)",
    ),
    "DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS": (
        "setting",
        "`roadmap.brain.server_budget_seconds`: most seconds that one brain read takes (#9692)",
    ),
    "DEFAULT_ROADMAP_BRAIN_DECISION_K": (
        "setting",
        "`roadmap.brain.decision_k`: most archived decisions that one brain search takes (#9698)",
    ),
    "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS": (
        "kept",
        "most seconds that a workstation waits for the brain endpoint; protects a person (#9694)",
    ),
    "DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS": (
        "kept",
        "seconds with no request after an outage of the brain endpoint; protects a person (#9694)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PUSH_WINDOW_MINUTES": (
        "other",
        "schedule: minutes between two pushes that the stdio server starts for a repository (#11839)",
    ),
    "DEFAULT_ROADMAP_BRAIN_PUSH_LIMIT_SECONDS": (
        "kept",
        "seconds after which such a push sends no record; the next one sends the rest (#11839)",
    ),
    "DEFAULT_ROADMAP_BRAIN_START_GIT_TIMEOUT_SECONDS": (
        "kept",
        "the limit of a git call at the start of the stdio server: a harness waits for the server",
    ),
    "DEFAULT_ROADMAP_BRAIN_DIGEST_RETENTION_DAYS": (
        "other",
        "the age at which a pull deletes the digest files that no pull renewed (#9697)",
    ),
    "DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE": (
        "kept",
        "per-run cap on orphan/expired key deletions in repair (#4687)",
    ),
    "DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_ITEM_WRITES": (
        "kept",
        "per-run cap on issue block reconciliations in repair (#4687)",
    ),
    "DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_LINKS": (
        "kept",
        "per-run cap on reference link checks in repair (#4687)",
    ),
    "DEFAULT_ROADMAP_EVALUATE_SAMPLE": (
        "other",
        "target 0.1 sample rate for optional post-attempt evaluation (#5525)",
    ),
    "CONST_ROADMAP_AGENT_RETENTION_DAYS": (
        "other",
        "retention window of merged agent post-release plans in inbox (#8455)",
    ),
    "DEFAULT_ROADMAP_DOCS_AUDIT_PROSE_CLAIM_LIMIT": (
        "setting",
        "maximum prose-only claims evaluated per docs-audit run across rotating ISO weeks (#8648)",
    ),
    "CONST_ROADMAP_SERVICE_PORT": (
        "other",
        "the port of Service roadmap-service, which `devops roadmap service` forwards (#4595)",
    ),
}


def _limits_in_code() -> set[str]:
    """The names of the numeric `CONST_ROADMAP_*` and `DEFAULT_ROADMAP_*` values."""
    found: set[str] = set()
    for module, prefix in ((constants, "CONST_ROADMAP_"), (defaults, "DEFAULT_ROADMAP_")):
        for name, value in vars(module).items():
            if (
                name.startswith(prefix)
                and isinstance(value, int | float)
                and not isinstance(value, bool)
            ):
                found.add(name)
    return found


def test_every_numeric_limit_of_the_roadmap_jobs_has_a_class() -> None:
    in_code = _limits_in_code()

    assert (sorted(in_code - set(LIMITS)), sorted(set(LIMITS) - in_code)) == ([], [])


def test_every_class_in_the_table_is_a_known_class_with_a_reason() -> None:
    assert [
        name for name, (klass, reason) in LIMITS.items() if klass not in CLASSES or not reason
    ] == []


@pytest.mark.parametrize("name", REMOVED)
def test_a_removed_limit_does_not_come_back(name: str) -> None:
    assert [module.__name__ for module in (constants, defaults) if name in vars(module)] == []


# ── The limits fit the windows ────────────────────────────────────────────────────────────


def _output_cap(window: int) -> int:
    """The output cap of a reply of the agent of the implement job."""
    return window // constants.CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE


def test_a_reply_at_the_output_cap_ends_before_the_deadline_of_the_call() -> None:
    """The deadline is more than a cold read of the window (90 s) and a reply at the cap at the
    rate of the longest measured call (38 tokens per second)."""
    seconds = 90 + _output_cap(DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW) / 38

    assert seconds < DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS


def test_the_lines_of_the_repo_map_fit_one_tool_answer() -> None:
    answer = constants.CONST_ROADMAP_REFINE_TOOL_MAX_CHARS

    assert (
        constants.CONST_ROADMAP_STAGE_MAP_MAX_FILES * constants.CONST_ROADMAP_STAGE_MAP_LINE_CHARS
        <= answer
    )


def test_the_texts_of_a_stop_fit_one_comment_of_65536_characters() -> None:
    comment = 65536
    parts = (
        constants.CONST_ROADMAP_IMPLEMENT_REASON_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_LAST_MESSAGE_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS
    )

    assert parts < comment


def test_alternatives_max_adr_tokens_stays_within_planner_window_eighth() -> None:
    """`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` stays within an eighth of the planner window (#5049)."""
    cap = constants.CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS
    ceiling = DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW // 8
    assert cap <= ceiling, (
        f"CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS ({cap}) exceeds class ceiling ({ceiling})"
    )
