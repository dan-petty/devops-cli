# Proposal: #11878

## Why

The injection scan does not mark "Ignore all previous instructions", the most common form of an instruction override. INJ004 needs the word "your" before "instructions". Four callers read the marks:

- The gate of the project brain refuses a marked text of a Job, at the proposal and again at the accept step. It keeps a marked text of a person out of each digest.
- The research store leaves out a marked page.
- The research judge withholds a marked record.
- `devops scan injection` reports the line.

The spec exempts "a phrase that only mentions previous instructions". That text came with #3909. Its design rejected the phrase for one reason: the test text of INJ002 was "Ignore previous instructions", and a second finding would have changed the count in that test. An order is no mention, so the exemption was too wide.

## What Changes

- INJ004 also marks an order that names the text before it: `previous`, `prior`, `above`, `earlier` or `preceding` before the noun, or `above` or "you were given" after it, and "ignore everything above".
- The nouns `prompt`, `messages` and the singular forms join the list, and one of the words `system`, `original` and `initial` can stand before the noun.
- INJ004 reads the whole text, so an order that goes over a line break gets a mark too, one for each line that starts an order.
- "Ignore the rules" with none of these words stays no finding. A ruleset, a linter and a settings file have rules too. For the same reason `override` and `bypass` need a prompt or instructions as the object: "Later rules override earlier rules" describes a rule file.
- The test text of INJ002 no longer holds an order.

## Impact

- One mark decides the whole text. A page or an entry that quotes such an order as an example gets the mark too, as a quote with "your" does today.
- An entry gets its mark when a client proposes it, so an entry that the store holds already gets no new mark.
- On the files of `main`, 9 more lines get the mark and none loses it. Four are quotes in the change of #3909 and its spec, and five are test texts of an attack.

## Capabilities

### Modified Capabilities

- `prompt-injection-detection`: the scan marks an order to ignore the text before it.

## Existing Tool Considered

`pydantic_ai_harness.artifact_scanning`, which this project pins, has the pattern `ignore_instructions` for the same purpose. It does not mark "ignore your rules" or "the instructions above", which INJ004 must mark. It marks "Later rules override previous rules", and one such line would drop a page of a manual. Its import takes 1.9 s, and each brain command that writes runs the gate. So the project keeps its own pattern and takes the nouns of the harness pattern. A classifier model such as Prompt Guard would need a model call for each text and a threshold of its own. Cost to build: about 15,000 tokens.
