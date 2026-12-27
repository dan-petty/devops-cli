# Design

## Context

See `proposal.md` for the problem. These facts shape the design. The library paths are of `pydantic-evals` 2.83.0 and `pydantic-ai` 2.83.0, the versions of `uv.lock`.

- `LLMJudge.model` takes a `models.Model` object (`pydantic_evals/evaluators/common.py:229`). `get_task_model("refine")` gives such an object, so the request goes through the gateway client of the project.
- The library owns the agent of the call. `_run_grading_agent` calls `agent.run(user_prompt, model=..., model_settings=...)` on `_judge_input_output_expected_agent` (`pydantic_evals/evaluators/llm_as_a_judge.py:124-160` and `:273`). It passes no capabilities.
- The spend record, the count of the cap and the retries of the project are capabilities that `build_agent` gives to its agents (`src/devops_cli/ai/client/factory.py`). So a plain `LLMJudge` call writes no spend record and counts in no cap.
- `Agent.override` takes `name` and `capabilities` (`pydantic_ai/agent/__init__.py:3090-3106`). It is a public method.
- `answer_item` drops the text of an answer that a check refuses, so the score file needs the reply itself.

## Goals / Non-Goals

**Goals:**

- A right answer matches with other words, more detail, another class or another file.
- A judge that is wrong on a known pair scores no gold case.
- A person can read why a case fails.
- Each request of the judge has a spend record and counts in the cap of the run.

**Non-Goals:**

- No change of the bar, of `roadmap.resolve.mode`, or of the prompts of the answer step.
- No live gold run. It comes after the release.
- No work on the answers that are wrong or absent (point 5 of #11650).

## Decisions

- **`LLMJudge` with the capabilities of the project.** `judge_match` calls `LLMJudge.evaluate_sync` inside `Agent.override` on the agent of the library. `request_capabilities` of `factory.py` gives the spend record and the retries, and `build_agent` uses the same function. The hook of `SpendCap` checks the cap before each request. A test reads the record of the spend ledger, so an update of the library that goes past the override fails the test.
- **The judge runs on the model of the task `refine`.** The provenance of the score names that model. A second setting has no measurement that asks for it.
- **The rubric is a file of `src/devops_cli/ai/tasks/`.** It permits more detail and other words. It refuses an opposite answer, another choice, an absent part, another subject and a contradiction.
- **The planted pairs are constants of `resolve_match.py`.** Their questions and gold answers are of the gold set. The answers of the first two pairs are of the live run of 2026-12-25. The pair `same` is the one of ADR 0043, which the challenger refused. Both texts of that pair leave out one equal sentence, because no file of `src/` names a superseded record (`tests/invariants/test_adr_superseded_citations.py`). The challenger refused the short pair in 4 of 5 live calls. The answer of the pair `more detail` holds two details that its gold answer leaves out. With a rubric that forbids more detail, the live judge got this pair wrong in 5 of 5 calls, and the pair of ADR 0043 in none of 5. The pairs run through the same call as the gold cases, so they test the model, the rubric and the client together.
- **A wrong pair raises an error and writes no score.** A score of 0 of 58 from a judge with a fault looks like a score of the answers. The error names the pair, the reason of the judge and the spend.
- **`GoldScore.cases` holds the entry of each case.** `_KeptReply` keeps the reply of the answer step, so an answer that a check drops keeps its text. Each source has the mark `verified`. The gate does not read the entries, and a score file with no entries stays valid.
- **The score file stays private to the machine.** `gold_score_path()` gives a file in the data directory, which git ignores. Only the scorer and the gate use the path. The packaged `src/devops_cli/roadmap/gold_score.json` is in git, so a live score that goes there leaves `cases` out.
- **The four gold answers tell what the tree at `base_commit` does.** Their questions, names and classes stay, and each has a new source with an exact quote.

## Rejected alternatives

- **`LLMJudge` as an evaluator of the `Dataset` of the run.** The result of a case is then in two places, and an error of the judge becomes an `EvaluatorFailure` of the report and not a stop at the cap. The spend record is absent in that form too (`llm_as_a_judge.py:124-160`).
- **An agent of the project with its own prompt.** `build_agent` gives the spend record with no override. AGENTS.md rule 3 asks for the open tool first, and the override needs one `with` block.
- **`set_default_judge_model`.** It sets the model only (`llm_as_a_judge.py`), so the spend record stays absent.
- **The challenger with the two texts exchanged.** On the 52 saved answers it refuted 45, and 47 in the first order (#11650).

## Risks / Trade-offs

- **The override names a private agent of the library.** An update can rename it. The import then fails in the tests, and Renovate opens the update as a pull request with these tests.
- **A model with no text output goes to another agent of the library**, `_non_text_judge_agent`, which has no override. The answer step needs a model that writes text, so such a model is no choice for the task `refine`.
- **The judge can be wrong on a hard pair.** In two runs over the 52 saved answers, it matched 45 and then 47, and 4 cases changed their verdict. So one gold run near the bar is not a sure result. The score file gives the reason of each verdict, so a person can check it.
- **The judge and the answer step share one model.** A fault of the model can hide a fault of an answer. The gold answers are fixed texts, each with a quote that the base commit holds, and two of the planted pairs must miss.
