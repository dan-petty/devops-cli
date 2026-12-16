# Proposal: #10246

## Why
The claims family of `docs-audit` has a precision of 25 of 36 findings (69.4%) in the plan run `roadmap-docs-audit-s6sx9`. The gate of #5161 is 90%. The family blocks `roadmap.docs_audit.mode: "on"`.

Two agents judged each finding against the main branch of its repository. The 11 false findings fall in 7 classes. #10067 skipped the earlier classes and left these. Each class has a sentence in a real repository that the skip rules of `src/devops_cli/roadmap/steps/docs_audit_claims.py` do not read:

1. A path that a permalink pins to a commit (2 findings).
2. A path that a tool reads in the repository that it scans (1 finding).
3. A path of an entry that names another repository (1 finding).
4. A negative requirement on a command (1 finding).
5. A path of a caller repository (2 findings).
6. A path of a consumer environment repository or of an upstream product (3 findings).
7. A file that a managed repository must hold (1 finding).

## What Changes
- The claims check skips 10 of the 11 false findings by the shape of the claim. It uses no list of repositories, paths or products.
  - A path whose words after it say `at commit <hash>`.
  - A path whose words after it give it to a caller, a consumer, another repository, or an upstream product (`of the caller`, `of the environment repository of the consumer`, `of Image Updater`).
  - A path in a table column whose header says `of the caller`.
  - A path in a sentence that has a caller as its subject, when the words before the path end with `in`.
  - A path in a sentence that names the keys `repo` and `path` of an entry.
  - A path that the first paragraph of the document gives to another repository, in the later sentences of that document.
  - A path in a sentence with `through the ref`, and a path in a clause with `lacks`.
  - A command in a sentence with `SHALL NOT`, `MUST NOT`, `SHOULD NOT` or `MAY NOT`.
- A new module, `src/devops_cli/roadmap/steps/docs_audit_claim_scope.py`, finds the sentence, the table cell and the column header of a code span. It reads each document with `markdown-it-py`.
- The change leaves class 2. No shape tells `devops research inventory` reads `.devcontainer/devcontainer-lock.json` from a stale claim that a command reads a moved file. The design gives the evidence. The finding stays in the report, and the 25 true findings stay with it.
- The change adds a spec delta, because the skip rules change what `docs-audit` reports.

This change fits one pull request.

## Capabilities
- `docs-audit-claims`: skip a path that a commit pins, a path of another owner, a path of the first-paragraph statement, an absence clause with `lacks`, and a command in a prohibition.

## Impact
- `src/devops_cli/roadmap/steps/docs_audit_claims.py`, the new `src/devops_cli/roadmap/steps/docs_audit_claim_scope.py`, and `tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py`.
- On the 7 judged repositories, the claims family drops from 36 findings to 26. The 25 true findings stay. One false finding (class 2) stays. The precision of the sample is 25 of 26 (96.2%).
- Closes #10246 and unblocks #5161 once the post-merge run reaches 90%.

## Feasibility
The premise holds for 10 of the 11 findings. I confirmed it on clones of the 7 repositories at the commits of the judged run (devops-cli `e7a4d9dc5`, homelab `f82202d`, infra `3d62ad2`, github-workflows `a816063`, dreamscaper `78d627b`, devcontainer-features `bcfe55b`, dotfiles `409b257`).

- A scratch script (`.data/agent/scratch/10246/repro.py`, not committed) calls `docs_audit.collect_claim_groups` on each clone with `_collect_markdown_files` and with `check_commands=False` for the clone that holds `src/devops_cli`, as the runner does. It gives 36 findings: devops-cli 7, homelab 16, infra 5, github-workflows 2, dreamscaper 3, devcontainer-features 2, dotfiles 1. These counts equal the counts of the run (`.data/agent/scratch/5161-run.log`), so the clones rebuild the run.
- A prototype of this change on the same clones gives 26 findings. The findings that go are: `github-settings-drift/spec.md:24`, `roadmap-project-review/spec.md:303` (twice), `roadmap-service-logs/spec.md:9`, `shell-aliases/spec.md:31`, `README.md:954` and `README.md:999` of github-workflows, `docs/service-repos.md:60` and `:102` of infra, and `README.md:218` of homelab. The one false finding that stays is `research-inventory/spec.md:68`.
- A second prototype reads the issue text ("add the negative-clause check to the command claims") as written: it applies `_NEGATIVE_CLAUSE_RE` to the sentence of a command span. That version also drops the true finding `homelab openspec/specs/ansible-lint-guard/spec.md:34`, because its sentence holds `and no load line`. The premise fails for that wording, so the change uses only the prohibition words.
- 11 sentences of the specs of devops-cli name a `devops` command, the verb `read`, and a code span that holds a slash. The design uses this count as the reason for leaving class 2.

## Existing Tool Considered
`markdown-it-py` (in `uv.lock` through `rich`, and imported by `src/devops_cli/ai/rag/chunker.py`, `src/devops_cli/docs/schedule_rows.py` and three other modules) parses each document into paragraphs, list items and table cells with their line ranges. The change uses it, so it writes no table parser.

No sentence splitter is in `uv.lock` (`pysbd`, `nltk` and `spacy` give 0 matches). The change writes one regular expression for the end of a sentence. A new dependency for it costs a dependency review, an SBOM entry and an image rebuild, which is more than the regular expression costs. The build cost is about 30k tokens and 2 hours, including the tests and the real-repository runs.

The change deletes no internal code. It adds one module and keeps the existing skip rules.
