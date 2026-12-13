# Design

## Decisions

- The row of `general` needs a hit of an engine outside `ARTICLE_ENGINES` (`wikipedia`, `wikidata`). These engines give the article of a title that matches the query and no web result, so a reply with their hits alone shows that no `general` web engine answered.
- The rule names the engines that do not count, not the engines that must answer. The kept set lives in dan-petty/homelab, and it can change there without a change of this command.

## Rejected alternatives

- **A minimum number of hits for `general`.** `wikipedia` gave 1 hit and the web engines gave 10 to 12, but a number between them is arbitrary, and one slow web engine can return fewer hits.
- **A list of the web engines that must answer (`duckduckgo`, `yahoo`).** It ties the command to the settings of dan-petty/homelab. A change of the engine set there would fail the check with no fault of the service.
- **Read `GET /config` and compare it with `keep_only`.** The command does not read the settings of dan-petty/homelab, and an engine that is loaded can still refuse each query.
