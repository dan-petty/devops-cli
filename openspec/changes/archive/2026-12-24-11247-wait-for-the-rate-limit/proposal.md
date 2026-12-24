# Proposal: #11247

## Why
LiteLLM answers HTTP 429 when the key of the jobs is over its limit of 120 requests each minute. LiteLLM refuses the call before its router, so the gateway makes no retry. The client does not send the call again, so one answer ends the run.

## What Changes
- An agent run waits for `retry-after` after an HTTP 429 of the gateway, then sends the same call again. One call gets at most 4 waits, and each wait writes one line to the log.
- The text in `gateway.py` names the request limit of the key.

The change fits one pull request.

## Capabilities
- `ai-agent-stream-retry`: a call that the request limit refuses waits and goes again.

## Impact
A call can wait 4 times, and each wait is at most 120 s, so the waits take at most 480 s. With the header of the key limit, a wait is at most 60 s. LiteLLM also answers HTTP 429 when no deployment of a model group is available, and its `retry-after` then holds the cooldown of the router. The wait counts toward the deadline of the call, which is 1200 s by default. The intake proposal has 45 s, a request of the consolidate judge has at most 300 s and a call of the project review narrative has at most 60 s, and their waits stay inside these limits. So an intake proposal does not wait for a reset of 60 s: it sends 2 calls and then fails with HTTP 429, as before. An implement job, a fix-checks job, a stage job and the structured calls of the Service get the wait. A call of `LLMClient.chat` and a call to a decision model keep their behavior.

## Feasibility
**The premise holds.** `handle_rate_limit_error` of LiteLLM 1.115.0 sends `retry-after` with the window of the limit, which is 60 s. The access log of the live gateway shows HTTP 429 on `/v1/chat/completions` and on `/v1/embeddings`. Before the change, 7 of the new tests in `test_gateway_call.py` failed.

**A share of the limit for embedding calls needs no code.** LiteLLM has the parameter `default_api_key_rpm_limit` for a deployment. It gives each key a limit for one model, below the limit of the key. The setting belongs to the gateway config of the infra repository, so this change does not hold it. It must wait until the code of #11229 is live: until then, one HTTP 429 of an embedding batch ends the call, and a lower limit gives more of them. dan-petty/homelab#2171 tracks it.

## Existing Tool Considered
- `RetryOnModelErrors` of pydantic-ai 2.83.0 obeys `retry-after`, limits the attempts and keeps the deadline. This change configures it. About 15 lines of code add the log line.
- The change deletes no code.
