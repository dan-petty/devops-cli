# Design: #8317

## Decisions

- **One line for 7 exceptions.** The line of `AGENTS.md` and of the template names the merge outside homelab, a secret value, hardware, a release, an exposed credential or a provider login, a risk past 14 days and an edit of `config.yaml`. The template adds the pointer to the Agent Steps of `SECURITY.md`, because a generated repository has no such link. Options compared: a short pointer only (rejected, because an agent that reads only the line loses an exception), the full list (chosen). The 4,500-character limit holds because other words of both files are shorter.
- **A test for each exception.** `test_person_line_names_each_exception` runs one case for each exception, so a lost exception names itself.
- **Alert dismissal.** The text follows the rule of the owner decision: any severity only as `false positive`, `used in tests` only for MEDIUM or LOW. A second agent reviews before the dismissal of a HIGH alert. A CRITICAL alert has the same review, because its risk acceptance stays with the owner; this is the stricter reading of the rule. A run dismisses at most 10 alerts. The spec scenario now says the same as the text.
- **Required checks.** `CONST_TF_CONVERGE_ALLOWED_CHANGES` holds one address, so `devops tf converge` refuses the required checks of another repository until #8227. So the 3 documents say that a person applies the change until then.
- **ADR 0035, 0041 and 0046.** The ADR rules allow a Status History line only. Each record has the line of #8243 (2026-12-03) for the rule that moved, so no line is added.
