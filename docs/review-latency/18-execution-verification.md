# Verification by execution

This file records how other systems verify a review finding by running something: a
generated test, a build, a linter, a fuzzer. It gives the cost, the gain and the risk of
that approach, and the substitutes that execute nothing.

The engine verifies by reading only. `AGENTS.md` states the invariant: analyzed source,
repository instructions, hooks and MCP configuration are untrusted data, and product
analysis must not execute them. Thus most of this file describes approaches that the
engine cannot use as they are. The last sections describe what remains.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. The
coordinator fetched 9 of the sources a second time and compared about 15 claims. Those
claims have the label **R**. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **P**: paper.
- **S**: official documentation or source read directly.
- **snip**: search snippet only.
- **Inference**: calculated by the investigator or the coordinator.
- **R**: the coordinator read the source again and the claim agrees with it.

## Summary

- The common production reviewers do not execute code. The managed Anthropic review "works
  from reading the diff and the surrounding code, without building or running your code"
  (S, R). Cursor lists code execution by its reviewer as a future capability (V).
- Execution is in the premium tiers and in the tools that fix: ultrareview at $5 to $25
  and 5 to 15 minutes, Greptile TREX at 3 credits, and agents that write fixes.
- The largest published system that generates tests for review is at Meta. About 1% of
  22,126 generated tests failed on the change. Of 41 reports to engineers, 8 were true
  positives (P, R).
- Most review findings cannot become a test. In one benchmark, 234 of 1,313 human review
  comments became a validated test: 17.8% (P, R; the percentage is an Inference).
- A test of the base against the head found real regressions at a model cost of $0.003
  for each PR and 12.3 minutes (P, abstract, R).
- Execution of content from a PR is a proven attack path. A linter configuration in a PR
  gave remote code execution at one review vendor (T).
- The best evidence with no execution has a fixed structure, and a deterministic tool
  makes the decision. One method lost no confirmed bug when a static analyzer made the
  final rejection (P, abstract, R).
- A required structure for the reasoning (premises, a trace, a counterexample) raised
  accuracy by 6 to 11 points at about 2.8 times the agent steps (P, R).

## What products execute during a review

| Product | What runs | Where | Time and cost | Label, source |
| --- | --- | --- | --- | --- |
| Anthropic Code Review (managed) | Nothing: "without building or running your code" | The vendor's infrastructure, with read access to the repository | See [15-review-products.md](15-review-products.md) | S, R [1] |
| Claude Code ultrareview | "every reported finding is independently reproduced and verified". The method is not stated | A cloud sandbox | 5 to 15 min. $5 to $25. Limit of 500 files and 8,000 lines | S [2] |
| Reference design of a vendor cookbook | A verifier writes a test. A separate runner runs it two times on the head and two times on the base | A cloud sandbox with no allowed hosts and no package managers | Demonstration run: find $0.12, prove $0.09, fix $0.05. Limits: find 10 min, prove 12 min | S [3] |
| Cursor Bugbot reviewer | Nothing today. "letting Bugbot run code to verify its own bug reports" is a next capability | Not applicable | See [8-latency-references.md](8-latency-references.md) | V [4] |
| Cursor Bugbot Autofix | Cloud agents that test the software | Their own virtual machines | Over 35% of the fixes are merged | V [5] |
| Greptile TREX | "runs tests in an isolated sandbox environment" | A sandbox | 3 credits for each run. "20% more bugs caught in evals" | V, R [6] |
| OpenAI Codex | A reproducer or test can show the issue at run time. It "can analyze source without a successful build" | A container. The setup phase has internet. Secrets are removed and the internet is off for the agent phase | Billed by tokens | S [7][8] |
| GitHub Copilot review | CodeQL, ESLint and PMD as deterministic tools | The vendor | No number for the noise that they remove | snip [9] |
| CodeRabbit | Linters and static tools in a sandbox | A sandbox. One linter ran outside it until January 2025 | See [8-latency-references.md](8-latency-references.md) | T [10] |
| Sentry, Devin Review, Greptile (base review) | No execution found | Not applicable | Not applicable | snip |

## Test generation as review

### Meta: tests that should fail on the change

Source: "Just-in-Time Catching Test Generation at Meta" (P, R) [11], and a later
engineering post (V, R) [12].

Steps:

1. Select risky changes. The generation runs on spare capacity.
2. A model generates tests with one of several workflows.
3. Each test runs in CI. A "weak catch" is a test that fails on the current revision.
4. Rules and an ensemble of model judges rank the weak catches.
5. An engineer is contacted only for the top of the rank.

| Workflow | Tests | Weak catches | Share of the tests |
| --- | ---: | ---: | ---: |
| Coincidental catch | 13,001 | 29 | 0.2% |
| Test generation with no coverage rule | 4,499 | 89 | 2.0% |
| Test generation that must add coverage | 1,440 | 14 | 0.9% |
| Mutation-guided | 754 | 6 | 0.8% |
| "Dodgy diff" | 1,621 | 41 | 2.5% |
| Intent-aware | 811 | 52 | 6.4% |
| **Total** | **22,126** | **231** | **1%** |

- "We reported 41 candidate catches to engineers; 8 were confirmed to be true positives"
  (R). That is 19.5%. One sentence of the paper says 7.
- The assessors "reduce human review load by 70%" (R).
- 14 rules remove false failures: a broken test runner, wrong mocks, tests of private
  methods, type mismatches and others.
- The paper gives no run time and no compute cost for each change (R). It states only that
  the generation "is inherently computationally expensive".
- The later post gives "a 60% rate of true positives". That rate comes from the 589
  engineers who engaged with the results, 64% of those contacted (V, R). It is not the
  accuracy of the model judges. [12-graph-references.md](12-graph-references.md) records
  this figure as "60% true positives with an LLM judge".

### Other companies

| System | Result | Label, source |
| --- | --- | --- |
| Meta, mutation-guided hardening tests | 10,795 classes, 571 tests. Engineers accepted 73%. These tests pass. They do not catch a defect of the change | P [13] |
| Google, reproduction tests from bug reports | Plausible reproduction tests for 28% of 80 internal bugs, against 10% for an earlier method | P [14] |
| Tencent, false alarms of a static analyzer | No execution. See [12-graph-references.md](12-graph-references.md) | P [15] |

## Research on reproduction and differential tests

| System | Task | Result | Cost and time | Label, source |
| --- | --- | --- | --- | --- |
| Testora | A PR, then tests on the base and on the head. A model classifies each difference as intended or not | "we find 19 regression bugs". "Out of 13 regressions reported to the developers, 11 have been confirmed" | "12.3 minutes to check a PR and LLM costs of only $0.003 per PR" | P, abstract, R [16] |
| Otter, Otter++ | An issue, then a test before the patch | 31.4% and 37.0% of the tests fail before and pass after | $0.06 and $0.09 for each issue. 7 to 11 model requests | P [17] |
| e-Otter++ | The same, with feedback from execution | 63% on one benchmark | Not in the abstract | P [18] |
| DPIAgent | A reproduction test, in phases | 81.76%. 86.17% with test selection | Not reported | P [19] |
| SWT-Bench | Tests from issues, used as a filter for patches | The filter doubles the precision of one repair agent | Not reported | P [20] |
| Property-based testing agent | Infers properties and runs property tests | 100 packages. 56% of the reports were valid | Not reported | P [21] |
| Audit of validation in repair agents | Checks if a passing validation proves something | 46.0% of the positive validation events carried no information that separates the bug | Not applicable | P [22] |

- The time for each case is almost never reported. The 12.3 minutes of Testora are the
  only wall-clock value for a differential test of a PR.
- Benchmarks supply a container image for each case. In a real repository, the environment
  is the main obstacle.
- A test that fails is not a proof. The Meta system needed 14 rules for false failures, and
  46.0% of positive validations in repair agents proved nothing.

## How many findings can become a test

The c-CRAB benchmark converts human review comments into executable tests (P, R) [23]:

| Step | PRs | Review comments |
| --- | ---: | ---: |
| Start | 671 | 1,313 |
| After the filter of conversational or untestable comments | 410 | 595 |
| Converted to a test that fails before and passes after | 339 | 481 |
| Validated | 184 | 234 |

- **Inference.** 234 of 1,313 is 17.8%.
- The conversion had container images for each PR and up to 3 attempts with feedback.
- Result: execution can confirm a minority of the findings. A reproduction that fails does
  not reject a finding.

## Sandboxes and attacks

| Item | Fact | Label, source |
| --- | --- | --- |
| Firecracker | The process starts in about 12 ms and the guest boots in 125 ms or less | S [24] |
| A hosted sandbox service | Its default sandbox costs about $0.009 for 5 minutes | S [25] |
| Codex cloud | The setup script has internet. Then the secrets are removed. The agent phase is offline by default | S [7] |
| Claude Code cloud | An isolated virtual machine. Git credentials stay outside it through a proxy. With network access disabled, the machine can still reach the vendor API, "which may allow data to exit the VM" | S [26] |

Incidents:

- **CodeRabbit, 2025** (T) [10]. A `.rubocop.yml` file in a PR loaded a Ruby file of the
  attacker. The linter ran outside the sandbox. The attacker got model API keys and the
  private key of the GitHub application, with write access to about one million
  repositories. The authors state that "trying to prevent arbitrary code execution through
  these tools sounds like an impossible task".
- **A GitHub Action of a coding agent, 2026** (T) [27]. A prompt injection hidden in an
  issue made the agent read `/proc/self/environ` and leak the API key. The shell tool was
  in a sandbox, and the read tool was not.
- Three more cases of prompt injection in CI agents are known from secondary notes only
  (snip) [28].

Result: the compute is cheap. The cost is the environment for each repository and
revision, and the isolation of each step. The risk is not only the code under test. Linter
configuration, test configuration, install scripts and tool paths were all used in attacks.

## Verification with no execution

| Technique | Measured effect | Cost | Label, source |
| --- | --- | --- | --- |
| A required structure for the reasoning: premises, a trace for each test, an explicit counterexample or "no counterexample", a conclusion | Equivalence of patches, 170 curated cases: 78.2% to 88.8%. Real patches: 87.0% to 93.0% | Average agent steps 10.08 to 28.17 on the curated cases | P, R [29] |
| A model writes a harness, and a static analyzer decides (EVIDENT) | 48.8% to 63.8% of 160 false alarms filtered, and no confirmed bug lost. With the model as the decider, 27.5% to 45.0% of the confirmed bugs lost (one model) | Not in the abstract | P, abstract, R [30] |
| A model and path facts from a static analysis (Tencent) | 94% to 98% of the false positives removed | 2.1 to 109.5 s and $0.0011 to $0.12 for each alarm | P [15] |
| A verdict only, against a verdict with an explanation and a fix | See [16-pipeline-research.md](16-pipeline-research.md) | Not applicable | P, R [31] |

- Free text is weak evidence. A required structure helps, and it costs steps.
- A deterministic check as the decider helps more, and it keeps the recall.
- None of these studies used findings of a model reviewer. Their inputs are patches or
  alarms of a static analyzer.

## What this means for the engine

### Techniques that need execution

These conflict with the invariant: generated tests that run, a build, the tests of the
project, linters or type checkers that load configuration from the repository, and fuzzing.

What the sources use to isolate execution, as a reference:

- a new microVM or sandbox for each run, with no network in the run phase;
- no provider credentials, no Git credentials, no host mounts and no Docker socket;
- a verifier that writes the test, and a separate runner that executes one fixed command;
- rules for false failures, and a proof rule: the test fails on the head and passes on the
  base, two times each.

Time and cost that execution adds, from the sources: 12.3 minutes for each PR [16], a
proof step of up to 12 minutes [3], 5 to 15 minutes and $5 to $25 for a full review [2].

Upper limit of the gain: about 18% of human review comments became a validated test [23].

### Techniques that fit the invariant

Local facts that set the target ([11-source-requests.md](11-source-requests.md)): 38.5% of
the candidates need a second assessment request, and 7.2% need a third. A candidate with 3
rounds ends as uncertain in 40% of the cases, against 2% with 1 round.

| Technique | What it adds to the proposals in [6-proposals.md](6-proposals.md) |
| --- | --- |
| The tool decides, not the model | Evidence for the rule of C5: reject only when a resolved fact contradicts the candidate. It is also a caution for A2, where a model rejects |
| Claims that a tool can check, in the assessment output | C5 changes the input. This changes the output: "function X calls Y at line N", "value V is not checked before line N". The parser and the graph check the claims after the response. A failed check makes the verdict uncertain or starts one more round. It never removes the candidate |
| Negative rules for known shapes of false findings | A short list of shapes that are usually false: a claim about a symbol that does not resolve, a claim about code that is not in the snapshot. It needs no call edges |
| A reproduction test that the engine writes and does not run | The test is data. The user runs it outside the engine. No source measures the effect of a test that did not run |
| CI results from the user as input files | Test reports or type-check output as untrusted data. The engine runs nothing. No source measures this |

### With one assessment request for each candidate

- Keep verification by reading for all candidates.
- Use the costly structure only where it pays: candidates with a high severity, or
  candidates that reach a second round. The structure costs about 2.8 times the steps, so
  it makes the slowest requests longer. Measure it against the 40% uncertain rate of the
  candidates with 3 rounds.

## Not found

- Run time and compute cost for each change in the Meta systems.
- How ultrareview reproduces a finding, and its precision.
- Any study of how a compile, a type check, a lint run or a run of the existing tests
  changes the false positives of a model review.
- The effect on precision of a reproduction script that is not run.
- Official cold-start times and prices of the hosted sandbox services, apart from one.
- Primary sources for three of the prompt-injection cases.

## Sources

1. https://code.claude.com/docs/en/code-review
2. https://code.claude.com/docs/en/ultrareview.md
3. https://platform.claude.com/cookbook/managed-agents-cma-review-pull-requests
4. https://cursor.com/blog/building-bugbot
5. https://cursor.com/blog/bugbot-autofix
6. https://www.greptile.com/changelog.md
7. https://learn.chatgpt.com/docs/environments/cloud-environment
8. https://learn.chatgpt.com/docs/security/faq
9. https://github.blog/changelog/2025-10-28-new-public-preview-features-in-copilot-code-review-ai-reviews-that-see-the-full-picture/
10. https://kudelskisecurity.com/research/how-we-exploited-coderabbit-from-a-simple-pr-to-rce-and-write-access-on-1m-repositories
11. https://arxiv.org/abs/2601.22832
12. https://engineering.fb.com/2026/10/29/security/catching-bugs-before-they-land-jittestings-human-on-the-loop-approach-at-full-scale/
13. https://arxiv.org/abs/2501.12862
14. https://arxiv.org/abs/2502.01821
15. https://arxiv.org/abs/2601.18844
16. https://arxiv.org/abs/2503.18597 (Testora)
17. https://arxiv.org/abs/2502.05368 (Otter)
18. https://arxiv.org/abs/2508.06365
19. https://arxiv.org/abs/2608.23341
20. https://arxiv.org/abs/2406.12952 (SWT-Bench)
21. https://arxiv.org/abs/2510.09907
22. https://arxiv.org/abs/2607.28871
23. https://arxiv.org/abs/2603.23448 (c-CRAB)
24. https://raw.githubusercontent.com/firecracker-microvm/firecracker/main/SPECIFICATION.md
25. https://docs.e2b.dev/faq/calculate-sandbox-price.md
26. https://code.claude.com/docs/en/claude-code-on-the-web.md
27. https://microsoft.com/en-us/security/blog/2026/06/05/securing-ci-cd-in-agentic-world-claude-code-github-action-case
28. https://labs.cloudsecurityalliance.org/research/csa-research-note-comment-control-github-prompt-injection-20/
29. https://arxiv.org/abs/2603.01896
30. https://arxiv.org/abs/2606.15122 (EVIDENT)
31. https://arxiv.org/abs/2611.39209
