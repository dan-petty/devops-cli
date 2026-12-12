# Design: Four-Arm Group-Analysis Benchmark (#5820)

## Decisions

1. **An arm is a checkout.** Prompts load only from the package, so each arm runs `devops review benchmark <targets> -n 3` from its own checkout with its own `DEVOPS_CLI_DATA_REVIEWS_DIR`. The run store holds one `review-benchmark` run for each arm, all with one corpus digest.
2. **Score from the saved session.** A producer's G10 accept rate is the dispatched (not `skipped`) groups with status `verified` that hold its findings, over all dispatched groups that hold its findings. A group counts once for each producer in it. Prompt tokens per accepted group is the summed `group_analysis` stage prompt tokens over the verified groups.
3. **Rule.** Keep an arm only when its `mypy` and `semgrep` rates are above the upper bound of the A/A `[min, max]` floor, no producer is below the lower bound, and prompt tokens per accepted group rise by 10 % or less over the baseline. `pydantic-evals` (`Dataset`, `Case`, `Evaluator`) runs the rule for each candidate arm.
4. **Corpus.** Three pinned `click` files in a scratch repository with strict mypy, a `python_version` and a `uv.lock` (the review runs mypy only when the lock files of tree and checkout match). Model: one gateway group, `local/qwen3.8:27b`.
5. **Outcome.** G: `mypy` 0.80 and `semgrep` 1.00 beat the floor, tokens per accepted group fall 38 %, but `c901` is 0.33 against a floor of 0.50, so the rule deletes it. L: fails `mypy`, `semgrep`, `c901`, `ruff` and the token gate. The pull request ships neither section and no lens wiring.

## Existing Tool Considered

`pydantic-evals` (locked, used by `devops roadmap eval intake`) evaluates the rule for each arm. The existing `devops review benchmark` and run store record the runs. The change adds only the scorer and rule.
