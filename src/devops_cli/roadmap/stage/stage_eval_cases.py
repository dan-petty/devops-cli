"""The defect types and the severities of a finding of the model review of a plan (#3028).

`stage_verify` types a `Finding` with `DefectType` and `Severity`, and the refine judge reads them
to decide which finding refuses an item. The golden set of the stage evals and its loader are gone
(#8039).
"""

from __future__ import annotations

from enum import StrEnum


class DefectType(StrEnum):
    """What is wrong with a plan. Each gate catches one type."""

    MISSING_PATH = "missing_path"
    FALSE_PREMISE = "false_premise"
    SPEC_DELTA_WRONG = "spec_delta_wrong"
    VERIFY_FORM = "verify_form"
    TASK_ORDER = "task_order"
    CRITERION_DROPPED = "criterion_dropped"
    IGNORES_EXISTING_CODE = "ignores_existing_code"
    CONTRIVED_TEST = "contrived_test"
    OTHER = "other"
    PROMPT_KEY_MISSING = "prompt_key_missing"


class Severity(StrEnum):
    """How much a defect costs, as the review graded it."""

    BLOCKER = "blocker"
    MAJOR = "major"
    MINOR = "minor"
    NIT = "nit"
