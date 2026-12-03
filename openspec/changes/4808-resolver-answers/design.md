# Design

## Decisions

- **One agent run for each item.** `AgentAnswerer.answer` calls `investigate` with `InvestigationTools(source, sha)`, with no web tool and no page fetch, and the reply type `AnswerReply`. The limits are settings of `roadmap.resolve` (ADR 0048), and their defaults are the bounds of the row in ADR 0021: 6 questions, 60 requests and tool calls and 400,000 tokens an item, and 0.10 USD a run. The settings load refuses a count above 4 times its default and a USD cap above its default, because a USD ceiling stays hard. The model is the model of the task `refine`, whose tools the run uses.
- **The source gate reads the sources again.** `verify_source` takes a `SourceReader`: the file at the pinned commit (`git show <sha>:<path>`), the comment of the repository at its page, or the answer of a read-only tool. A source passes only when its text holds the quote, with the white space made one space. The record keeps the SHA-256 of the text.
- **The post-check reuses the owner classes.** `post_check` reads each sentence with `owner_class_of`, the table that `classify_question` uses. The table already leaves out a rotation of a value that no agent sees, a repository setting and a homelab node (owner decision of 2026-12-03). A sentence that names a person as the actor passes.
- **An owner question gets a frame and no answer.** The answer for an `OWNER` question is the recommendation of its frame when it passes the gate, the post-check and the challenger. Else the frame recommends the rule of AGENTS.md. One frame for each comment, as refine does: a later question waits for a later round.
- **The cap stops the run before a call.** `SpendCap.observe` sums `cost_usd` of each recorded call. The estimate of the next call is the largest call of the run. A pydantic-ai hook checks the cap before each model request. `SpendCapReachedError` is a `UsageLimitExceeded`, so `investigate` ends the run as a spent budget, and `run_resolve` stops before the next item.
- **The comment guard reads GitHub first.** The comment holds `<!-- resolve-answers:<hash> -->`. A round posts only when the hash of the last comment of the job differs (ADR 0047, rule 4). The marks follow the comment, so a stop after any write writes nothing twice.
- **The useful share reads the issue events once.** A live run reads `changes_since` from the oldest due answer. It marks each answered item once, 7 days after the answer, and adds one count.
- **The gate reads a score file.** A run without `--plan` reads `roadmap_eval/resolve/gold_score.json` from the data directory. No file is 0 matches. A score of a gold set of another size fails.

## Rejected alternatives

- **A new `--confirm` option.** `devops roadmap resolve` writes without `--plan`, as the requirement "Resolve command options and modes" of `openspec/specs/roadmap-resolve/spec.md` says. A second write switch gives two names for one mode, so the run without `--plan` is the live run that the gate holds.
- **Trust the citation of the model.** The evaluation of 2026-12-03 counted 33 refine lines with `refine.failed_check=missing_source`, so a citation with no check fails today.
- **Refuse each text that names a merge or a secret, with any actor.** It drops the criterion of a `P_STEP` question, which names a person as the actor (`test_a_person_step_becomes_one_criterion_that_names_a_person`).
- **Refuse a repository setting or a host, as the body of #4808 says.** The owner decision of 2026-12-03 makes them agent steps, and `classify_question` already gives them no `OWNER` class (`test_an_agent_step_of_the_owner_decision_of_2026_12_03_is_no_owner_question`).
- **Rely on the gateway cap.** It gives no count for one run of this step. The cap reads `observe_llm_calls` (`src/devops_cli/ai/spend/ledger.py:941`).
- **Read the label changes of each answered item.** Two reads for each item at each run. One read of `changes_since` serves every due item.
- **Run `resolve.question_class` in shadow now.** `check_modes` (`src/devops_cli/roadmap/decision_table.py:93`) refuses `shadow` with no fitted cuts file, and the fit needs the labels of the census, which no file holds. #8283 fits it.
- **Build the gold set in this change.** The census sample of 113 questions is not stored, so the set must be built again from live questions and each source checked: a separate piece of work (#8283).
