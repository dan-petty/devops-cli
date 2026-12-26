## MODIFIED Requirements

### Requirement: Each MCP tool call runs in a child process
The dispatcher SHALL run each tool call as one child process: the Python interpreter of the server with `-P -W ignore -m devops_cli.entry` and the words of its command, through the process seam with its timeout, the pipes of both streams and an empty stdin. It SHALL return the exit code of the child and its combined output, or its stdout alone for a brain command that succeeds, `Success` for an empty output with exit code 0 and `no output captured` for an empty output with another code.

#### Scenario: A tool call is dispatched
- **WHEN** A test dispatches `devops workspace -h` with a timeout of 60 seconds over the process fake.
- **THEN** The recorded request holds the argv of the interpreter, `-P`, `-W`, `ignore`, `-m`, `devops_cli.entry` and `workspace -h`, the timeout, both pipes and an empty stdin, and the dispatch returns the exit code and the output of the fake.

#### Scenario: An empty answer
- **WHEN** The process fake answers a tool call with exit code 0 and no output.
- **THEN** The dispatch returns exit code 0 and the text `Success`.

#### Scenario: A normal child keeps its result
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k normal_child` dispatches a call over `process_fake` that answers exit code 7, `out` on stdout and `err` on stderr, and then dispatches a second call on the same one slot with a timeout of 5 s
- **THEN** the first dispatch returns exit code 7 and a text that holds `out` and `err`, and the second dispatch returns the answer of the fake.
