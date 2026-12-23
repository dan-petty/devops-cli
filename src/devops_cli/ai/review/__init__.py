"""AI Code Review subpackage for the multi-agent pipeline, verdicts, and reporting."""

from __future__ import annotations

lazy from devops_cli.ai.review.ast_imports import (
    extract_imports_from_diff,
    extract_imports_from_source,
    group_imports_by_package,
)
lazy from devops_cli.ai.review.category_metrics import (
    CategoryMetric,
    collect_historical_category_metrics,
    compute_category_metrics,
    format_category_baseline_markdown,
    resolve_finding_category,
)
lazy from devops_cli.ai.review.exporter import (
    FeedbackRecord,
    export_invalidated_feedback,
)
lazy from devops_cli.ai.review.flags import (
    ReviewStageFlags,
    resolve_stage_flags,
)
lazy from devops_cli.ai.review.pipeline import (
    ReviewPipelineOrchestrator,
)
lazy from devops_cli.ai.review.review_environment import (
    validate_criteria_command,
)
lazy from devops_cli.ai.review.runner import (
    ReviewClients,
)
lazy from devops_cli.ai.review.verdicts import (
    VerifiedBy,
    apply_verdict,
    assert_verdict_invariants,
)
lazy from devops_cli.ai.review_schema import (
    CriterionExecutionResult,
    FileReviewPayload,
    Finding,
    ReviewResult,
    ReviewSessionPayload,
    SavedFinding,
    VerificationCriterion,
    compute_verdict_distributions,
    extract_json_block,
    is_field_discriminating,
    normalize_unicode_text,
    parse_review_response,
)
lazy from devops_cli.review.targets import (
    find_repo_files,
)

__all__ = [
    "CategoryMetric",
    "CriterionExecutionResult",
    "FeedbackRecord",
    "FileReviewPayload",
    "Finding",
    "ReviewClients",
    "ReviewPipelineOrchestrator",
    "ReviewResult",
    "ReviewSessionPayload",
    "ReviewStageFlags",
    "SavedFinding",
    "VerificationCriterion",
    "VerifiedBy",
    "apply_verdict",
    "assert_verdict_invariants",
    "collect_historical_category_metrics",
    "compute_category_metrics",
    "compute_verdict_distributions",
    "export_invalidated_feedback",
    "extract_imports_from_diff",
    "extract_imports_from_source",
    "extract_json_block",
    "find_repo_files",
    "format_category_baseline_markdown",
    "group_imports_by_package",
    "is_field_discriminating",
    "normalize_unicode_text",
    "parse_review_response",
    "resolve_finding_category",
    "resolve_stage_flags",
    "validate_criteria_command",
]
