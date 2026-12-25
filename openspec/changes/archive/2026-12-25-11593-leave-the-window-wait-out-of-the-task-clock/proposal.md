# Proposal: A wait for a full request window takes no time from the task agent

## Why

Each GitHub request of the roadmap step `task` waits for a place in the shared request windows (#11526). The clock of the agent counted this wait as run time. When a window stayed full, the agent reached its time limit without work, and the step stopped the item for good. A person then had to edit the item to start it again. A full window is a state of the Service and no fault of the item.

## What Changes

- `RequestWindows` counts the time in which a request of the process waits for a full window. The step `task` gives its agent a clock that leaves this time out.
- `RequestWindows` takes an end for its waits. The step `task` sets it 5 minutes before the deadline of its Workflow. A request that meets a full window after that time raises `RequestWindowFullError`, and the step ends with exit status 75. It makes no further write, and the item stays due.

## Capabilities

### Modified Capabilities

- `roadmap-task-row`: a wait for a full window counts as no run time, and a window that stays full stops no item.

## Impact

`src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/commands/roadmap_step_task.py`, one exception, one message and one constant. No other step sets the end of a wait, so each other step waits as before. No setting and no manifest changes.

## Existing Tool Considered

`limits` gives the state of a window but does not wait, so it has no count of waits. ADR 0051 refused a library for synchronous deadlines. The change adds no dependency.
