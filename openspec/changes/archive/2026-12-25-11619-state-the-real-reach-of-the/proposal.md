# Proposal: #11619

## Why

#11598 told the stage agent what an implement agent can reach and what to do with a live read. Two reviews of that change found one false rule and three gaps (#11619):

- The stage prompt says that the implement agent can reach only the checkout, the package index and the model gateway. The pod also has public HTTPS on port 443 (rule 5 of `k8s/devops/networkpolicy.yaml`).
- The stage prompt returns an item only when its wanted result is a live read. An item that first needs a live read, such as a limit that must follow a measured value, matches no rule.
- A bullet for a read after the merge names the read but not its command.
- The implement prompt permits only a value that a command printed or that the task gives. Read word for word, this forbids each new constant.

## What Changes

- `src/devops_cli/ai/tasks/roadmap_stage_coder.md` names the checkout, the model gateway and public HTTPS hosts, such as the package index. It returns an item that is, or first needs, a live read. A bullet for a read after the merge gives the command in a code span.
- `src/devops_cli/ai/tasks/roadmap_implement.md` keeps the rule against an unmeasured value and loses the sentence that permits only two sources of a value.
- The specs and the tests of both prompts state the same rules.

## Capabilities

### Modified Capabilities

- `roadmap-stage/phases`: the three requirements on the reach, the read after the merge and the returned item.
- `roadmap-implement-runner`: the requirement on unmeasured values.

## Impact

The change is text in two prompts. The network policy does not change: a plan can now use a public source, which the pod could always reach.

## Existing Tool Considered

No tool applies: the change corrects the text of two prompts. The cost is about 30k tokens.
