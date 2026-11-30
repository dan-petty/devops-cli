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

import inspect
from typing import Final

import pytest
from pydantic_ai.usage import UsageLimits

from devops_cli.config import constants, defaults
from devops_cli.config.defaults import (
    DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW,
    DEFAULT_ROADMAP_IMPLEMENT_REQUEST_TIMEOUT_SECONDS,
    DEFAULT_ROADMAP_STAGE_STEP_TOKENS,
)
from devops_cli.roadmap.implement.implement_step import (
    output_cap,
    run_fix_step,
    run_step,
    step_usage_limits,
)
from devops_cli.roadmap.stage.stage_toolbox import ToolboxClient, run_limits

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
)

LIMITS: Final[dict[str, tuple[str, str]]] = {
    # ── Refine investigation ──────────────────────────────────────────────────────────────
    "CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS": (
        "guard",
        "was 12; the window ends the run first",
    ),
    "CONST_ROADMAP_REFINE_INVESTIGATION_MAX_TOOL_CALLS": (
        "guard",
        "was 20; the window ends the run first",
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
    "CONST_ROADMAP_READ_BACK_VALUE_MAX_CHARS": (
        "kept",
        "the size of one value of a read-back difference in the Job log line; protects a log",
    ),
    "CONST_ROADMAP_READ_BACK_TEXT_BEFORE_CHARS": (
        "kept",
        "the text before the first difference that a read-back log line shows; protects a log",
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
    "CONST_ROADMAP_INVESTIGATION_MAX_BLOB_BYTES": ("kept", "the memory of one tool answer"),
    "CONST_ROADMAP_PHASE_PATCH_MAX_BYTES": (
        "guard",
        "the most bytes of the patch of the agent phase that publish reads as data (#6601)",
    ),
    "CONST_ROADMAP_PHASE_JSON_MAX_BYTES": (
        "guard",
        "the most bytes of each JSON output of the agent phase that publish reads as data (#6601)",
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
        "page fetches of one item; each one loads a page in the browser of the Crawl4AI service",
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
    # ── Stage ─────────────────────────────────────────────────────────────────────────────
    "DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS": (
        "setting",
        "was 30; the loop guard of a run, which the window ends first; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_STAGE_MAX_REQUESTS": (
        "setting",
        "was 40; the loop guard of a run, which the window ends first; a setting since #5440",
    ),
    "CONST_ROADMAP_LIMIT_CEILING_FACTOR": (
        "other",
        "the ceiling of each setting that ends an attempt, as a factor of its default (#5440); it bounds a setting, no run is cut by it",
    ),
    "DEFAULT_ROADMAP_STAGE_GATE_RETURN_EXTENSIONS": (
        "setting",
        "the extra returns of one item past `roadmap.stage.gate_returns` while the rule sees progress; 22 plan runs of an item at the defaults (#4851, #5440)",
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
        "context; the older ones go to an index and `read_comment` reads them, so none is lost",
    ),
    "CONST_ROADMAP_STAGE_TOOL_RESERVE_TOKENS": (
        "window",
        "room that the first plan request leaves below the limit of the tools for their answers",
    ),
    "DEFAULT_ROADMAP_STAGE_PLAN_CALLS_ADVISED": (
        "setting",
        "the calls that the prompt of a plan run names; the notice follows 10 calls later; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_STAGE_PLAN_CALLS_NOTICE": (
        "setting",
        "the call from which each answer of a plan run tells the model to give the plan; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_STAGE_REVIEW_CALLS_ADVISED": (
        "setting",
        "the calls that the prompt of a review run names; the notice follows 20 calls later; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_STAGE_REVIEW_CALLS_NOTICE": (
        "setting",
        "the call from which each answer of a review run tells the model to give its findings; a setting since #5440",
    ),
    "CONST_ROADMAP_STAGE_MIN_TOOL_CALLS": (
        "window",
        "least tool calls before the window ends the tools of a plan run; fewer fails the item",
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
    "CONST_ROADMAP_STAGE_ISSUE_COMMENTS": ("kept", "comments of one `read_issue` answer"),
    "CONST_ROADMAP_STAGE_ISSUE_COMMENT_CHARS": (
        "kept",
        "GitHub text in one comment of a `read_issue` answer",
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
    "CONST_ROADMAP_STAGE_EVAL_ESTIMATE_INPUT_TOKENS": (
        "other",
        "the input tokens of one plan run, which the dry run of the toolset comparison prices; an estimate cuts no run",
    ),
    "CONST_ROADMAP_STAGE_EVAL_ESTIMATE_OUTPUT_TOKENS": (
        "other",
        "the output tokens of the same estimate of a plan run; it cuts no run",
    ),
    "DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS_CEILING": (
        "setting",
        "the most repair rounds of the review, of the setting and of its extension; 5 review runs and 21 plan runs of an item at the defaults before the gate return extension (#5066, #5440)",
    ),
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
        "the time between the end of the time budget of a stage Job and its deadline, for one more model run and the publish (#5483)",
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
        "the least time between the step limit of a fix-checks Job and its deadline, by ADR 0021 section 8: the start of a pod takes up to 108 s (#5027)",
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
    "DEFAULT_ROADMAP_STAGE_STEP_TOKENS": ("window", "was 40,000; half of the implement window"),
    "DEFAULT_ROADMAP_STAGE_LIMIT": ("setting", "items of one stage round; already a setting"),
    "DEFAULT_ROADMAP_STAGE_GATE_RETURNS": (
        "setting",
        "returns of one refused reply to the planner; the owner tunes it toward 80% stage success (#4802)",
    ),
    "DEFAULT_ROADMAP_STAGE_VERIFY_REPAIR_ROUNDS": (
        "setting",
        "planner calls that repair one plan that the review returns; one more round follows while a review fixes more findings than it adds (#5066, #5409)",
    ),
    "DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT": (
        "setting",
        "open Planned items at which the stage job plans only P0 and P1 items; already a setting",
    ),
    # ── Alternatives ──────────────────────────────────────────────────────────────────────
    "CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES": ("raised", "was 3; web searches of one item"),
    "CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS": (
        "raised",
        "was 6; PyPI and GitHub reads of one item",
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
    "CONST_ROADMAP_ALTERNATIVES_MAX_LICENSE_CHARS": (
        "kept",
        "a rule that tells a license name from a license text",
    ),
    "CONST_ROADMAP_ALTERNATIVES_MAINTAINED_DAYS": (
        "other",
        "the policy that says a tool is maintained",
    ),
    # ── The brain index of the alternatives results (#4676) ───────────────────────────────
    "CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS": (
        "other",
        "45 days; an entry with no write expires, and the next sync writes it again",
    ),
    "CONST_ROADMAP_BRAIN_SYNC_MAX_ISSUES": (
        "kept",
        "issues that one sync copies; the watermark keeps the rest for the next round",
    ),
    "CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES": (
        "kept",
        "entries of the audit stream of one repository, which bounds the memory of the store",
    ),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_REFS": ("kept", "references of one item entry (ADR 0023)"),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_NEAR": ("kept", "near items of one item entry (ADR 0023)"),
    "CONST_ROADMAP_BRAIN_ITEM_MAX_USES": ("kept", "used entries that one item entry names"),
    "CONST_ROADMAP_BRAIN_DIGEST_MAX_TOKENS": (
        "window",
        "the brain digest of one check (ADR 0023); a quarter of the ADR cap",
    ),
    "DEFAULT_ROADMAP_RETITLE_LIMIT": ("setting", "items that one retitle run examines"),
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
    "CONST_ROADMAP_IMPLEMENT_TOOL_MAX_CHARS": (
        "raised",
        "was 16,000; one tool result, a twelfth of the window",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_TOOL_RETRIES": (
        "setting",
        "failures of a tool in a row before the run ends; a setting since #5440",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_EXTENSION_CALLS": (
        "setting",
        "the tool calls that the rule implement.extension reads (#4394); it gives room, no run is cut by it; a setting since #5440",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_MIN_EDITS": (
        "other",
        "the edits that the rule implement.extension asks for (#4394); no run is cut by it",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_PERCENT": (
        "other",
        "the size of the one extension of a step budget (#4394); the ceiling bounds it, no run is cut by it",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_WINDOW_MAX_SHARE": (
        "guard",
        "maximum prompt context window share before soft-cap extension stops at outer_limits (#4847)",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_TIME_MARGIN_SECONDS": (
        "guard",
        "minimum seconds before step or item time deadline required for soft-cap extension (#4847)",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_LOOP_IDENTICAL_CALLS": (
        "guard",
        "identical tool call and answer repeats that trip the implement.extension loop_guard (#4847)",
    ),
    "CONST_ROADMAP_IMPLEMENT_EXTENSION_LOOP_FAILED_CALLS": (
        "guard",
        "identical failing tool call repeats that trip the implement.extension loop_guard (#4847)",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_MODEL_RESENDS": (
        "setting",
        "resends of a request that the provider failed with the status 400; a setting since #5440",
    ),
    "CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS": (
        "window",
        "the share of the window that the inputs leave to the turns",
    ),
    "CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE": (
        "window",
        "the output cap of a reply is the window divided by this",
    ),
    "CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS": ("raised", "was 3000; a sixteenth of the window"),
    "CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS": (
        "window",
        "comments of the item in the inputs of a step, as much as one packed file and never more "
        "than the room under the window; `read_comment` reads the others",
    ),
    "CONST_ROADMAP_COMMENT_INDEX_CHARS": (
        "kept",
        "the label of a line of the index of the comments; `read_comment` reads the comment whole",
    ),
    "CONST_ROADMAP_COMMENT_LINE_CHARS": (
        "kept",
        "a line of a `read_comment` page; a longer line comes as more lines, so no text is lost",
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
    "CONST_ROADMAP_IMPLEMENT_DIFF_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person",
    ),
    "CONST_ROADMAP_IMPLEMENT_DIFF_READ_CHARS": ("kept", "the secret masking is slower than linear"),
    "CONST_ROADMAP_IMPLEMENT_REASON_PATHS": ("kept", "paths in a stop reason, read by a person"),
    "CONST_ROADMAP_IMPLEMENT_VERIFY_CHARS": (
        "kept",
        "the words of a verification command must fit one process argument list (E2BIG at about 128000)",
    ),
    "CONST_ROADMAP_IMPLEMENT_REASON_TESTS": ("kept", "tests in a stop reason, read by a person"),
    "CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person; the end of a log holds the failure",
    ),
    "CONST_ROADMAP_IMPLEMENT_REASON_CHARS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person",
    ),
    "CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS": (
        "kept",
        "fits the reason above with the line that names the stage",
    ),
    "CONST_ROADMAP_IMPLEMENT_SCOPED_TEST_MODULES": (
        "kept",
        "bounds the run time of the scoped tests; the required checks of CI run the rest",
    ),
    "CONST_ROADMAP_IMPLEMENT_REFUSED_PROGRAMS": ("kept", "programs in a stop reason"),
    "CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_WORDS": ("kept", "the command that the Job log shows"),
    "CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_CHARS": ("kept", "the command that the Job log shows"),
    "CONST_ROADMAP_IMPLEMENT_LOG_COMMAND_READ_CHARS": (
        "kept",
        "the secret masking is slower than linear",
    ),
    "CONST_ROADMAP_IMPLEMENT_LOG_REASON_CHARS": ("kept", "a line of the Job log"),
    "CONST_ROADMAP_IMPLEMENT_STOP_REASONS": ("kept", "reasons in a stop, read by a person"),
    "CONST_ROADMAP_IMPLEMENT_TRACE_CHARS": (
        "kept",
        "the record in the issue body, read by a person",
    ),
    "CONST_ROADMAP_IMPLEMENT_TABLE_ROWS": (
        "kept",
        "GitHub comment of 65,536 characters, read by a person",
    ),
    # ── Jev completeness check of a draft (#4308) ─────────────────────────────────────────
    "CONST_ROADMAP_JEV_MAX_CRITERIA": (
        "kept",
        "an issue with more criteria than 40 is a list to split, and Jev answers all questions",
    ),
    "CONST_ROADMAP_JEV_CRITERION_THRESHOLD": (
        "other",
        "a probability below which a criterion is in doubt; the eval reports other values",
    ),
    "CONST_ROADMAP_JEV_MIN_TEST_SCORE": (
        "other",
        "a score of the tests below which the draft is held",
    ),
    "CONST_ROADMAP_JEV_EVAL_MAX_FALSE_HOLD_RATE": (
        "other",
        "the eval keeps the switch off above this share of false holds",
    ),
    "CONST_ROADMAP_JEV_EVAL_MIN_CASES": ("other", "the eval says the set is too small below this"),
    "CONST_ROADMAP_JEV_EVAL_MIN_CASES_PER_LABEL": (
        "other",
        "the eval says the set is too small below this for a label",
    ),
    "CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES": ("kept", "lines of the Job log in a comment"),
    "CONST_ROADMAP_IMPLEMENT_FIX_GROUP": ("other", "the number of the group of a fix step"),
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
    "DEFAULT_ROADMAP_IMPLEMENT_REPAIR_ROUNDS": (
        "setting",
        "already a setting; the repair turns of a step",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_STEP_TOKEN_BUDGET": (
        "setting",
        "a setting (#3053); above the largest done step (5.9 million), below the stops (7 to 10 million)",
    ),
    "CONST_ROADMAP_IMPLEMENT_CEILING_FACTOR": (
        "other",
        "a policy value (#4505): the default of the ceiling setting is twice the loaded step budget",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_ITEM_TOKEN_BUDGET": (
        "setting",
        "a setting (#3053); above the largest item that finished its steps (16.6 million)",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_STEP_TIME_LIMIT_SECONDS": (
        "setting",
        "a setting (#3053); above one verification command (1800 s) and a few model calls",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_ITEM_TIME_LIMIT_SECONDS": (
        "setting",
        "a setting (#3053); below the ceiling of the Job, so the stop names itself",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_DIGEST_CLEARS_PER_CLASS": (
        "setting",
        "already a setting; the clears by a new runner image for one class of stop",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_DIGEST_CLEARS_PER_ITEM": (
        "setting",
        "already a setting; the clears by a new runner image for one item",
    ),
    "DEFAULT_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM": (
        "setting",
        "already a setting; the Jobs that continue the run of one item",
    ),
    "CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS": (
        "kept",
        "the period of one comment of a clear by digest for an item",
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
    "CONST_ROADMAP_EVAL_DETAIL_NAMES": ("kept", "names in the report of an eval"),
    "CONST_ROADMAP_EVAL_TASK_CHARS": ("kept", "the task text in the report of an eval"),
    "CONST_ROADMAP_EVAL_DETAIL_CHARS": ("kept", "the detail text in the report of an eval"),
    "DEFAULT_ROADMAP_EVAL_HARBOR_TIMEOUT_SECONDS": (
        "kept",
        "the time limit of one trial, written into the task configuration of the task; the "
        "export option sets it for one run, and the task format of the pinned Harbor version "
        "reads it",
    ),
    "CONST_ROADMAP_INBOX_CLAIM_DAYS": ("other", "the age at which a claim of an item ends"),
    "CONST_ROADMAP_INBOX_LABEL_NAMES": ("kept", "labels of an item in the inbox"),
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
        "members of a shortlist that the model of the consolidation job reads, besides a fingerprint family, which no cap cuts",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_JUDGED": (
        "kept",
        "shortlists that one consolidate run judges with the model; the option --limit sets it",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_TEXT_CHARS": (
        "kept",
        "the text of one item that the judge of the consolidation job reads",
    ),
    "DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION": (
        "other",
        "open items that may cite one path before the citation shows no shared cause; a fingerprint family is exempt",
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
    "CONST_ROADMAP_JEV_MIN_CONFIDENCE": (
        "other",
        "the policy value below which intake uses the triage model; no run is cut by it",
    ),
    "CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD": (
        "other",
        "the policy value at which a Jev answer flags a possible original; a flag cuts no work",
    ),
    "CONST_ROADMAP_JEV_TIMEOUT_SECONDS": (
        "kept",
        "the wait for one Jev request; a stuck call falls back to the triage model",
    ),
    "CONST_ROADMAP_DECISION_STEP_CONCURRENCY": (
        "kept",
        "the Jev requests of one decision step that run at the same time; protects the gateway",
    ),
    "CONST_ROADMAP_DECISION_POINT_MAX_SERIES": (
        "kept",
        "the bound on devops_cli_decision_point_total series: 92 from ADR 0044 section 7 "
        "(60 first catalogue, 24 three brain.* points, 8 resolve.question_class) plus 18 for "
        "implement.extension (#4847); protects the metrics store without cutting runs",
    ),
    "CONST_ROADMAP_DECISION_POINT_TIMEOUT_SECONDS": (
        "guard",
        "timeout in seconds for a soft-cap decision point model call before fallback (#4847)",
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
    "DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_METRICS_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_STAGE_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_PLAN_DRIFT_INTERVAL_MINUTES": ("other", "a schedule"),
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
    "CONST_ROADMAP_RELEASE_IMAGE_GRACE_MINUTES": (
        "kept",
        "the time a release may lack an image tag: the image build of the release workflow "
        "ends in about 6 minutes",
    ),
    "DEFAULT_ROADMAP_RELEASE_COMMENTS_INTERVAL_MINUTES": ("other", "a schedule"),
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
    "DEFAULT_ROADMAP_FIX_CHECKS_TOKEN_BUDGET": (
        "setting",
        "new (#5971); the cap of the model fix of one fix-checks run, by the owner direction of "
        "2026-11-16",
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
    "DEFAULT_ROADMAP_FIX_PLAN_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_OPEN_INTERVAL_MINUTES": ("other", "a schedule"),
    "DEFAULT_ROADMAP_FIX_PLAN_TIME_BUDGET_SECONDS": (
        "setting",
        "new (#5363); under the deadline of the Job with a margin for one more model run",
    ),
    "DEFAULT_ROADMAP_STAGE_TIME_BUDGET_SECONDS": (
        "setting",
        "new (#5483); the deadline of the stage Job less the margin, above the p99 of a stage round",
    ),
    "DEFAULT_ROADMAP_STAGE_GITHUB_REQUESTS_PER_HOUR": (
        "setting",
        "new (#5483); the request budget of one stage Job, until the measure of the first live Job",
    ),
    "DEFAULT_ROADMAP_MODEL_JOBS": (
        "setting",
        "new (#5027); the model Jobs of every row together, the semaphore agent of ADR 0021 section 5",
    ),
    "DEFAULT_ROADMAP_FIX_CHECKS_MAX_WAIT_MINUTES": (
        "setting",
        "new (#6018); the wait of a suspended fix-checks Job, above the 4 hours of the deadline cap",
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
    "DEFAULT_ROADMAP_FIX_PLAN_HEAD_ATTEMPTS": (
        "setting",
        "the model spend on one head of a plan pull request: a third try of the same input "
        "seldom gives a better plan; a setting since #5440",
    ),
    "CONST_ROADMAP_FIX_PLAN_WAIT_HOURS": (
        "kept",
        "the time between two attempts of one plan, so the model lane serves the other rows",
    ),
    "DEFAULT_ROADMAP_FIX_PLAN_REVISIONS": (
        "setting",
        "the heads that a fix step pushes to one pull request (ADR 0021 section 8); a setting since #5440",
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
    "CONST_ROADMAP_FINDING_ISSUE_MAX_FINDINGS": (
        "kept",
        "ADR 0025 lane cap of 20 findings per filed finding issue (#5153)",
    ),
    "CONST_ROADMAP_FINDING_ISSUE_RUN_CAP": (
        "kept",
        "ADR 0025 per-repository run cap of 3 new finding issues (#5153)",
    ),
    "CONST_ROADMAP_FINDING_ISSUE_WEEKLY_CAP": (
        "kept",
        "rolling 7-day ceiling of 10 new finding issues per repository (#5153)",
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


def test_a_step_and_a_toolbox_run_default_to_the_guards_of_their_jobs() -> None:
    """The tests that reach a limit pass small limits, so that a run reaches them in a few
    requests (#4688). The jobs give none, and run at the guards that the settings hold (#5440)."""
    step = UsageLimits(
        request_limit=defaults.DEFAULT_ROADMAP_IMPLEMENT_MAX_REQUESTS,
        tool_calls_limit=defaults.DEFAULT_ROADMAP_IMPLEMENT_MAX_TOOL_CALLS,
    )
    toolbox_run = UsageLimits(
        request_limit=defaults.DEFAULT_ROADMAP_STAGE_MAX_REQUESTS,
        tool_calls_limit=defaults.DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS,
    )

    assert [
        inspect.signature(caller).parameters["usage_limits"].default
        for caller in (run_step, run_fix_step, ToolboxClient)
    ] == [None, None, None]
    assert (step_usage_limits(), run_limits()) == (step, toolbox_run)


# ── The limits fit the windows ────────────────────────────────────────────────────────────


def test_the_inputs_of_a_step_and_the_reserve_of_its_turns_fit_the_implement_window() -> None:
    assert (
        DEFAULT_ROADMAP_STAGE_STEP_TOKENS + constants.CONST_ROADMAP_IMPLEMENT_TURN_RESERVE_TOKENS
        <= DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW
    )


def test_a_packed_file_fits_the_budget_of_a_step_and_a_tool_result_a_share_of_the_window() -> None:
    window = DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW
    result_tokens = constants.CONST_ROADMAP_IMPLEMENT_TOOL_MAX_CHARS // 4

    assert (
        constants.CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS <= DEFAULT_ROADMAP_STAGE_STEP_TOKENS,
        result_tokens <= window // 8,
    ) == (True, True)


def test_the_output_cap_of_a_reply_leaves_the_inputs_of_a_step_in_the_window() -> None:
    window = DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW

    assert output_cap(window) + DEFAULT_ROADMAP_STAGE_STEP_TOKENS <= window


def test_a_reply_at_the_output_cap_ends_before_the_deadline_of_the_call() -> None:
    """The deadline is more than a cold read of the window (90 s) and a reply at the cap at the
    rate of the longest measured call (38 tokens per second)."""
    seconds = 90 + output_cap(DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW) / 38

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
        constants.CONST_ROADMAP_IMPLEMENT_DIFF_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_REASON_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_LAST_MESSAGE_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS
        + constants.CONST_ROADMAP_IMPLEMENT_TABLE_ROWS * 300
    )

    assert parts < comment


def test_the_body_of_a_refined_item_is_the_body_that_github_holds() -> None:
    assert constants.CONST_ROADMAP_REFINE_MAX_BODY_CHARS == 65536


def test_alternatives_max_adr_tokens_stays_within_planner_window_eighth() -> None:
    """`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` stays within an eighth of the planner window (#5049)."""
    cap = constants.CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS
    ceiling = DEFAULT_AI_IMPLEMENT_CONTEXT_WINDOW // 8
    assert cap <= ceiling, (
        f"CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS ({cap}) exceeds class ceiling ({ceiling})"
    )
