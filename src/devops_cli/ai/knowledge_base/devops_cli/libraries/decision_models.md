---
applies_to:
  - "pkg:pypi/pydantic-ai"
sources:
  - "https://pydantic.dev/docs/ai/models/decision/"
  - "https://pydantic.dev/docs/ai/models/decision/#ask-one-thing-per-field"
  - "https://pydantic.dev/docs/ai/models/decision/#confidence-and-thresholds"
  - "https://pydantic.dev/docs/ai/models/decision/#tuning-a-threshold-on-your-own-data"
  - "https://pydantic.dev/docs/ai/models/decision/#where-the-wording-comes-from"
  - "https://docs.typesafe.ai/concepts/how-to-build-with-system-one.md"
  - "https://docs.typesafe.ai/model-jaggedness.md"
  - "https://docs.typesafe.ai/primitives/noul.md"
  - "https://docs.typesafe.ai/primitives/choice.md"
  - "https://docs.typesafe.ai/primitives/score.md"
  - "https://docs.typesafe.ai/confidence"
  - "https://openrouter.ai/docs/guides/community/jev"
  - "https://openrouter.ai/docs/guides/community/jev-tutorial.md"
  - "https://openrouter.ai/docs/cookbook/building-agents/gate-tool-calls-with-jev.md"
reviewed: "2026-11-29"
tags:
  - "decision-model"
  - "jev"
  - "system-one"
  - "pydantic-ai"
---

# Code Library: Decision Models (TypeSafe Jev & PydanticAI)

Decision models answer one typed closed question about short text and return calibrated probabilities. They write no prose, invoke no tools, and never serve as a security boundary. In `devops-cli`, the architecture and rules in force live in [ADR 0044](../../../../../../docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md) (`#5239`), alongside the [Decision Points Catalogue](../../../../../../docs/roadmap/decision-points.md) and the [PydanticAI Guide](pydantic_ai.md).

## Project Architecture & Code Links

- **Architecture Decision Record**: [ADR 0044](../../../../../../docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md) defines the resolver chain (`rule` -> `decision_model` -> `fallback`), rules 1–7, secret sanitization before dispatch, and fitted threshold storage.
- **Decision Model Client**: [`src/devops_cli/ai/jev.py`](../../../../../../src/devops_cli/ai/jev.py) builds configured TypeSafe Jev `DecisionModel` clients and manages the shared `BlockingPortal`.
- **Decision Point Engine**: [`src/devops_cli/roadmap/decision_point.py`](../../../../../../src/devops_cli/roadmap/decision_point.py) and [`src/devops_cli/roadmap/decision_step.py`](../../../../../../src/devops_cli/roadmap/decision_step.py) map typed question probabilities to `continue`, `review`, and `flag` bands.
- **Settings & Guardrails**: [`ai.decision_model` and `roadmap.decisions`](../../../../../../src/devops_cli/config/settings.py) separate System One decision model configuration from generative model settings.

---

## 1. Question Design

- **One condition per Noul**: Put one atomic condition in each `NoulQuestion` and combine predicates in Python rather than in prompt prose.
- **No catch-all questions**: Do not include an `"other"` catch-all question; unknown failure modes belong in structured diagnostics or follow-up rules.
- **No negation**: Phrase each yes/no question affirmatively because negation inversions degrade calibration.
- **Name a state field**: Name the exact field in the input digest that the question inspects, and place every fact the question names inside the digest state.
- **Compute counts and predicates in code**: Any check that deterministic Python rules, AST inspection, or schema validators can decide runs in `rule` ahead of the decision model.

Sources:
- [`noul.md` — Instruction phrasing](https://docs.typesafe.ai/primitives/noul.md)
- [PydanticAI Decision Models — Ask one thing per field](https://pydantic.dev/docs/ai/models/decision/#ask-one-thing-per-field)
- [`model-jaggedness.md` — Literal reading](https://docs.typesafe.ai/model-jaggedness.md)
- [`how-to-build-with-system-one.md`](https://docs.typesafe.ai/concepts/how-to-build-with-system-one.md)

---

## 2. Thresholds

- **One bar per field, fitted on data**: Fit `continue_below` and `flag_at` cuts per question on swapped halves of a few hundred labelled cases rather than guessing uniform constants.
- **A threshold is a band, not a point**: Treat probabilities between `0.3` and `0.7` (`0.30` to `0.70`) as an uncertain middle band (`review` / `unsure`) with its own routing outcome.
- **Expect call-to-call variance**: A repeated call on the same input can shift probability estimates by up to `0.08`; leave margin around cuts and guard production points with prior cuts in `shadow` mode before fitting `Thresholds` JSON files for `on`.

Sources:
- [PydanticAI Decision Models — Confidence and thresholds](https://pydantic.dev/docs/ai/models/decision/#confidence-and-thresholds)
- [PydanticAI Decision Models — Tuning a threshold on your own data](https://pydantic.dev/docs/ai/models/decision/#tuning-a-threshold-on-your-own-data)
- [TypeSafe Confidence Guide](https://docs.typesafe.ai/confidence)
- [`gate-tool-calls-with-jev.md`](https://openrouter.ai/docs/cookbook/building-agents/gate-tool-calls-with-jev.md)

---

## 3. Window

- **Keep requests under about 32,000 bytes**: Keep the serialized evidence state and all questions combined below roughly `32,000` UTF-8 bytes so the call stays out of long-context degradation mode.
- **Summarize with tools first**: Extract file counts, symbol digests, or short snippets with local code before calling a decision model; never pass raw multi-file diffs or long documents.
- **Never send secrets**: Scan digests through deterministic secret guards before dispatching to hosted models.

Sources:
- [OpenRouter Jev Guide — FAQ (32,000-byte context boundary)](https://openrouter.ai/docs/guides/community/jev)

---

## 4. Option Order

- **Position bias exists**: "Jev leans toward the option that comes first."
- **Test choice symmetry**: When using `ChoiceQuestion`, reorder options in evaluations to verify selection stability rather than relying on a single arbitrary order.
- **Prefer `Score` for ordered scales**: Whenever options lie along an ordinal spectrum (complexity, severity, confidence tier), model the question as a `ScoreQuestion` instead of an unordered `ChoiceQuestion`.

Sources:
- [`model-jaggedness.md` — Choice option order](https://docs.typesafe.ai/model-jaggedness.md)
- [`choice.md`](https://docs.typesafe.ai/primitives/choice.md)

---

## 5. Score Levels

- **Describe situations, not degrees**: "A rubric level's description stands alone. Its member name is not sent, so describe the situation the level covers, not a degree" (`pydantic.dev`); "Describe situations, not degrees." (`docs.typesafe.ai`).
- **Avoid abstract labels**: Avoid bare adjectives such as `Trivial`, `Normal`, or `Hard`. Write concrete structural conditions such as `"The change touches one module and its tests"` vs `"The change adds a new subsystem"`.
- **One dimension per `Score`**: Keep every level along one measurable axis per `ScoreQuestion`.

Sources:
- [PydanticAI Decision Models — Where the wording comes from](https://pydantic.dev/docs/ai/models/decision/#where-the-wording-comes-from)
- [`score.md` — Writing good levels](https://docs.typesafe.ai/primitives/score.md)

---

## 6. Several Questions

- **Batch independent questions over one state**: Send all independent `NoulQuestion` predicates about the same evidence digest together in a single `DecisionRequest` (`decide_all` / `adecide_all`) instead of repeating the state across sequential single-question requests.

Sources:
- [OpenRouter Jev Tutorial — FAQ](https://openrouter.ai/docs/guides/community/jev-tutorial.md)
