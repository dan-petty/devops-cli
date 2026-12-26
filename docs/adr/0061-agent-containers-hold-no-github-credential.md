---
status: accepted
date: 2026-12-04
decision-makers: [owner]
issue: 8536
tracker: 5233
supersedes: ["0018", "0030", "0036"]
body-hash: 1904a71247d2667b51c2d4fa8703418478c34087582ebfdea922d84815bb2226
---

# Agent containers hold no GitHub credential

## Context and Problem Statement

ADR 0018, ADR 0030 and ADR 0036 state how a roadmap step runs an agent with a shell. Their bodies no longer match the code. #4098 closed the run tool of ADR 0018 as not planned. #3700 and #6814 gave each phase its own container. #8280 removed `--phase all` from stage. #8249 left `openspec validate` as the one check of the stage agent, and #8356 left it as the one plan check of stage `publish`. ADR 0030 and ADR 0036 stayed `proposed`, so the alternatives check reads neither.

## Decision Drivers

- The shell of an agent does not run next to a GitHub credential, as [ADR 0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) states for an agent pod.
- A check that the model can skip, or report wrongly, is not a gate.
- Use stock agent tools (#6705), and keep each tool replaceable (owner, 2026-11-13, #5427).

## Considered Options

- **Three phases in their own containers, with the agent outputs read as data**: chosen.
- **The agent and the App key in one container**: rejected, because a hook or a git setting that the agent writes reaches a later call with the token.
- **A sandbox command server for the agent shell (#3694)**: rejected, because it keeps the agent and the key in one pod.
- **A git bundle from the agent**: rejected, because a bundle carries refs, tags, history and authors.
- **Trust the end and the checks that the agent reports**: rejected, because an agent can break its clone or skip a check.
- **A custom agent engine with its own tools**: rejected, because a stock harness agent covers them (#6705).
- **A run Job with an allow-list for each command of the agent**: rejected, because the agent container already runs its shell with no GitHub credential (#4098).
- **bubblewrap, nsjail or unshare in the agent container**: rejected, because each needs a user namespace, and the `RuntimeDefault` seccomp profile of the pod refuses it (#2695).
- **gVisor as the runtime class of the agent pods**: deferred until a run of the phases passes under `runsc` in the cluster.
- **The agent-sandbox controller of `kubernetes-sigs`**: deferred until it runs in the cluster and a run of the phases is measured.

## Decision Outcome

Chosen option: "Three phases in their own containers, with the agent outputs read as data", because the agent reaches no GitHub credential from its clone, and the rules of `publish` run outside the model.

- A roadmap step whose agent has a shell runs three phases on one run folder: `prepare`, `agent` and `publish`. In a runner Job or a stage Job, each phase has its own container, and ValidatingAdmissionPolicy `roadmap-service-jobs` refuses another shape.
- `prepare` and `publish` hold the App key and a token for the one repository, with only the permissions of the phase. Neither runs a program of the pull request. `prepare` makes a clone with no credential in it. It writes the base and the lease in a state folder that the agent container does not mount.
- The `agent` container holds the model key and no GitHub credential. The agent phase refuses to start with the App key or a GitHub token in its environment, and makes no GitHub call. The stage agent phase also refuses a gh login. Its engine is the stock `Coder` agent of pydantic-ai-harness. The run folder is the interface, so another engine changes only the agent phase (#7958).
- `publish` reads the agent outputs as data: a size limit, no link, no FIFO, enums and numbers, and masked text. In a new repository, it applies each patch with `git apply --index` as one bot commit. It refuses a new or changed link, a gitlink, a `.gitmodules` change and a workflow file that the merged plan does not name.
- `publish` takes the push target from GitHub and from the state of `prepare`, checks the claim again before the push, and pushes with `--force-with-lease`. Stage `publish` also runs `openspec validate --strict` on the new tree. The required checks of the pull request are the gate ([ADR 0043](0043-required-checks-and-main-ruleset-gate-merges.md)).
- The phases use plain git commands, with no `read-tree`, `write-tree` or `commit-tree`.
- The pod is the sandbox: no ServiceAccount token, UID 1000, a read-only root, no capability, and the egress of the namespace perimeter. The shell of the agent is not a security boundary.
- No code makes a Job from the run Job template of ADR 0018. The template and its controls stay for the review scan Job that the owner chose on 2026-12-04 (#5243). The controls include no credential and a read-only checkout.

### Consequences

- Good, because an agent that writes the settings or the hooks of its clone reaches no call with the token.
- Good, because the agent uses stock tools, and its engine can change with no new record.
- Bad, because the agent container holds the model key and has the egress of the namespace perimeter, which includes public HTTPS. So a model command can send the key or the clone to a public host. The owner accepted this risk on 2026-12-04, and `SECURITY.md` records its review date.
- Bad, because `--phase all` of implement, fix-checks and fix-conflict still runs the three phases in one process, next to the App key. No runner Job runs it, because each container gets its own `--phase`.
- Bad, because the commits of the agent stay in its clone, and a killed Job loses its work.

### Confirmation

- `tests/roadmap/phases/test_roadmap_phase_publish.py`: the bot commit, the lease, the claim check and each hostile patch.
- `tests/roadmap/implement/test_roadmap_implement_phases.py`: `prepare` starts git only, and each phase token has only its permissions.
- `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/commands/test_roadmap_step_fix_checks.py` and `tests/roadmap/stage/test_roadmap_stage_agent_phase.py`: the agent and its shell get no GitHub credential.
- ValidatingAdmissionPolicy `roadmap-service-jobs`: only `agent` reads the model key, and only `prepare` and `publish` read the App key.

## More Information

- The specs: `openspec/specs/roadmap-phases/spec.md` and `openspec/specs/roadmap-fix-checks/spec.md`.
- The token sets of each phase: [ADR 0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md), #6780 and #8235.
- The first designs: [ADR 0018](0018-a-sandboxed-read-only-run-tool-for-the-planner.md), [ADR 0030](0030-roadmap-steps-run-their-agent-apart-from-the-app-key.md), [ADR 0036](0036-the-stage-agent-runs-stock-coder-and-publish-checks.md), #2695 and #3702.

## Status History

2026-12-14: Fact out of date: --phase all is removed (#8540).
2026-12-24: Fact out of date: the run Job template of ADR 0018 and its scan Job are removed (#11298).
2026-12-25: Fact out of date: the refine unit runs in phases too. Its containers `agent` and `judge` hold the model key, and its container `read` between them holds the App key (#10265).
2026-12-26: Fact out of date: gVisor is no longer deferred. RuntimeClass `gvisor` is the compensating control for the agent containers of implement and stage (#11325).
2026-12-26: Fact out of date: the agent pods of implement and stage have no public HTTPS of the namespace perimeter. They reach named hosts through a proxy (#11328, ADR 0082).
