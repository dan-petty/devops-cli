"""The registry of decision points (ADR 0044): one entry for each point of a workflow.

Each point is defined beside its workflow and imports `decision_point`, so the registry is a module
of its own that imports the points. The points import pydantic_ai, so the settings check the keys
and the modes of `roadmap.decisions` against the light table of `decision_table` (#4501), and a test
keeps that table equal to `REGISTRY`. The catalogue of ADR 0044 gives the points that come later,
each with its own item, and each one also goes into the table.
"""

from __future__ import annotations

from typing import Final

from devops_cli.roadmap.alternatives_reply_fixable import REPLY_FIXABLE
from devops_cli.roadmap.brain_merge import MERGE_SAME_NEED
from devops_cli.roadmap.brain_quality import ENTRY_QUALITY
from devops_cli.roadmap.decision_point import Registry
from devops_cli.roadmap.intake.intake_proposal import INTAKE_PROPOSAL
from devops_cli.roadmap.references.relevance import REFERENCE_RELEVANCE
from devops_cli.roadmap.resolve_question_class import QUESTION_CLASS_POINT
from devops_cli.roadmap.soft_cap_points import POINTS as SOFT_CAP_POINTS
from devops_cli.roadmap.steps.docs_audit_prose_claim import PROSE_CLAIM_POINT
from devops_cli.roadmap.steps.premise import PREMISE_VERDICT

REGISTRY: Final[Registry] = Registry(
    (
        REPLY_FIXABLE,
        ENTRY_QUALITY,
        MERGE_SAME_NEED,
        REFERENCE_RELEVANCE,
        PREMISE_VERDICT,
        PROSE_CLAIM_POINT,
        QUESTION_CLASS_POINT,
        INTAKE_PROPOSAL,
        *SOFT_CAP_POINTS,
    )
)

__all__ = ["REGISTRY"]
