# Research on review pipelines

This file records published measurements of how a review pipeline finds and verifies
defects: more passes, more agents, more models, verifier designs, effort levels, and the
pipelines of companies. It adds to [5-other-tools.md](5-other-tools.md) and
[12-graph-references.md](12-graph-references.md) and does not repeat their content.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. Papers
were read as arXiv HTML, in full or as the first 100,000 characters. The coordinator
fetched 9 of the sources a second time and compared about 20 claims. Those claims have the
label **R**. The fetch tool returns the first part of a long page as text and the rest as
a summary, so some **R** values agree with a summary of a table, not with the table text.
Labels:

- **P**: paper (arXiv or peer-reviewed).
- **V**: vendor claim.
- **S**: blog or documentation of the company that runs the system, read directly.
- **snip**: abstract or search snippet only.
- **Inference**: calculated by the investigator or the coordinator.
- **R**: the coordinator read the source again and the claim agrees with it.

## Summary

- More passes give small recall gains at a high price. In the one controlled study with
  cost and time, 3 runs gave +2.4 recall points at 3.4 times the cost, and 5 runs gave +4.7
  points at 5.4 times the cost (P, R).
- Different models in the ensemble did not help there: +1.2 points against +2.4 for 3 runs
  of the same model (P, R).
- A union of findings with no filter adds mostly false positives: 12 more true positives
  for 158 more false positives in one vendor experiment (V, R).
- A sequential "find what you missed" loop raises recall and lowers the signal: recall
  27.0% to 32.8%, signal-to-noise 5.11 to 1.95 (P, R). The second pass of this engine
  raised recall and precision ([../second-pass.md](../second-pass.md)).
- A prompt change gave more than more calls: +4.2 to +5.6 recall points on 3 of 4 models
  (P, R).
- Verifiers reject true defects. The size of the effect of an explanation in the verdict
  is disputed: 26.2% to 73.2% false rejection in one study, 10.6% to 16.0% in its
  replication (P, R).
- Verifier effort: low is much worse than medium. High was not shown better than medium,
  at 20% more cost (P, R).
- A trained classifier filtered better than a model judge at one company (P, R).
- No study of code review compares one judge request for many findings with one request
  for each finding.
- Most published gains are smaller than the noise of the local benchmark
  ([14-tested-variants.md](14-tested-variants.md)).

## Discovery: more passes, more agents, more models

| Study | Variant | Quality | Cost and time | Limits |
| --- | --- | --- | --- | --- |
| CRBugBench [1] (P, R) | One agent run, one model (gpt-5.6-sol) | Recall@5 65.6 | $1.50, 3.7 min for each task | 500 tasks for each track. One model in this ablation |
| | Self-refine: a run, then a critique and a revision in sequence | 67.1 (+1.4) | $3.10, 9.1 min | |
| | Ensemble of 3 runs, the same model | 68.0 (+2.4) | $5.14, 14.9 min | The time grew 4 times, so the runs were not fully parallel or the merge was slow. The paper does not say |
| | Ensemble of 5 runs, the same model | 70.4 (+4.7) | $8.07, 21.8 min | |
| | Ensemble of 3 runs, different models | 66.8 (+1.2) | $5.57, 15.9 min | |
| | Sub-agents | 61.9 (−3.7) on the comment track. +6.0 on the fix track | $5.24, 9.7 min | The sign differs by track |
| SWR-Bench [2] (P) | n drafts in parallel, then one aggregation request | n = 10: F1 21.91% (+43.67%), recall +118.83%, with a small model. "Diminishing returns beyond n=5" | Drafts: 38.75 s for each PR. Aggregation: 4.67, 8.76, 12.80 and 24.35 s for n = 1, 3, 5 and 10 | 500 PRs. No precision for each n. No token counts |
| Kodus, 20 experiments [3] (V, R) | "Heavy": the finder runs several times and the candidates are merged | 72 to 84 true positives of 136 known bugs. False positives 170 to 328 | Not given | 5 repositories. The vendor did not make it the default |
| Kodus model benchmark [4] (V) | A generalist and 9 parallel specialist agents, then verification and deduplication | Recall +8.6 points on average over 14 models. Precision about −10 points | 2.5 times the cost for each PR | 30 PRs, 236 bugs, the vendor's harness |
| CR-Bench [5] (P, R) | One request against a loop "prompted to discover missed bugs" | Recall 27.01% to 32.76%. Precision 3.56% to 5.10%. Usefulness 83.63% to 66.10%. Signal-to-noise 5.11 to 1.95 | Not reported | 174 verified cases. The judge is a model |
| Copilot [6] (V) | Several independent model runs, merged, against one reviewer | Online: recall +13.6%, addressed rate +8.0% | Cost for each review −8.0% online | The number of models, the merge rule and the sample are not stated |
| Small against large model [7] (P) | Union of a small model with one other model | F1 0.365 alone. 0.304 to 0.333 for every union | $0.003 against $0.010 for each review | 150 samples |
| c-CRAB [8] (P, R) | Union of 4 tools | Best tool 32.1%. Union 41.5% (97 of 234 tests) | Not reported | 184 PRs |
| SecPRBench [9] (P) | Union of 8 agents | Best agent 78.1%. Union 91.3% | See the model table | 265 tasks. Recall only |
| Kuaishou [10] (P) | 3 reviewers, then a meta-reviewer that drops a comment that only one reviewer gave | Key bug inclusion 25.93 to 31.11 | Not reported | About 45 cases |

Inference from the Kodus experiment: the added findings are 12 true positives and 158
false positives, so 7% of them are real (12 ÷ 170). The precision of the pool goes from
29.8% (72 ÷ 242) to 20.4% (84 ÷ 412).

Inference from SWR-Bench: with parallel drafts, 5 drafts take 51.6 s (38.75 + 12.80) and
10 drafts take 63.1 s (38.75 + 24.35), against 38.75 s for one draft. That is 1.3 and 1.6
times the time of one pass. The tokens grow about n times.

Results:

- The union of many runs or many tools finds more. The union is useful only with a filter
  after it, and the filter is a verifier with its own recall loss.
- Recall-only benchmarks (c-CRAB, SecPRBench) show the gain of a union and not its cost in
  false positives.

### A prompt change in place of more requests

- CRBugBench: a "comprehensive" prompt, which asks the agent to explore callers and
  dependents, gave +5.5, +5.6 and +4.2 recall points on three models and +0.3 on the
  strongest model. The paper states a similar cost for one of them (P, R) [1].
- The paper's average for all multi-agent variants is "+2.8%" at "3.68x" the cost (P) [1].
- Local result of the same kind: the low-severity scope is a prompt change, and it is the
  only variant outside the noise in its section
  ([14-tested-variants.md](14-tested-variants.md)).
- Two prompts that tell the model to examine every hunk failed: the local `hunks` arm, and
  a vendor experiment where the result went from 36% to 31% (V) [3].

## Verification

| Study | Design | Result | Cost | Limits |
| --- | --- | --- | --- | --- |
| "Are LLMs reliable code reviewers?" [11] (P, R) | The model judges if a short program meets its requirement. Three prompts: verdict only, verdict with explanation, verdict with explanation and fix | False rejection, one benchmark: GPT-4o 26.2%, 58.5%, 73.2%. Claude 4.5 Sonnet 26.2%, 34.1%, 36.0% | Not reported | Small Python functions. A second table of the paper gives 70.7% and 46.0% for the full prompt, and the paper does not reconcile the two |
| Replication [12] (P, R) | The same three prompts, six small models of six vendors, 1,036 audited programs | False rejection, audited labels, pooled: 10.6% (verdict only) against 16.0% (full). With adjudicated labels: 3.7% against 5.9% | Not reported | The adjudicated values come from a sensitivity analysis after the fact |
| "More Effort or a Different Model?" [13] (P, R) | An agent reviewer accepts or rejects a patch. 3 effort levels and 3 models of one family, and 11 settings of a second tool. 1,800 reviews of 90 patches | Opus 5.5, wrong patches accepted: 67% (low), 45% (medium), 41% (high). Correct patches rejected: 8%, 8%, 5% | $0.044, $0.095 and $0.120 for each review. "Medium cost 20% less than high" | One repository. Only the part on the strongest model was registered before the study |
| | The same reviewer again on 20 patches | No verdict changed | | |
| | Majority vote of the 11 settings | Wrong patches accepted 33%. Correct patches rejected 18% | | |
| Kodus [3] (V, R) | Verifier policy: "Uncertainty alone was no longer enough" to discard | "roughly doubled delivered recall in the relevant comparison" | Not given | The counts are not given |
| Atlassian RovoDev [14] (P, R) | A small-model true/false judge of factual correctness, then a fine-tuned ModernBERT classifier of actionability | The judge "has a minimal impact". The classifier adds 20 points (location only) and 15 points (location and meaning) | The judge is called expensive. No numbers | The ablation is a figure. The classifier was trained on 5 months and more than 50,000 comments |
| HalluJudge [15] (P) | One judge request for each comment: the diff and the comment, a grounding scale of 0 to 4 | Precision, recall and F1 0.83, 0.81 and 0.82 with a direct prompt. 0.85 with a tree of thoughts | About $0.004 to $0.009 for each comment. 2,784 to 3,315 input tokens and 81 to 89 output tokens | 143 labelled comments. Not in production |
| Beko study [16] (P) | Model judges against the developers' fixed or not-fixed labels | Agreement 0.44 to 0.62. Correlation about 0 | Not reported | One company and one bot. The authors: use scores "for triage, not decision-making" |
| Uber uReview [17] (S, R) | A second prompt gives each comment a confidence. Thresholds for each assistant, language and category | 75% of comments marked useful. 65% addressed in the same change | Not published | The best pairing offline used a generator and a grader of different vendors |
| HubSpot [18] (S) | A review agent, then a judge agent (succinct, accurate, actionable) | Positive reactions over 80% | Not published | "Despite extensive prompt tuning, we couldn't reliably eliminate low-value feedback" |

Results:

- **Over-rejection is real and its cause is not settled.** The original study measures a
  large effect of the explanation and the fix in the output. The replication with audited
  labels measures a small one: +5.4 points, or +2.2 points with adjudicated labels (P, R)
  [12]. Local data shows the same direction: golden defects next to a rejected or uncertain
  candidate went from 3 to 13 and 15 with the second pass
  ([14-tested-variants.md](14-tested-variants.md)).
- **Effort.** Medium is the lowest level with an acceptable miss rate in that study. The
  paper states that "high was not shown better than medium, and max caught no more than
  high" (P, R) [13].
- **The same verifier again adds nothing.** No verdict changed in 20 repeated reviews [13].
- **A judge of another kind.** A classifier trained on outcomes filtered better than a
  model judge [14]. It needs labelled outcomes.

### One judge request for many findings

- No study of code review compares it with one request for each finding.
- General evidence (abstracts only): accuracy of a batched prompt is "significantly
  correlated with the positions and order of the batched data". A batched prompt does worse
  than single prompts unless votes over several orders are added. With votes, one
  classification task kept its accuracy (90.6% to 90.9%) with 27.4% of the tokens (P, snip)
  [19]. A second study: models can do several problems in one prompt, with conditions where
  this fails (P, snip) [20].
- Tools that use one judge pass (Cloudflare, Qodo, CodeRabbit) publish no recall loss for
  it.

### Judges of benchmarks

- A judge that decides "did the review hit this known defect" agrees with humans better
  than a judge that gives a score: weighted agreement 0.67 to 0.73 against 0.55 to 0.60
  (P) [21].
- CRBugBench reports agreement of 0.89 between humans and its panel of three judges (P) [1].

## Models and effort

| Study | Comparison | Quality | Cost and time for each task |
| --- | --- | --- | --- |
| CRBugBench [1] (P, R) | 10 models in one agent harness, comment track, recall@5 | opus-5 79.6, sonnet-5 64.7, gpt-5.6-luna 63.9, haiku-4.5 43.0 | In the same order: $2.55 and 8.6 min, $1.18 and 9.1 min, $0.51 and 3.1 min, $0.21 and 2.2 min |
| | Effort, one model (gpt-5.6-luna), low to max | "from 36% to 57%" | "at 23.22x cost" |
| | Harness | One harness started 9.0 sub-agents for each run against 0 for the other, with a "sharp increase in cost". The harness with 0 scored higher | |
| SecPRBench [9] (P) | 8 agents, direct review | Grok 4.6 78.1%, GPT-6 Sol 76.2%, Opus 5.5 74.0%, Sonnet 5 59.2%, GPT-6 Luna 55.5% | In the same order: $3.20 and 12.6 min, $0.60 and 3.3 min, $0.44 and 1.4 min, $0.83 and 5.5 min, $0.02 and 2.7 min. Output tokens for each task: 7.2k for Opus 5.5 against 72.6k for an open model of similar recall |
| Kodus benchmark [4] (V) | 14 models | Recall 4.7% to 53.8%. Precision 48.5% to 92.8% | $0.023 to $2.116 for each PR |
| Small against large [7] (P) | Haiku against Sonnet | The small model had F1 0.365 against 0.343 | 3.2 times cheaper |

- Models with a similar recall differ by 9 times in time (1.4 against 12.6 minutes) and by
  10 times in output tokens [9]. Request time follows the output tokens
  ([7-saved-runs.md](7-saved-runs.md)), so the model can change the time more than the
  shape of the pipeline.
- More vendor benchmarks of models and effort are in
  [19-cost-latency.md](19-cost-latency.md).

## Benchmarks that report cost and time

| Benchmark | Task and size | Cost or time for each task | Known limits |
| --- | --- | --- | --- |
| CRBugBench [1] | Find a known bug. 1,000 public tasks (500 for each track) and 800 industry tasks, 5 languages (R) | Dollars and minutes | Recall only. The replication package is not public |
| SecPRBench [9] | 265 vulnerable PRs and their fixed twins | Dollars, minutes and output tokens | No precision |
| SWR-Bench [2] | 1,000 PRs | Dollars and seconds | Python. A model judge |
| CR-Bench [5][22] | 174 verified cases, one defect each | "We do not report cost or latency" | Python. Model labels |
| c-CRAB [8] | 184 PRs, 234 executable tests | None | It depends on the agent that applies the review |
| MCR-Bench [21] | 2,269 tasks with several review rounds | None | |
| ContextCRBench [23] | 1,080 evaluated entries | None | Older models |

Only three benchmarks publish cost and time for each case.

## Pipelines of companies

| Company | Pipeline | Numbers | What was removed or did not work |
| --- | --- | --- | --- |
| Uber uReview [17] (S, R) | File filter, then three assistants (standard, best practices, security), then a grader with a confidence score, then a semantic similarity filter that merges overlapping suggestions, then suppression of categories "with historically low developer value" | "within a median of 4 minutes" in CI. 65% addressed. 75% marked useful | One request for everything ("hallucinations and duplicates"). Nits, minor logging, low-impact performance and style are suppressed |
| Atlassian RovoDev [14] (P, R) | Context, one zero-shot generation, the factual judge, the actionability classifier | 54,000+ comments. Resolution rate 38.70% against 44.45% for humans. PR cycle time −31% | The model judge had a minimal impact. More context gave a small gain |
| Meta RADAR [24] (P, abstract) | Classify the diff, gates, static heuristics, a risk score, the model review, deterministic validation | 535K diffs. Review wall time −35% | The model stage is not described |
| HubSpot [18] (S) | A review agent, then a judge agent | Time to first review −90%. No absolute values | A container for each review was slow and costly. Prompt tuning alone |
| Ericsson [25] (P) | The enclosing method of each changed line, one request for each method, a local open model | About 6 s for each snippet. 4 of 9 developers saved time | Simple prompts. Verbose output |
| Google [26] (S, 2023) | A fine-tuned model with a confidence threshold | 52% of comments addressed offline at a 50% precision target | Filters for repeated "not helpful" patterns |

Common parts: more than one generator, a grader or judge with a confidence score, a merge
of similar comments, and suppression of categories that developers do not act on.

## Failure modes with numbers

| Failure | Number | Source |
| --- | --- | --- |
| A verifier rejects true defects | See the verification table. In the Kuaishou pipeline the validator lowered key bug inclusion from 31.1% to 20.0% | [10][11][12] |
| More passes add noise | Signal-to-noise 5.11 to 1.95. False positives 170 to 328 | [5] R, [3] R |
| Context that grows over rounds | F1 of one small model 0.65 at round 2 and 0.29 at round 10. A larger model stayed at 0.60 | (P) [21] |
| Large diffs | Odds ratio 0.591 for each standard step of diff size. A small model: F1 0.657 to 0.800 on small diffs and 0.043 to 0.070 above 50 lines | (P) [1][7] |
| The right file, the wrong mechanism | In 68% of the misses a finding is in a root-cause file but gives a mechanism that is not the defect | (P) [9] |
| A hard limit on the number of findings | The 5 best comments only: key bug inclusion 37.0% to 25.9% | (P) [10] |
| A rank is useful | "89% of findings ever found is found in top-3 items" | (P, R) [1] |

The growth of context over rounds is the published case that is nearest to the serial
assessment chain of [3-assessment.md](3-assessment.md). The task is different, so it is an
analogy and not a proof.

## Published gains on the scale of the local benchmark

**Inference.** The `dev` set has 126 golden TPs and a noise of 3 to 9 between runs. One
recall point is 1.26 golden TPs.

| Published result | Recall points | Golden TPs on `dev` | Visible with two runs? |
| --- | ---: | ---: | --- |
| Ensemble of 3 runs [1] | +2.4 | 3 | No |
| Ensemble of 5 runs [1] | +4.7 | 6 | No |
| "Comprehensive" prompt [1] | +4.2 to +5.6 | 5 to 7 | At the limit |
| Loop for missed bugs [5] | +5.8 | 7 | At the limit |
| 9 specialists and a generalist [4] | +8.6 | 11 | Yes |
| Effort from low to max [1] | +21 | 26 | Yes |

The studies needed 500 tasks for each track [1], 500 PRs [2] or 236 bugs [4] to measure
gains of this size.

## Not found

- A study of code review that compares a batched judge with one verifier for each finding.
- The recall that each added pass gives (pass 2, pass 3, and so on).
- A study of the order of the diff or of position bias in model code review.
- A published rate of duplicate findings between passes, or of wrong line anchors.
- Calibration of the severity or confidence that a model gives to its own finding.
- Calls, tokens or time for a review at Atlassian, HubSpot, Microsoft or Uber.
- Full text of several sources: two papers were cut at 100,000 characters, and four are
  abstracts or snippets only [19][20][24][27].

## Sources

1. https://arxiv.org/abs/2610.13668 (CRBugBench)
2. https://arxiv.org/html/2509.01494v2 (SWR-Bench)
3. https://kodus.io/en/ai-code-review-recall/
4. https://kodus.io/en/best-llms-for-code-review/
5. https://arxiv.org/html/2603.11078v1 (CR-Bench)
6. https://blog.github.com/ai-and-ml/reviewbench-an-open-benchmark-for-ai-code-review/
7. https://arxiv.org/html/2606.15689v1
8. https://arxiv.org/html/2603.23448v3 (c-CRAB)
9. https://arxiv.org/html/2610.33509v2 (SecPRBench)
10. https://arxiv.org/html/2505.17928v2 (Kuaishou)
11. https://arxiv.org/html/2603.00539v1
12. https://arxiv.org/abs/2611.39209
13. https://arxiv.org/html/2611.33639
14. https://arxiv.org/html/2601.01129v2 (RovoDev)
15. https://arxiv.org/html/2601.19072v2 (HalluJudge)
16. https://arxiv.org/html/2604.24525v1
17. https://www.uber.com/blog/ureview/
18. https://hubspot.engineering/blog/automated-code-review-the-6-month-evolution/
19. https://arxiv.org/abs/2309.00384 (BatchPrompt)
20. https://arxiv.org/abs/2406.10786
21. https://arxiv.org/html/2608.27442 (MCR-Bench)
22. https://arxiv.org/html/2611.02566 (CR-Bench-v2)
23. https://arxiv.org/html/2511.07017v2 (ContextCRBench)
24. https://arxiv.org/abs/2605.30208 (Meta RADAR)
25. https://arxiv.org/html/2507.19115v2 (Ericsson)
26. https://research.google/blog/resolving-code-review-comments-with-ml/
27. https://arxiv.org/abs/2601.04252 (Sphinx)
