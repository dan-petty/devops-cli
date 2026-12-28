# Design

## Decisions

### D1: One rule at the end of the package rules

Renovate applies `packageRules` in order, and the last match decides. The rules of the preset come first, so a rule of this repository with `enabled: true` turns the update on again. The rule names one file and one package. The five other caller files stay with the template.

### D2: Move the pin in the same change

The pin moves to v0.28.2 together with the render, so all callers name one release after the merge. The next Renovate run then shows if the rule works, because a newer release is out.

### D3: Keep the texts that name the deleted file

An ADR is a record, and the two specs and the test do not name the file as the source of a setting. A change of these texts would repair nothing.

## Rejected alternatives

- **Wait for the pull request of Renovate.** It would update the template and leave the pin of `pages.yml` where it is. Two more pull requests would follow.
- **Let the template render `pages.yml` here.** The file has local triggers and inputs for the Vue site. The template would remove them at each update.
- **Turn the update on for all six files.** Renovate and Copier would then move the same pins, and the Copier update would conflict.
