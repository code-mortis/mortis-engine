# Cost and latency: tokens, caches and faster inference

This file records the published tokens and cost of one review, the prompt cache rules of
the providers, the evidence on effort and model choice, and the options for faster
inference. It adds to [4-transport.md](4-transport.md),
[8-latency-references.md](8-latency-references.md) and
[12-graph-references.md](12-graph-references.md) and does not repeat their content.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. Page
fetches pass through a summarizer, so quotes are close to the source but are not raw text.
The coordinator fetched 9 of the pages a second time and compared about 25 claims. Those
claims have the label **R**. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **P**: paper.
- **S**: official documentation read directly.
- **snip**: search snippet only.
- **Inference**: calculated by the investigator or the coordinator.
- **R**: the coordinator read the page again and the claim agrees with it.

Prices and provider rules change. All values are as read on 2026-12-12.

## Summary

- Most products cost $0.25 to $3 for a review. Deep tiers cost $5 to $25
  ([15-review-products.md](15-review-products.md)).
- One company published its tokens: about 0.8M to 0.9M tokens and about 16k output tokens
  for a review, with a median of 3 minutes 39 seconds (S, R; the values for one review are
  an Inference). One PR of the engine's Martian run used 84k output tokens.
- The output schema is part of the cached prefix at two providers. A schema that differs
  for each candidate breaks the cache. This agrees with the probable cause of the local
  cache test ([14-tested-variants.md](14-tested-variants.md)).
- A second cause gives the same result: parallel requests that start before the first
  response starts.
- Cache reads count toward the rate limit at two providers and do not count at two others.
- A higher effort often does not pay in review benchmarks. One model had the same F1 at
  medium and at the highest level, at 2.8 times the cost and 2.2 times the time (V, R).
- The model changes the cost by 37 times for about 15 F1 points in one benchmark (V, R).
  More tokens did not give better reviews.
- Two providers sell a faster mode for their large models: up to 2.5 times the output speed
  at a higher price (S, R). Request time follows the output tokens, so this is the only
  option found that makes a request shorter with no change of its content.
- A faster mode can change to standard speed with no error at one provider (S, R). The
  engine must record the tier that served each request.
- Duplicate ("hedged") requests cut tail latency in other systems. They conflict with the
  rule for unknown consumption.

## Tokens and cost of one review

| Tool or study | Tokens | Cost for each review | Time | Label, source |
| --- | --- | --- | --- | --- |
| Cloudflare (internal), 131,246 runs | "approximately 120 billion tokens" in total. For one review: see below | Median $0.98, average $1.19, P99 $4.45. By risk tier: $0.20, $0.67 and $1.68 on average | Median 3 min 39 s. P99 10 min 21 s | S, R [1] |
| Factory benchmark, 13 models, 50 PRs | 56K to 4.2M for each PR | $0.15 to $5.63 for each PR | Not reported | V, R [2] |
| Qodo benchmark, 13 models | Not reported | $0.02 to $3.63 for each PR | P50 101 to 834 s | V [3] |
| Kilo Code reviewer, one change of 338 lines in 9 files | One large model: 618,853 input and 6,142 output. One small open model: 59,556 and 5,374 | $0.73 against $0.07 | Not stated | T [4] |
| Reviewer effort study, 1,800 reviews | Not for each review | $0.044, $0.095 and $0.120 at low, medium and high effort (one large model). $0.0023 to $0.0078 for a small model | Most under 3 min | P, R [5] |
| One agent against several agents | 1,610 against 47,222 tokens for each case | Not stated | Not stated | P [6] |
| Products with a public price | Not published | See [15-review-products.md](15-review-products.md) | | |
| Engine, Martian run of 2026-12-05 | 318k input, 84k output and 92k cache read for each PR | Not recorded | About 9.6 min of case time | Inference ([14-tested-variants.md](14-tested-variants.md)) |
| Engine, `dev` set with the second pass | About 1.0M known tokens for each PR | Not recorded | Not recorded | Inference ([14-tested-variants.md](14-tested-variants.md)) |
| Engine, the cancelled run | 21.5M known tokens, 337 requests | Not recorded | 120 min or more | [1-cancelled-run.md](1-cancelled-run.md) |

### The Cloudflare tokens for one review

The post gives the tokens by model tier (S, R) [1]:

| Model tier | Input | Output | Cache read | Cache write |
| --- | ---: | ---: | ---: | ---: |
| Top tier | 806M | 1,077M | 25,745M | 5,918M |
| Standard tier | 928M | 776M | 48,647M | 11,491M |
| One open model | 11,734M | 267M | 0 | 0 |

**Inference:**

- The rows sum to 107,389M tokens. The post states about 120 billion.
- Tokens for one review: 107,389M ÷ 131,246 = 818k, or 914k from the stated total.
- Output for one review: (1,077M + 776M + 267M) ÷ 131,246 = 16.2k tokens.
- Cache reads are 74,392M, which is 69% of the listed tokens.
- For comparison: the median output of one discovery batch with 5 requests in the engine is
  25.2k tokens (2,676 + 3,286 + 4,029 + 4,648 + 10,526, from
  [11-source-requests.md](11-source-requests.md)).
- The post does not say if its output count includes reasoning tokens.

Result: that review uses about the same total tokens as an engine review with the second
pass. Its input is mostly cache reads, and its output is about 5 times smaller than the
output of one PR of the engine's Martian run (84k ÷ 16.2k). Output sets the time
([7-saved-runs.md](7-saved-runs.md)).

## Prompt cache rules

All rows are from the official documentation (S). **R** marks the rows that the
coordinator read again.

| Rule | Anthropic API | Amazon Bedrock (Claude) | OpenAI | Gemini API |
| --- | --- | --- | --- | --- |
| Minimum size | 512 tokens for the 5.5 models. 1,024 for one earlier model (R) [7] | 512 to 4,096 [8] | "1,024 tokens for GPT-5.6 and later" (R) [9] | 4,096 on the current generation [10] |
| Lifetime | 5 minutes, or 1 hour (R) [7] | 5 minutes and 1 hour for Claude [8] | 30 minutes or 12 hours on the newer models (R) [9] | Implicit only on the current generation [10] |
| Write price | 1.25 times the input price for 5 minutes. 2 times for 1 hour (R) [7] | The model's cache-write rate [8] | 1.25 times (30 minutes) and 2.5 times (12 hours) on the newer models (R) [9] | Free today. 1.25 times from 2027-01-12 [10][11] |
| Read price | 0.1 times the input price. 0.05 times on two models (R) [7] | The model's cache-read rate [8] | 0.1 times for most models [9] | 95% lower on the current generation [10] |
| Breakpoints | Up to 4 (R) [7] | 4 [8] | Up to 4 cache writes for each request on the newer models [9] | None [10] |
| Do cache reads count toward the rate limit? | No: "cache hits are not deducted against your rate limit" (R) [7] | No, for Claude [8] | **Yes**: "Cached input tokens still count toward tokens-per-minute limits" (R) [9] | **Yes**, 1 to 1 [10] |
| Parallel requests | "a cache entry only becomes available after the first response starts" (R) [7] | The same. The entry is also on the server that processed the request [8] | Requests are routed by a hash of the prefix and by `prompt_cache_key`. On older models: "aim for about 15 requests per minute in total across all prefixes using each key" (R) [9] | "Send requests with shared prefixes close together in time" [10] |
| Request that only warms the cache | `max_tokens: 0`. It is rejected with streaming, with a structured output format, or in a batch (R) [7] | Not documented | `prompt_cache_options.prewarm` on the newer models (R) [9] | Not documented |
| What breaks the prefix | A change of tools, of the speed setting, of thinking or effort [7]. A change of the output format [12] | The order is tools, system, messages. An earlier change breaks the later parts [8] | A change of the model, the tools, `text.format`, the reasoning effort and others [9] | A change of the thinking level or the tools [10] |

Note on the Anthropic row for the rate limit: the sentence is in the list of reasons to use
the 1-hour cache, not in a general rule (R).

### Where the output schema is

| Provider | What the documentation states | Label |
| --- | --- | --- |
| Anthropic Messages | "Changing the `output_config.format` parameter invalidates any prompt cache for that conversation thread." The page also states that the model receives "an additional system prompt explaining the expected output format". It does not connect the two statements | S, R [12] |
| OpenAI Responses | `text.format` is in the list of settings that change the prefix. On the newest models: "append a format update to keep the original schema in the prefix". The exact position of the schema is not stated | S, R [9] |
| OpenAI Chat Completions | Not documented on the cache page | Not found |
| Amazon Bedrock | The schema is compiled to a grammar, and the first compilation can take up to about 90 seconds. Nothing on the prompt cache | S [13] |
| Gemini, current generation | A change of the schema only keeps the earlier steps and turns in the cache | S [10] |
| Gateways with the OpenAI protocol | One gateway routes a conversation to the same provider endpoint. It states nothing on the output format | S [14] |

### Reading of the local cache test

**Inference.** The local test ([14-tested-variants.md](14-tested-variants.md)) got 226
cache-read tokens of 107,845 input tokens in 7 assessment requests. Discovery follow-up
rounds of the same run read 98% to 99% from the cache.

- A discovery follow-up keeps the same schema and only appends messages. An assessment
  request has a schema that differs for each candidate.
- With the OpenAI protocol, the documentation states that a changed `text.format` changes
  the prefix. If the gateway puts the schema before the messages, nothing after it can
  match.
- A second cause gives the same 0 hits: the candidates of one file were sent before the
  first response started.
- One test separates the two causes: send two candidates of one file in sequence, with the
  same schema, and compare the cache-read tokens.

No published benchmark measures the hit rate of "warm with one request, then send the
rest". The 85.7% of Cloudflare is the nearest value (S, R) [1].

## Effort and model choice

| Evidence | Result | Label, source |
| --- | --- | --- |
| Qodo benchmark | One model at medium: F1 48.7%, $0.18, 101 s. At the highest level: 48.4%, $0.51, 224 s. A second model: 56.8% at high and 54.0% at the highest level | V, R [3] |
| Reviewer effort study | "high was not shown better than medium, and max caught no more than high". Medium cost 20% less than high | P, R [5]. See [16-pipeline-research.md](16-pipeline-research.md) |
| Factory benchmark | 13 models at high effort. One model used 4.2M tokens for each PR and scored 47.9%. Another used 462K and scored 60.5%, at $1.25 | V, R [2] |
| Cursor Bugbot | High effort "finds 35% more bugs while resolution rate stays constant at 80%" | V [15] |
| Anthropic effort documentation | Effort affects all output tokens, thinking included. A change of the top-level effort can break the cache | S [16] |

- The Qodo post contradicts itself for one model: its table and its text give different
  scores and costs (R).
- **Inference** on the visible output. Reasoning is 86% to 93% of the engine's output
  ([11-source-requests.md](11-source-requests.md)). Rejected candidates use 28.6% of the
  assessment output. If the visible text is about 14% of that, the visible text of the
  rejected candidates is about 4% of the assessment output (28.6% × 14%). Thus a shorter
  visible answer changes little. The effort changes the reasoning, which is most of the
  output.

## Faster inference

| Option | Speed | Price | Where | When capacity is not available | Label, source |
| --- | --- | --- | --- | --- | --- |
| Anthropic fast mode | "up to 2.5x higher output tokens per second" | Two times the standard price of the model: $8 and $40 for each million input and output tokens for one model | The vendor API and two cloud platforms. The page does not list Amazon Bedrock | An error: "returns a `429` or `529` error". A change of speed breaks the prompt cache | S, R [17] |
| OpenAI fast mode | "up to 2.5× faster speeds" | "a per-token premium". For one model: "twice the corresponding Standard rate" | Most of its models | It "may downgrade some Fast mode requests to standard speeds and charge standard rates". The response then has `service_tier: "default"` | S, R [18] |
| Amazon Bedrock priority tier | Up to 25% better output speed | A premium of 75% | By model | It shares the quota with the standard tier | S, and snip for the numbers [19] |
| Hosts of open models | 500 to about 3,000 tokens each second for one open model, by host | $0.17 to $0.71 for each million tokens at one host | Production at one host | Not applicable | S [20][21] |

- No review benchmark includes the open models that these hosts serve fastest.
- **Inference.** At 3,000 tokens each second, a request with 10k output tokens decodes in
  about 3.3 s. At the engine's measured rate it takes 77 to 105 s (7.7 to 10.5 s for each
  1,000 tokens).

## Cascades of models

| Evidence | Mechanism | Result | Label, source |
| --- | --- | --- | --- |
| Cloudflare | Tier by size and path. A large model as the coordinator, smaller models as specialists, an open model for document agents | $0.20, $0.67 and $1.68 on average by tier | S, R [1] |
| Factory | Budget models | 46% to 52% F1 at $0.15 to $0.41, against 60.5% at $1.25 | V [2] |
| Anthropic advisor tool | A cheaper model asks a stronger model inside one request | +2.7 points on one coding benchmark at −11.9% cost. "Advisor tokens are not rolled into the top-level totals" | V [22]; S [23] |
| Research on routers | A router between a strong and a weak model | 95% of the strong model's quality with 26% of the calls to it, on general benchmarks | P, snip [24] |

The cost of the engine after proposal A1 is mostly output
([the worked example](#worked-example)). A cheaper model for a stage lowers the price of
the output and can raise or lower its speed. It must be an explicit and saved setting
(proposal G2).

## Scheduling and tail latency

| Technique | Evidence | Fit with the invariants |
| --- | --- | --- |
| A duplicate request after a delay | In other systems: about 5% more load, and the 99.9th percentile −40% (T, summary of a paper) [25] | Conflict. The duplicate that loses has unknown consumption, and it must keep its reservation |
| Concurrency that adapts | One open implementation: +1 after 25 successes, ×0.75 after a 429 response, a pause of 2 s, an optional linear start. No throughput numbers (S) [26] | Compatible. It agrees with the ramp limits in [8-latency-references.md](8-latency-references.md) |
| Fixed limits | Cloudflare: 5 minutes for each sub-reviewer and 25 minutes for the review (S) [1] | Proposal G3 |
| Streaming | The advisor tool pauses the stream and sends pings about every 30 s (S) [23] | Proposal R2. An idle timeout must accept such pings |

## Less verification work

- **A judge request for several items.** General evidence only, from abstracts: up to about
  5 times fewer tokens with 6 items in one prompt (P, snip) [27]. Accuracy falls when the
  batch grows, and it depends on the position of an item (P, snip) [28].
- **A filter against rejected comments.** Greptile blocks a comment that is similar to 3 or
  more downvoted comments. The address rate went "from 19% to 55+%" (V) [29]. It filters
  noise. It does not find duplicates.
- **Duplicates.** The engine's assessment marks 4% of the candidates as duplicates
  ([11-source-requests.md](11-source-requests.md)). No study gives numbers for "cluster,
  then verify one candidate of the cluster" in code review.
- **Inference.** 51% of the local candidates share a file with an earlier candidate
  (5,649 candidates in 2,768 files, so 2,881 are not the first of their file). Thus a group
  for each file helps the cache. It does not remove work.

## Batch interfaces

- The discount is 50% at the three large providers. One provider also sells a 2-hour window
  at 30% lower and an 8-hour window at 40% lower (S) [30][31].
- No provider offers a fast batch. [6-proposals.md](6-proposals.md) already records batch
  interfaces as not compatible with the objectives.

## Techniques for the engine

| Technique | Mechanism | Effect | Relation to [6-proposals.md](6-proposals.md) | Changes time or cost | Conflicts |
| --- | --- | --- | --- | --- | --- |
| A fan-out that the cache can serve | One schema for all candidates: the earlier findings of the file move from the schema to the end of the message. The candidate is last. One request goes first, then the rest | 85.7% hits in one system [1] | It is the missing part of A6. A1 makes the prefix for each file stable | Cost. A little time | New request digests, so new runs only |
| Effort and model for each stage | Assessment at medium. Discovery at high | Medium costs about 20% less than high with no shown loss [5] | A4 and G2 | Time and cost: the output decreases | A model for a stage must be explicit and saved |
| A faster mode on the longest chain only | An explicit and saved speed option for the requests on the critical path | Up to 2.5 times the output speed at a higher price [17][18] | No proposal covers it | Time. It raises the cost | Never a silent change of speed: record the served tier. It is not available at every provider |
| Concurrency that adapts | A low start, then more after successes, and less after a 429 response | Fewer stalls. No published number | G1 | Time | None |
| A model that asks a stronger model | One request with two models | −11.9% cost in one vendor test [22] | An alternative to G2 | Cost | The usage totals omit the stronger model's tokens. Measure only after G2 |
| A duplicate request | See above | Large in other systems | None | Time | **Not recommended.** It creates requests with unknown consumption |
| A reject-only judge with small batches | At most about 6 items in one prompt, in an order that changes between runs | See above | It refines A2 and A3. A file has a median of 1 to 2 candidates | Cost, some time | Recall, as in A2 |

## Worked example

**Inference**, with the arithmetic shown. Inputs: the cancelled run with all 166
candidates, the medians of [11-source-requests.md](11-source-requests.md), 7.7 to 10.5 s
for each 1,000 output tokens, and `concurrency = 8`.

Assessment:

1. Output for one candidate today: 4,446 + 0.385 × 5,304 + 0.072 × 6,096 = 6,927 tokens.
   For 166 candidates: 1.15M tokens.
2. After proposal A1 (no serial group): 1.15M ÷ 8 = 144k tokens on the critical path. That
   is 18.4 to 25.2 minutes. [7-saved-runs.md](7-saved-runs.md) gives 22 to 29 minutes from
   the run's own tokens.
3. With assessment at medium effort: **assumption** of 20% less output, from the cost ratio
   of the effort study. 0.92M tokens, 14.8 to 20.1 minutes.
4. With a faster mode at 2.5 times the speed: 5.9 to 8.0 minutes. This is the best case,
   because the vendors state "up to".

Discovery:

5. The longest chain has 162k output tokens: 20.8 to 28.4 minutes today. With a faster mode
   on that chain: 8.3 to 11.3 minutes. Proposals C1 and D4 make the chain itself shorter.

Total:

6. About 14 to 19 minutes for A1, medium effort in assessment and a faster mode. Today the
   projection is 170 to 190 minutes, and the target in [9-goals.md](9-goals.md) is 60
   minutes.

Limits of the example:

- The run's provider must offer a faster mode for model A. This is not known.
- The effect of medium effort on the quality of this engine's assessment is not measured.
- The values are medians of many runs, applied to one run.

Cost, with one large model's list prices as an illustration ($4 for each million input
tokens, $0.20 for cache reads, $20 for output). Model A has other prices:

| Part | Tokens | Cost |
| --- | --- | ---: |
| Discovery today, input not from the cache | 2.15M | $8.60 |
| Discovery today, cache reads | 2.15M | $0.43 |
| Discovery today, output | 1.11M | $22.20 |
| Assessment today, input | 15.06M | $60.24 |
| Assessment today, output | 0.99M | $19.80 |
| **Known tokens of the cancelled run** | | **About $111** |
| Assessment input after A1 | About 3M ([6-proposals.md](6-proposals.md)) | $12.00 |
| Assessment output for 166 candidates | 1.15M | $23.00 |

After A1, the output is the largest part of the assessment cost. A cache that works lowers
the input cost. A lower effort lowers the output cost and the time. A faster mode lowers
the time and raises the cost.

## Not found

- Tokens for one review of CodeRabbit, Greptile, Bugbot, Copilot, Graphite or Qodo.
- A controlled benchmark of the hit rate when one request warms the cache before the rest.
- The position of the schema in the prefix for OpenAI Chat Completions, and an official
  Bedrock statement on schema changes and the prompt cache.
- Measured cost and accuracy for "low effort first, a higher effort when uncertain" with
  one model.
- The review quality of the open models on the fastest hosts.
- A measured result of duplicate requests with token accounting.
- Numbers for "cluster, then verify" in code review.

## Sources

1. https://blog.cloudflare.com/ai-code-review
2. https://factory.com/news/code-review-benchmark
3. https://www.qodo.ai/blog/which-llm-should-review-your-code/
4. https://dev.to/kilocode/we-analyzed-how-much-kilo-code-reviewer-costs-on-real-life-coding-tasks-438c
5. https://arxiv.org/abs/2611.33639
6. https://arxiv.org/html/2611.23283v1
7. https://platform.claude.com/docs/en/build-with-claude/prompt-caching
8. https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html
9. https://developers.openai.com/api/docs/guides/prompt-caching
10. https://aistudio.google.com/docs/caching
11. https://aistudio.google.com/docs/pricing
12. https://platform.claude.com/docs/en/build-with-claude/structured-outputs
13. https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.md
14. https://openrouter.ai/docs/guides/best-practices/prompt-caching
15. https://cursor.com/blog/may-2026-bugbot-changes
16. https://platform.claude.com/docs/en/build-with-claude/effort
17. https://platform.claude.com/docs/en/build-with-claude/fast-mode
18. https://developers.openai.com/api/docs/guides/fast-mode
19. https://docs.aws.amazon.com/bedrock/latest/userguide/service-tiers-inference.html
20. https://inference-docs.cerebras.ai/models/overview
21. https://console.groq.com/docs/models
22. https://claude.com/resources/articles/the-advisor-strategy
23. https://platform.claude.com/docs/en/agents-and-tools/tool-use/advisor-tool.md
24. https://lmsys.org/blog/2024-07-01-routellm
25. https://blog.acolyer.org/2015/01/15/the-tail-at-scale/
26. https://docs.nvidia.com/nemo/datadesigner/concepts/architecture-performance.md
27. https://arxiv.org/abs/2301.08721
28. https://arxiv.org/abs/2309.00384
29. https://www.greptile.com/blog/make-llms-shut-up
30. https://platform.claude.com/docs/en/build-with-claude/batch-processing
31. https://developers.openai.com/api/docs/pricing
