# Vision

This page says what devops-cli is for, which principles it follows today, and where it goes next. The plans are in the GitHub issues and milestones ([ADR 0042](adr/0042-issues-labels-and-body-records-hold-roadmap-state.md)). An idea becomes work when someone opens an issue for it.

## Goal

One tool that takes care of the routine work around Git, Kubernetes and code review, for an engineer at a terminal and for an AI agent. A person stays in charge of each change to the code.

## Principles

devops-cli follows these principles today. Each one links the document that describes it.

1. **Work in a dev container.** Each contributor gets the same tools and the same Python version ([dev container guide](DEVCONTAINER_USAGE.md)).
2. **Keep secrets in a secret store.** Tokens and API keys go to the keyring of the operating system, and no configuration file holds one ([security policy](../SECURITY.md)).
3. **Check each outgoing connection.** The HTTP clients check the address that they connect to, and they refuse cloud metadata addresses ([security policy](../SECURITY.md)).
4. **Let tools find the defects.** A review finding comes from a scanner, a vulnerability database, a tested rule or a sandbox run. A language model connects and explains the findings ([ADR 0053](adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md)).
5. **Use a rule before a model.** When a fixed rule can make a decision, the rule makes it ([ADR 0044](adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md)).
6. **Use an open tool before new code.** `k9s`, `gh-dash` and `tuicr` do their part well, so the dashboard covers only what no open tool covers ([dashboard tabs audit](DASHBOARD_TABS_AUDIT.md)).
7. **Test new behavior first.** A change also passes limits for coverage, complexity and nesting ([quality limits](../CONTRIBUTING.md#quality-limits)).
8. **Make the work visible.** Metrics, traces and logs show what the tool and its services do ([telemetry](TELEMETRY.md)).
9. **Plan in public.** Each item is a GitHub issue with a written plan, and a person merges each code change ([ADR 0062](adr/0062-openspec-changes-plan-each-item.md), [SDLC workflow](SDLC.md)).
10. **Change freely before `1.0.0`.** The project is alpha software, so a release can change a command. From `1.0.0` it follows semantic versioning ([versioning policy](../RELEASE_CYCLE.md#versioning-policy)).

## Themes

These themes have open issues:

- **Shared project memory:** agents and people find earlier decisions and documents in one index ([#4624](https://github.com/dan-petty/devops-cli/issues/4624)).
- **Better search for AI answers:** measure and improve how the tool finds the right document ([#4961](https://github.com/dan-petty/devops-cli/issues/4961)).
- **Graded agent work:** measure how well each agent job does, and choose the model from the result ([#5164](https://github.com/dan-petty/devops-cli/issues/5164)).
- **Reviews of a whole project:** look back at a release or at a month, and not only at one change ([#4679](https://github.com/dan-petty/devops-cli/issues/4679)).
- **Issue care:** keep the issues sorted, current and complete ([#4780](https://github.com/dan-petty/devops-cli/issues/4780)).
- **A sturdier roadmap Service:** run its jobs on Argo Workflows and keep their shared state in Valkey ([#4517](https://github.com/dan-petty/devops-cli/issues/4517)).

## Ideas

Nobody has planned these ideas yet, and some of them may never happen. To move one forward, open an issue and say what problem it solves for you.

- Send sensitive code to a local model, and use a hosted model only for the hard parts.
- Test how well the tool works when the usual model is not available.
- Check a model before it runs on a GPU of your own.
- Try several fixes for a hard defect in parallel, and keep the smallest one that passes.
- Keep a group of repositories in line with one set of rules.
- Support networks with no internet access.
- Check policies on each commit with Open Policy Agent, Gatekeeper or Kyverno.
- Spread model work over different kinds of GPU.
- Share lessons between teams, with no private code in them.
- Prove the most important code and the sandbox limits with formal methods.
- Add a VS Code extension.
