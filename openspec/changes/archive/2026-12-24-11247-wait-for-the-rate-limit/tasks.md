# Tasks

## 1. The wait for the request limit

- [x] 1.1 Add the tests of the wait, its limits, its log line and the other statuses, which fail on the base, and add `RateLimitWait` to the capabilities of each gateway agent
  - Verification: `$ uv run pytest -n 4 tests/ai/models/test_gateway_call.py tests/ai/client/test_agent_factory.py -q`
- [x] 1.2 Add the tests of an HTTP 429 after a tool call of the implement agent and of the stage agent
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent.py -k gateway_model -q`
- [x] 1.3 Add the tests of an intake proposal, of a judge call and of the project review narrative under a lasting HTTP 429, which fail with no `request_timeout`, and make the time limit of the caller the deadline of the call
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/test_roadmap_consolidate_judge.py tests/roadmap/project_review/test_narrative.py -k rate_limit -q`

## 2. The commands that do not start

- [x] 2.1 Add the tests of one command and of each command that does not start, which fail on the base with the error of the live job, and add `fail_timed_out_calls`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k "not_start or never_start" -q`
- [x] 2.2 Add the tests of a different error of the workspace, which fail on the base, and end the run with a reason and a class
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py -k workspace -q`

## 3. Documents

- [x] 3.1 Write the wait and the failed call in the documents and the knowledge base
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Expected 3 of #11247: the setting `default_api_key_rpm_limit` of the embedding deployment belongs to the gateway config of the infra repository. It must wait until the code of #11229 is live. A follow-up item in the infra repository tracks it.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
