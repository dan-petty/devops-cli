# ai-model-http-client Specification

## Purpose

A model that devops-cli builds answers each call, also when each call has an event loop of its own. The HTTP client of the model opens its connections on one event loop, so the client must change with the loop.

## ADDED Requirements

### Requirement: A model answers on each event loop
The provider of a model SHALL own the HTTP client that devops-cli builds for it. A run on another event loop than the last one SHALL get a new client of the same HTTP entry point, when the last loop does not run.

#### Scenario: Three chat messages
- **WHEN** a person sends three messages in one `devops ai chat`, with the stream or without it
- **THEN** each message gets its reply, and the history holds the three replies in their order

#### Scenario: Live gold cases with one model
- **WHEN** `devops roadmap eval resolve` asks one model for three gold cases
- **THEN** each case gets its reply, and no case ends with an error of the event loop

### Requirement: The owner of an event loop closes the client
A chat turn and a gold case SHALL close the HTTP client of the model before their event loop ends, also when the run fails. For a fallback model, they SHALL close the client of each of its models.

#### Scenario: No connection stays open
- **WHEN** a chat turn or a gold case ends
- **THEN** the server has no open connection of its client

#### Scenario: A turn that fails
- **WHEN** the gateway refuses the request of a chat turn, or the spend cap stops a gold case
- **THEN** the server has no open connection of its client

#### Scenario: A fallback model
- **WHEN** a person sends three messages in one `devops ai chat --model cascade`
- **THEN** each message gets its reply, and the server has no open connection of its client

#### Scenario: A closed client
- **WHEN** a model runs again after its client closed
- **THEN** the run gets a new client and its reply
