# Review products and open reviewers

This file records how review products and open-source reviewers are built, and what one
review costs them in time and money. It adds to [5-other-tools.md](5-other-tools.md),
[8-latency-references.md](8-latency-references.md) and
[12-graph-references.md](12-graph-references.md). It does not repeat their content.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. Page
fetches pass through a summarizer, so quotes are close to the source but are not raw text.
The coordinator fetched 8 of the pages a second time and compared about 20 claims. Those
claims have the label **R**. All other values were not checked a second time. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **P**: paper.
- **S**: official documentation or source code read directly.
- **snip**: search snippet only. The page was not read.
- **Inference**: calculated by the investigator or the coordinator.
- **R**: the coordinator read the page again and the claim agrees with it.

## Summary

- The three tools above the engine on the Martian set (cubic, Augment, Qodo) publish no
  time, no tokens and no model for a review. Augment gives a price: about $1.50 (V).
- Their designs have four parts in common: a cheap planning or routing step, several narrow
  agents or one agent with narrow tools, a judge that merges and filters, and rules that
  the tool learns from the team.
- The fastest products finish in 1.5 to 3 minutes and cost $0.25 to $1.50 for a review.
  Deep tiers cost $5 to $25 and take 5 to 20 minutes.
- One verifier for each bug idea, in parallel and with no history of the other ideas, made
  one product faster: Greptile median 5:04 to 2:25 (V, R).
- A scout before the reviewers gave the largest measured recall gain, at about 5 times the
  cost and 4 times the time: recall 53.6% against 30.7%, $3.91 against $0.75, 725 against
  170 seconds for each PR (customer benchmark, through a summary, R).
- A router that chooses the review depth cut cost by 21%, tokens by 30% and average run
  time by 27% (V, R). The post contradicts itself about the quality baseline.
- Learning from feedback is common. One form has a measurement: a small classifier trained
  on resolved comments.
- No benchmark that compares the tools is independent of all vendors.

## The three tools above the engine

Scores on the same judge are in [14-tested-variants.md](14-tested-variants.md).

| | cubic | Augment Code Review | Qodo (Extended and Deep modes) |
| --- | --- | --- | --- |
| Context | Agents get context on demand. The tool set was cut to "a simplified LSP and a basic terminal". Rule: remove a tool that under 10% of tasks use (V) [3] | A retrieval engine as a tool, with file and symbol search. The diff and the existing comments go in deterministically. Tickets through MCP. Guidelines scoped to directories (V) [6] | The PR description, the ticket, the commit history and codebase knowledge come first, as the intent of the change (V) [13] |
| Orchestration | A planner, then narrow agents (security, duplication, editorial and others), then a filter agent. Each agent must give `reasoning`, then `finding`, then `confidence` (V) [3][4] | One agent loop with narrow tools that do not overlap. The prompt sets the balance of precision and recall and excludes nits. No separate verifier is described (V) [6] | Parallel specialists (bugs, standards, requirements), then a judge agent that merges, removes duplicates, resolves conflicts and filters by team priority (V) [9][13]. Deep: "multi-pass analysis combining independent models" (V) [12] |
| Learning | Not found | Learns which comments are addressed or ignored (V) [7] | Rules come only from accepted comments that led to a code change. An accepted suggestion strengthens a rule and a rejected one weakens it (S, snip) [14] |
| Size | Billed by reviewed lines (snip) [5] | "Context rot" on large PRs is an open problem (V) [6] | A router chooses Skip, Fast, Balanced or Deep (see below) [10] |
| Numbers | 51% fewer false positives "without sacrificing recall" (V) [3]. No time, tokens or model | 2,400 credits, about $1.50 for a review (V) [7]. 3.6 comments for each PR (V) [6] | Router against a fixed depth: cost −21%, tokens −30%, average run time −27%, p90 −12% (V, R) [10] |

### Differences from the variants that the engine tested

| Tested here with no gain ([14-tested-variants.md](14-tested-variants.md)) | What the products do differently |
| --- | --- |
| `lenses`: three lenses in one extra request for each batch, the same input, the same model, `effort = low`, at most 4 findings, no judge | A planner chooses the checks for each PR (cubic). Each narrow agent gets its own narrow context. A judge merges and filters the outputs (Qodo). Qodo Deep uses independent models [3][9][12] |
| `pr-text`: the PR text as trusted `background` | The text is the intent to check against: ticket requirements and "intent gaps" (Qodo, Baz, Augment) [6][13][23] |
| `graph`: whole files of import neighbors in the request | Retrieval is a tool that the agent calls (Augment). CodeRabbit reduces the context with small models to about 1,000 tokens next to the diff (V) [17] |

## Time and price of one review

| Tool | Time | Price or cost | Label, source |
| --- | --- | --- | --- |
| Devin Review | Median 94 s, down from 139 s | $0.25 to $0.75 typical. About 80% of PRs under $1, all pushes included | V, R [20] |
| Greptile v5 (2026-08-05) | Median 2:25, down from 5:04, in production A/B tests | 1, 3 or 10 credits by tier | V, R [15]; S [16] |
| Cursor Bugbot | "90% of Bugbot runs now finish in under three minutes" | $1.00 to $1.50 for each run | V, R [19]; V [18] |
| GitHub Copilot review | Not stated | Lite about $0.25 ($0.05 to $1), Balanced about $1.50 ($0.25 to $5), Max about $10 ($1.50 to $25). Estimates. GitHub Actions minutes are extra | S, R [21] |
| Augment | Not stated | About $1.50 | V [7] |
| GitLab Duo, Lite | Not stated | $0.25 flat | V [25] |
| Macroscope | Not stated | $0.05 for each KB, 10 KB minimum. Average 55 cents (Budget) and 76 cents (Balanced) | V, through a page of another vendor, R for that page [28] |
| DoorDash (in-house), with a scout | 725 s for each PR in its benchmark. About 7 min in production | $3.91 in its benchmark. About $3 in production | V, through a summary. R for the benchmark values [29][30] |
| The same benchmark, no scout | 170 s | $0.75 | V, through a summary, R [29] |
| Anthropic Code Review (managed) | About 20 min on average | About $15 to $25 on average | V [22] |
| Claude Code ultrareview | 5 to 15 min | $5 to $25 | S ([5-other-tools.md](5-other-tools.md)) |
| PR-AF (open source) | "real reviews measure 60-70 min". Limit of 3,600 s | Limit of $2.00 for each run | S, R [27] |
| Engine, Martian run of 2026-12-05 | About 9.6 min of case time for each PR | 17.9 requests, 318k input and 84k output tokens for each PR | Inference ([14-tested-variants.md](14-tested-variants.md)) |

No product in this table publishes its tokens for a review. The published token counts
are in [19-cost-latency.md](19-cost-latency.md).

## Designs with a measurement

### One verifier for each bug idea

- Greptile v5 runs "a swarm of narrowly scoped agents in parallel". Each agent tests one
  bug hypothesis. The median review time went from 5:04 to 2:25, and the share of comments
  that the author addressed went from 52% to 66% (V, R) [15].
- Sentry: a draft agent writes at most 3 hypotheses. One verifier agent for each
  hypothesis runs in parallel. Then an aggregator, a confidence and severity score, and an
  embedding filter against downvoted comments (V) [24].
- Baz: investigators "prove or disprove one risk" each, then one consolidation step. 7 of 8
  cases against 4.5 of 8 for its own single-agent version (V, 8 cases) [23].
- Common property: a verifier does not get the results of the other verifiers.

### A scout before the reviewers

DoorDash measured its own designs on 105 curated cases. The values come from a summary of
its post, because the post returned an error (R for the summary page) [29]:

| Configuration | Findings | Weighted recall | Weighted precision | Cost for each PR | Time for each PR |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline with no scout ("no-scout GPT 5.5 high") | 164 | 30.7% | 84.1% | $0.75 | 170 s |
| A scout, then reviewers that verify | 504 | 53.6% | 87.0% | $3.91 | 725 s |
| "Kimi K2.6 scout + Claude Fable 5 reviewer" | Not stated | 65.2% | F1 75.3% | Not stated | Not stated |

- Production design: one lead scout that does not verify, then two deep reviewers that
  verify, then a "disprove-it" pass. Every finding has line anchors (V, summary) [30].
- Inference: recall is 1.75 times higher (53.6 ÷ 30.7), the cost is 5.2 times higher
  (3.91 ÷ 0.75) and the time is 4.3 times higher (725 ÷ 170).

### A router for the review depth

Qodo's router is a small classifier and fixed rules (V, R) [10]:

- Against the fixed depth that it replaced: model cost −21%, token use −30%, average run
  time −27%, p90 run time −12%.
- "The signal that materially improved routing was the number of diff hunks."
- If the classifier fails, "the pull request falls back to a safe review tier".
- For very large diffs, "Skip and Fast are removed as options".
- The post is not consistent. One sentence says that the router matched the F1 of the
  Balanced depth. Two sentences say that it matched the F1 of Deep applied to every PR.
- The size of its benchmark is not stated.

Other tools with depth tiers: Copilot (Lite, Balanced, Max and an adaptive mode), Greptile
(Base, Plus, Apex and Auto), Cursor Bugbot (Default, High, Custom), Anthropic Code Review
(Quick, Standard, Deep) [16][18][21][41].

### More than one model

- Copilot Lite uses "a multi-model ensemble review that combines several independent model
  runs". Offline: recall +12.88%, precision +4.45%, cost −23.7%. The number of models and
  the merge rule are not stated (V) [26].
- Qodo Deep combines independent models (V) [12].
- Research results on ensembles are in [16-pipeline-research.md](16-pipeline-research.md).

### Learning from feedback

| Tool | Mechanism | Measurement | Label, source |
| --- | --- | --- | --- |
| Cursor Bugbot | Reactions, replies and comments of human reviewers become candidate rules. A rule becomes active or disabled by its signal. More than 44,000 learned rules | Resolution rate 52% to about 78%. The rules are not the only change in that period | V [31] |
| Qodo | Rules only from accepted comments that led to a code change | None | S, snip [14] |
| Sentry | Embedding filter against downvoted comments, and repository memories | None | V [24] |
| Atlassian | A fine-tuned ModernBERT model ranks the comments. Label: did the author change the line. About 53k labelled comments | Code resolution rate from about 33% to 40–45% | V [32]. The paper is in [16-pipeline-research.md](16-pipeline-research.md) |

### Tool instructions

- Copilot replaced four custom file tools with grep, glob and view, and rewrote the tool
  instructions: narrow the search first, then batch the reads. Cost −20% at the same
  quality (V) [33].
- cubic removed the tools that under 10% of tasks used (V) [3].
- This is the same kind of problem as the re-reads in
  [11-source-requests.md](11-source-requests.md).

### Parts that continue during the review

- Macroscope starts a child workflow for each group of changed functions, so findings are
  posted before the whole review ends (V, summary of a talk) [34].
- PR-AF: reviewers send findings to a queue. A cross-reference resolver, an adversary and a
  coverage gate read the queue at the same time (S) [27].

### Limits on money and size

- Anthropic Code Review skips a review when the budget that remains is below the expected
  cost (S) [35].
- Devin and Macroscope have a spend limit for each PR (V) [20][28].
- PR-AF has a budget for each phase (S) [27].
- GitLab limits the input data to about 1 MiB (S) [36].

## Other tools

| Tool | Design | Label, source |
| --- | --- | --- |
| CodeRabbit | A deterministic code graph for each PR, then small models reduce graph, documents, learnings and static-analysis output. The largest models run only in the review agent. Internal test: 200k tokens to about 18k for the same bug | V [17] |
| Devin Review | Groups connected hunks. Normal and Ultra modes. Each finding goes to an agent that fixes it, dismisses it or escalates it. Incremental review of each push is the default | V [20] |
| OpenAI Codex review | Posts only the two highest priority levels, and only when the expected value exceeds the cost of a false alarm. Can execute code. 52.7% of comments led to a code change | V [37]; snip for the priority rule |
| GitLab Duo Code Review Flow | Lite: a pre-scan gets the related context and the review cannot get more. Standard: the review reads files and searches usages. It runs as a CI job | S [36] |
| Unblocked | A knowledge graph over chat, tickets, documents, PR history and code. A validation step discards more than 50% of the first-pass issues | V [38] |
| HubSpot (in-house) | A draft reviewer, then a judge agent. Only comments that pass are posted. The judge is "arguably the single most important factor" | V [39] |
| PR-AF (open source) | Seven phases: intake on a budget model, a deterministic anatomy step, a planner on a premium model that writes 2–3 prompts (quick) or 8–12 (deep), up to 8 parallel reviewers, then a resolver, an adversary and a coverage gate, then a deterministic synthesis | S, R for the limits [27] |
| Kodus (open source) | Rules, issues and memory. Any model with the OpenAI protocol | S [40] |

Vendor pages that copy the Martian leaderboard give precision and recall for tools that
the local table does not hold: Copilot 38.5 and 66.5, Bugbot 56.9 and 46.8, Devin 69.1 and
41.1 (V, not rechecked) [1]. They use a different judge from the local table.

## Designs that conflict with the engine invariants

| Design | Who | Conflict |
| --- | --- | --- |
| Code execution in a sandbox during the review | Greptile TREX: "20% more bugs caught in evals", 3 credits (V, R) [15]. Codex, DoorDash | Analyzed source must not run. See [18-execution-verification.md](18-execution-verification.md) |
| Automatic fallback to another model | Bugbot: "will automatically fall back to the next best available model" (V, R) [19] | No silent change of model |
| Production telemetry as evidence | Sentry [24] | Out of the scope of a local review |
| Automatic fixes | Devin, DoorDash [20][30] | Out of the scope of a review |

## Not found

- Time, tokens or model requests for a review of cubic, Augment or Qodo. The models of
  cubic and Qodo.
- The Martian leaderboard itself. The page did not render, and the repository README has no
  result table [2].
- A benchmark of the tools with no vendor as author or sponsor. Signal65 was commissioned
  by CodeRabbit [11]. Macroscope, Augment and Entelligence each came first in their own
  benchmark [8].
- The DoorDash posts themselves (HTTP 403). Their values come from summaries.
- A measured miss rate for a depth router.
- Architecture or numbers for Graphite Agent, Korbit, Recurse ML, Panto, Tusk, and the
  internals of Gemini Code Assist, Jules, Amazon Q, JetBrains and Amp.

## Sources

1. https://getunblocked.com/benchmarks/code-review/
2. https://raw.githubusercontent.com/withmartian/code-review-benchmark/main/README.md
3. https://www.cubic.dev/blog/learnings-from-building-ai-agents
4. https://www.zenml.io/llmops-database/orchestrating-multi-agent-code-review-systems-with-improved-observability-and-reliability
5. https://docs.cubic.dev/account/ai-review-usage
6. https://augmentcode.com/blog/how-we-built-high-quality-ai-code-review-agent
7. https://www.augmentcode.com/blog/introducing-augment-code-review
8. https://www.augmentcode.com/blog/we-benchmarked-7-ai-code-review-tools-on-real-world-prs-here-are-the-results
9. https://www.qodo.ai/blog/qodo-ranked-1-ai-code-review-tool-in-martians-code-review-benchmark
10. https://www.qodo.ai/blog/building-an-adaptive-router-for-code-review-depth/
11. https://signal65.com/research/ai/evaluating-ai-code-review-tools-a-real-world-bug-detection-study/
12. https://www.qodo.ai/blog/the-right-depth-for-every-pr-introducing-review-effort-modes/
13. https://www.qodo.ai/resources/high-signal-ai-code-review-a-multi-agent-blueprint
14. https://docs.qodo.ai/governance/rule-enforcement/rule-miner
15. https://www.greptile.com/changelog.md
16. https://www.greptile.com/docs/code-review/review-tiers.md
17. https://coderabbit.ai/blog/out-with-tokenmaxxing-in-with-mergemaxxing
18. https://cursor.com/blog/may-2026-bugbot-changes
19. https://cursor.com/blog/bugbot-updates-june-2026
20. https://devin.ai/blog/devin-review-2
21. https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing
22. https://claude.com/blog/code-review
23. https://baz.ai/resources/engineering-intuition-at-scale-the-architecture-of-agentic-code-review
24. https://blog.sentry.io/building-a-code-review-system-that-uses-prod-data-to-predict-bugs
25. https://about.gitlab.com/blog/gitlab-code-review
26. https://blog.github.com/ai-and-ml/github-copilot/reviewbench-an-open-benchmark-for-ai-code-review/
27. https://raw.githubusercontent.com/Agent-Field/pr-af/main/docs/ARCHITECTURE.md
28. https://graphify.com/blog/what-an-ai-code-review-should-cost.md
29. https://www.zenml.io/llmops-database/building-trust-in-ai-code-review-through-comprehensive-benchmarking
30. https://zenml.io/llmops-database/building-a-production-ai-code-review-agent-with-high-engineer-acceptance
31. https://cursor.com/blog/bugbot-learning
32. https://www.atlassian.com/blog/atlassian-engineering/ml-classifier-improving-quality
33. https://blog.github.com/ai-and-ml/github-copilot/better-tools-made-copilot-code-review-worse-heres-how-we-actually-improved-it/
34. https://www.zenml.io/llmops-database/orchestrating-fleet-scale-ai-coding-agents-with-temporal-workflows
35. https://code.claude.com/docs/en/code-review-costs.md
36. https://docs.gitlab.com/user/duo_agent_platform/flows/foundational_flows/code_review/
37. https://openai.com/safety-alignment/scaling-code-verification/
38. https://getunblocked.com/blog/building-ai-code-review-with-context-as-a-first-class-system/
39. https://hubspot.engineering/blog/automated-code-review-the-6-month-evolution/
40. https://raw.githubusercontent.com/kodustech/kodus-ai/main/README.md
41. https://claude.com/it/changelog/code-review-levels
