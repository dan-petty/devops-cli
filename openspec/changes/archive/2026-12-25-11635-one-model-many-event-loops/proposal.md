# Proposal: #11635

## Why

Each second call of one model fails with `RuntimeError: Event loop is closed`. A connection of an HTTP client belongs to the event loop that opened it. `devops ai chat` and `devops roadmap eval resolve` end the event loop after each turn and each case, and they keep the model. In a chat of three messages, the second message gets the error. In the live gold run of 2026-12-25 with release 0.428.0, 61 of 68 cases ended with the error, so the run gave no score for #11433.

Pydantic AI 2.83 gives a run on a new event loop a new client, but only when its provider made the client. devops-cli builds each client at its own HTTP entry point, which checks the address of each connection, and gives it to the provider. So the provider kept the client of the closed loop.

## What Changes

- The provider owns the client that devops-cli builds for it, and knows the function that builds the next one. So Pydantic AI replaces a client whose event loop ended, for each caller.
- A chat turn and a gold case close the client of the model before their event loop ends. `close_model_http_client` enters and leaves the context of the model, so it closes the clients of a fallback model too.

## Capabilities

### New Capabilities

- `ai-model-http-client`: a model answers on each event loop, and an owner of an event loop closes the client.

## Impact

- `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/models/ollama.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/roadmap/resolve_eval.py`.
- No setting, command, metric or prompt changes. A chat turn opens a new connection.

## Feasibility

**Premise verdict:** holds

- `test_each_turn_of_a_chat_gets_its_reply` fails on the base with `RuntimeError: Event loop is closed`, with the stream and without it.
- Before the change, `close_model_http_client` read the provider of the model. A `FallbackModel` has no provider, so three turns without the stream left three open connections.

## Existing Tool Considered

Pydantic AI has the tool: `Provider._refresh_http_client` replaces the client that a provider owns. It has no public way to name the function that builds the client, so the change sets the two attributes that the providers of Pydantic AI set themselves. The tests use a real client and a real server, so they fail when an update of Pydantic AI changes these attributes. A new model for each turn or case was the other option, and it leaves the fault in each other caller.
