"""What `devops roadmap intake` asks a model (#742): embeddings for the duplicate check, and one
structured proposal per candidate. The proposal names an original only with the change both
items ask for, and it can name a related item that asks for a different change (#1755).

The model holds no tool. It sees the candidate and its nearest items as JSON data in the user
message and answers with a `ModelProposal`. The reply schema lists the values of each field that
has a fixed list (#2370), so the structured output of the model keeps to them; intake's own
checks still decide which values stand. Both calls
go through the existing clients, the embedder (`ai.tasks.embedding`) and the LLM client
(`ai.tasks.intake`), and so through the gateway when one is configured. A call that can't
reach its model raises `ModelGatewayUnreachableError`, which names the gateway (the error masks
any password in it), so a run writes nothing. A model that answers, but never in the schema, raises
`UnusableProposalError` for that one candidate, which intake skips.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from functools import cached_property
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import ConfigDict, Field, create_model
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_fixed

from devops_cli.ai.client.models import AIClientError, StructuredOutputValidationError
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.retries import is_retryable_status_code
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_AI_GATEWAY_PROVIDER,
    CONST_ROADMAP_MODEL_PRIORITIES,
    CONST_ROADMAP_SIZE_OPTIONS,
)
from devops_cli.config.settings import AIConfig, RoadmapIntakeConfig
from devops_cli.core import clock
from devops_cli.exceptions import RoadmapTimeBudgetError
from devops_cli.exceptions.ai import ModelGatewayUnreachableError
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.roadmap import RoadmapIntakeFallbackCountError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.intake.priority import PRIORITY_FACT_KEYS
from devops_cli.roadmap.time_budget import TimeBudget

# The prompt in `ai/tasks/` that tells the model what to return.
_SYSTEM_PROMPT = "roadmap_intake_system.md"
# The fields of a request that the user message of the triage model does not carry.
_NOT_SENT = frozenset({"needs_type", "type_notes"})


def intake_system_prompt() -> str:
    """The system prompt for intake proposals."""
    return load_task_prompt(_SYSTEM_PROMPT)


class ModelEvidence(StructuredReply):
    """The one piece of evidence the model may point at, as it wrote it."""

    model_config = ConfigDict(extra="ignore")

    kind: str = ""
    value: str = ""


class ModelPriorityFact(StructuredReply):
    """One urgency fact the model cites from the candidate text (#9557)."""

    model_config = ConfigDict(extra="forbid")

    criterion: str
    quote: str


class ModelProposal(StructuredReply):
    """The model's answer for one candidate, unchecked. Each field has a one-line reason.

    `shared_change` comes first: a model that answers in the schema's order names the change
    both items ask for before it names an original (#1755).
    """

    model_config = ConfigDict(extra="forbid")

    shared_change: str = ""
    # A number, or text such as "#740": code reads it, and `related_to`, against the shortlist.
    duplicate_of: int | str | None = None
    duplicate_reason: str = ""
    related_to: int | str | None = None
    related_reason: str = ""
    type: str = ""
    type_reason: str = ""
    priority_facts: list[ModelPriorityFact] = Field(default_factory=list)
    priority: str = ""
    priority_reason: str = ""
    value: str
    value_reason: str = ""
    effort: str
    effort_reason: str = ""
    evidence: ModelEvidence | None = None
    evidence_reason: str = ""
    title_summary: str = ""


def _one_of(values: Sequence[str]) -> tuple[Any, Any]:
    """A required field whose value is one of `values`: its JSON schema is an `enum`."""
    return (Literal.__getitem__(tuple(values)), ...)


def proposal_schema(types: Sequence[str]) -> type[ModelProposal]:
    """The reply schema of a proposal request: `ModelProposal` with `type` one of `types`,
    `priority` one of the model's priorities, and `value` and `effort` one of the size options,
    each required. With no `types`, `type` stays free text.

    The gateway gives the schema to the model's structured output, which keeps each field to
    its `enum`, so a reply can't leave `type` empty (#2370).
    """
    fact_schema = create_model(
        "ModelPriorityFact",
        __base__=ModelPriorityFact,
        __module__=__name__,
        criterion=_one_of(PRIORITY_FACT_KEYS),
    )
    fields: dict[str, Any] = {
        "priority_facts": (list.__class_getitem__(fact_schema), ...),
        "priority": _one_of(CONST_ROADMAP_MODEL_PRIORITIES),
        "value": _one_of(CONST_ROADMAP_SIZE_OPTIONS),
        "effort": _one_of(CONST_ROADMAP_SIZE_OPTIONS),
    }
    if types:
        fields["type"] = _one_of(types)
    schema: type[ModelProposal] = create_model(
        "ModelProposal", __base__=ModelProposal, __module__=__name__, **fields
    )
    return schema


@dataclass(frozen=True)
class Neighbour:
    """One of the candidate's nearest items, as the model sees it."""

    number: int
    title: str
    state: str
    excerpt: str


@dataclass(frozen=True)
class ProposalRequest:
    """What the model is shown for one candidate: its text, its nearest items (none when the
    duplicate check is skipped), and the `type/*` labels it may pick from."""

    title: str
    body: str
    shortlist: tuple[Neighbour, ...]
    types: tuple[str, ...]
    # Whether the type is for the model to give, and what each type label means. A decision
    # model needs both; the JSON of the user message holds neither (#4298).
    needs_type: bool = True
    type_notes: tuple[tuple[str, str], ...] = ()
    retitle_fault: str = ""

    def as_json(self) -> str:
        """The request as the JSON the user message carries."""
        sent = {
            k: v
            for k, v in asdict(self).items()
            if k not in _NOT_SENT and (k != "retitle_fault" or v)
        }
        return json.dumps(sent, ensure_ascii=False, indent=1)


class UnusableProposalError(ValueError):
    """The model answered, but no answer for this candidate fit `ModelProposal`."""


class IntakeModel(Protocol):
    """The two model calls intake makes."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in order."""

    def propose(self, request: ProposalRequest) -> ModelProposal:
        """The model's proposal for one candidate; `UnusableProposalError` when it has none.

        The call publishes the fallback count of that candidate through
        `publish_fallback_count`, so a wrapper of the model carries the count to intake with no
        attribute of its own (#12260).
        """


# The fallback count of the candidate whose proposal the current `propose` call decides. None
# means that no call published a count yet.
_CANDIDATE_FALLBACK_COUNT: ContextVar[int | None] = ContextVar("candidate_fallback_count")


def publish_fallback_count(count: int) -> None:
    """Set the fallback count of the candidate that the current `propose` call decides."""
    _CANDIDATE_FALLBACK_COUNT.set(count)


def clear_fallback_count() -> None:
    """Forget the fallback count of the candidate before a model call of one candidate."""
    _CANDIDATE_FALLBACK_COUNT.set(None)


def candidate_fallback_count() -> int:
    """The fallback count of the candidate that intake decided, or an explicit error when the
    model of that candidate published none."""
    count = _CANDIDATE_FALLBACK_COUNT.get()
    if count is None:
        raise RoadmapIntakeFallbackCountError(MESSAGES.roadmap.intake_fallback_count_missing)
    return count


@runtime_checkable
class ObservingModel(Protocol):
    """A model that also observes the proposal of the triage model, as the shadow mode of Jev
    does (#4395). Intake calls `observe` after it checks the reply of `propose`. The model changes
    nothing in the proposal."""

    def observe(
        self, request: ProposalRequest, triage: ModelProposal, duplicate: int | None
    ) -> str | None:
        """The mark to record in the job record of the issue for `request`, whose triage reply is
        `triage` and whose checked possible original is `duplicate`; None to record nothing."""


class Embedder(Protocol):
    """What intake needs of `EmbeddingsEngine`."""

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[list[float]]: ...


class ProposalClient(Protocol):
    """What intake needs of `LLMClient`."""

    def chat_structured(
        self,
        system: str,
        prompt: str,
        schema: type[ModelProposal],
        *,
        timeout: float | None = None,
    ) -> ModelProposal: ...


def _is_retryable_propose_error(exc: BaseException) -> bool:
    """Retry non-timeout `AIClientError` replies carrying a retryable HTTP 5xx/transient status."""
    return (
        isinstance(exc, AIClientError)
        and not exc.timed_out
        and exc.status is not None
        and is_retryable_status_code(exc.status)
    )


# A model call that fails: the embedder's `EmbeddingsError` and the client's `LLMInferenceError`
# are both `DevOpsCLIError`s, and a connection the clients don't wrap is an `OSError`.
_FAILED_CALL = (DevOpsCLIError, OSError)


def gateway_address(ai: AIConfig) -> str:
    """Where the model calls go: the gateway when one is configured, else the provider's endpoint."""
    if ai.gateway_enabled or ai.provider == CONST_AI_GATEWAY_PROVIDER:
        return ai.gateway_url or ""
    return ai.api_base_url or ", ".join(ai.get_ollama_urls)


class GatewayIntakeModel:
    """Intake's model calls through the configured embedder and LLM client.

    Each client is built on first use, so a run with no candidate opens no connection. A test
    passes its own `embedder` and `client`.
    """

    def __init__(
        self,
        ai: AIConfig,
        *,
        api_key: str | None = None,
        embedder: Embedder | None = None,
        client: ProposalClient | None = None,
        config: RoadmapIntakeConfig | None = None,
    ) -> None:
        self._ai = ai
        self._api_key = api_key
        self._given_embedder = embedder
        self._given_client = client
        self._config = config or RoadmapIntakeConfig()
        self._budget = self._new_budget()

    def _new_budget(self) -> TimeBudget:
        """A budget of `total_timeout_s` that starts now, for the proposals of one candidate.

        `propose` starts it, and starts another one when the call ends (#8395, #11229).
        """
        return TimeBudget.start(self._config.total_timeout_s, "roadmap.intake.total_timeout_s")

    @property
    def gateway(self) -> str:
        """The address a failure names."""
        return gateway_address(self._ai)

    @cached_property
    def _embedder(self) -> Embedder:
        if self._given_embedder is not None:
            return self._given_embedder
        from devops_cli.ai.rag.embedding_disk_cache import embedding_disk_cache
        from devops_cli.ai.rag.embeddings import create_embedder

        # Each CLI run embeds the whole comparison set; the disk cache keeps its vectors (#4447).
        # A large set passes the request limit of the gateway key, so the engine waits (#11229).
        return create_embedder(
            self._ai,
            api_key=self._api_key,
            disk_cache=embedding_disk_cache(),
            wait_for_rate_limit=True,
        )

    @cached_property
    def _client(self) -> ProposalClient:
        if self._given_client is not None:
            return self._given_client
        from devops_cli.ai.client import get_llm_client

        return get_llm_client(
            task="intake", config=self._ai.for_task("intake"), api_key=self._api_key
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed `texts` with the `embedding` task's model.

        The budget of `total_timeout_s` starts in `propose`, so a slow embed spends none of it.
        """
        try:
            return self._embedder.embed_texts(list(texts))
        except _FAILED_CALL as exc:
            raise ModelGatewayUnreachableError(
                self.gateway, exc, consequence="the embed phase wrote nothing"
            ) from exc

    def _call_propose(self, system: str, prompt: str, schema: type[ModelProposal]) -> ModelProposal:
        self._budget.raise_if_spent("propose")
        # A call must end inside the budget of the candidate: after a slow retryable failure the
        # remaining budget is shorter than `call_timeout_s`, and the call gets only that remainder
        # (#12389).
        remaining = self._budget.seconds - self._budget.elapsed()
        timeout = min(self._config.call_timeout_s, remaining)
        return self._client.chat_structured(system, prompt, schema, timeout=timeout)

    def propose(self, request: ProposalRequest) -> ModelProposal:
        """Ask the `intake` task's model for its proposal.

        The budget of `total_timeout_s` starts here and bounds one candidate: the next candidate
        of the round gets a new budget when this call ends, so a round of many candidates does not
        run out (#8395, #11229).
        """
        self._budget = self._new_budget()
        try:
            proposal = self._propose_within_budget(request)
        finally:
            self._budget = self._new_budget()
        publish_fallback_count(0)
        return proposal

    def _propose_within_budget(self, request: ProposalRequest) -> ModelProposal:
        system = intake_system_prompt()
        prompt = request.as_json()
        schema = proposal_schema(request.types)
        try:
            retrying = Retrying(
                stop=stop_after_attempt(self._config.max_attempts),
                wait=wait_fixed(self._config.backoff_s),
                retry=retry_if_exception(_is_retryable_propose_error),
                sleep=clock.sleep,
                reraise=True,
            )
            return retrying(self._call_propose, system, prompt, schema)
        except StructuredOutputValidationError as exc:
            raise UnusableProposalError(str(exc)[:300]) from exc
        except RoadmapTimeBudgetError:
            raise
        except _FAILED_CALL as exc:
            status_note = (
                f" (HTTP {exc.status})"
                if isinstance(exc, AIClientError) and exc.status is not None
                else ""
            )
            raise ModelGatewayUnreachableError(
                self.gateway,
                exc,
                consequence=f"the propose phase wrote nothing{status_note}",
            ) from exc


def build_intake_model() -> IntakeModel:
    """Intake's model calls with this checkout's AI settings and API key. With
    `intake.proposal` `on`, Jev decides the proposal and the triage model is the fallback. With
    `shadow`, the triage model decides and Jev records an observation beside it."""
    from devops_cli.config.settings import get_ai_api_key, load_settings
    from devops_cli.roadmap.decision_point import Mode

    settings = load_settings()
    gateway = GatewayIntakeModel(
        settings.ai, api_key=get_ai_api_key(settings), config=settings.roadmap.intake
    )
    mode = Mode(settings.roadmap.decisions.get("intake.proposal", Mode.OFF))
    if mode is Mode.SHADOW:
        from devops_cli.roadmap.intake.intake_jev_shadow import ShadowIntakeModel

        return ShadowIntakeModel(gateway, settings=settings)
    if mode is Mode.ON:
        from devops_cli.roadmap.intake.intake_jev import JevIntakeModel

        return JevIntakeModel(gateway, settings=settings)
    return gateway


__all__ = [
    "Embedder",
    "GatewayIntakeModel",
    "IntakeModel",
    "ModelEvidence",
    "ModelProposal",
    "Neighbour",
    "ObservingModel",
    "ProposalClient",
    "ProposalRequest",
    "UnusableProposalError",
    "build_intake_model",
    "candidate_fallback_count",
    "clear_fallback_count",
    "gateway_address",
    "proposal_schema",
    "publish_fallback_count",
]
