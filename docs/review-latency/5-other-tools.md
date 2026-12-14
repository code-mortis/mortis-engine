# Other tools and published research

This file records how other review tools structure discovery and verification.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. Most
numbers come from page summaries, not from full-text reads. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **S**: source code or documentation read directly.

## Summary

- No surveyed tool publishes a pipeline that takes hours.
- Reviews with a verification step finish in 4 to 20 minutes.
- The common pattern is parallel discovery, then one batched judge call or parallel
  verifiers.
- No surveyed tool gives a verifier the results of all earlier verifications.

Latency by change size, limits of other tools and request time are in
[8-latency-references.md](8-latency-references.md).

## Tools

| Tool | Pipeline | Verification | Latency |
| --- | --- | --- | --- |
| Cursor Bugbot | First 8 parallel passes with random diff order and a majority vote. Now one agent with tools [1] | First one validator model after the vote. Agent version: not stated | T: mean 6.1 min, P95 13.3 [2] |
| CodeRabbit | 7 stages. Parallel batch review, then merge [3] | One final agent checks each finding against the full change | T: mean 9.5 min, P95 41.3 [2] |
| Greptile | One agent loop [4] | No separate stage. An embedding filter blocks comments similar to rejected ones [5] | T: mean 4.9 min, P95 38 [2] |
| Anthropic Code Review (managed) | Parallel agents, verify, deduplicate and rank (S) [6] | Separate verify step. Cost follows the candidate count [7] | V: about 20 min |
| Claude Code ultrareview | Agent fleet in a cloud sandbox (S) [8] | Each finding is reproduced independently | V: 5 to 15 min. Limit: 500 files, 8,000 lines |
| Claude Code `code-review` plugin | 4 parallel reviewers (S) [9] | One validator for each finding, all in parallel | Not found |
| claude-code-security-review | One audit, then a filter (S) [10] | Regex exclusions, then one call for each finding, in sequence | 20 min timeout |
| GitHub Copilot | One agent with tools [11] | None described | Not found |
| OpenAI Codex | Not disclosed [12] | Not found | Not found |
| Qodo | Parallel specialist agents, then one judge agent [13] | Batched judge: merge, deduplicate, filter | Not found |
| Ellipsis | Parallel comment generators [14] | Filter chain on the full list: deduplicate, confidence threshold, logic check with attached evidence | Not found |
| cubic | Small agents. Reasoning and confidence in the same output [15] | None described | Not found |
| alibaba/open-code-review | Deterministic file selection and rules, then parallel file agents [16] | Independent reflector that sees only the diff | Not found |
| Cloudflare (internal) | Coordinator and up to 7 parallel specialists [17] | One judge pass by the coordinator | Own measurement: median 3 min 39 s, P99 10 min 21 s |

Not published in detail: Graphite, Macroscope, Baz, Sourcery, Kodus. Not read:
Sourcegraph Amp and the pr-agent source.

## Techniques that transfer

1. **One batched judge call for all findings.** Cloudflare, Qodo and CodeRabbit. Cloudflare
   reports its median over 131,246 runs [17].
2. **Agreement across parallel passes as the filter.** Cursor calls it one of its most
   effective quality improvements (V) [1]. SWR-Bench measured F1 +43.67% and recall
   +118.83% with 10 passes (T) [18]. The time is one pass. The tokens multiply.
3. **Verdict first in the verifier output.** BitsAI-CR measured 1.7 seconds for each sample
   against 31 seconds for reasoning first, with precision 77.09% against 65.80% (T) [19].
4. **Deterministic filters before any model verification.** Regex exclusions [10], a check
   of each comment against the diff [16], category filters [1], embedding similarity to
   rejected comments [5].
5. **Parallel verifiers on a cached prefix.** The plugin starts all validators in
   parallel [9]. Cloudflare reports an 85.7% cache hit rate [17]. Send one request first,
   because the cache entry exists only after the first response starts [20].
6. **Triage by risk, and file filters.** Cloudflare uses 2, 4 or 7 agents by diff size and
   path, and drops lockfiles and generated files [17]. Ultrareview refuses large diffs [8].
7. **A cheaper model for filter stages.** One paper measured a small model with equal F1
   at 3.2 times lower cost (T) [21]. Caution: Greptile found model severity scores
   "nearly random" (V) [5].
8. **Evidence with each finding, and a narrow verifier input.** Ellipsis generators attach
   code links [14]. The open-code-review reflector sees only the diff [16].

Provider batch APIs cost 50% less, but they increase latency [22]. They do not help here.

## Measured effect of a verification stage

- BitsAI-CR: precision 57.03% to 65.59%, recall 45.50% to 39.77% (T) [19].
- A defect-focused review paper: false alarm rate 87.81% to 75.37%, key-bug inclusion
  31.11% to 20.00% (T) [23].

Verification increases precision and decreases recall in both studies.

## Not confirmed

- Model tiers for most commercial tools.
- The 20-minute figure for the managed Anthropic review in a primary source.
- Whether the managed verify step is batched or one call for each finding.
- The latency test [2] is by one person on one codebase.
- Vendor benchmarks: each vendor is first in its own benchmark.

## Sources

1. https://cursor.com/blog/building-bugbot
2. https://dev.to/_vjk/best-ai-code-reviewer-in-2026-we-ran-4-in-parallel-for-3-weeks-146-prs-679-findings-1c0f
3. https://coderabbit.ai/blog/v2-review-harness-usage-based-pricing-model
4. https://www.greptile.com/blog/greptile-v3-agentic-code-review
5. https://www.greptile.com/blog/make-llms-shut-up
6. https://code.claude.com/docs/en/code-review
7. https://code.claude.com/docs/en/code-review-costs.md
8. https://code.claude.com/docs/en/ultrareview.md
9. https://raw.githubusercontent.com/anthropics/claude-plugins-official/main/plugins/code-review/commands/code-review.md
10. https://raw.githubusercontent.com/anthropics/claude-code-security-review/main/claudecode/findings_filter.py
11. https://github.blog/ai-and-ml/github-copilot/60-million-copilot-code-reviews-and-counting/
12. https://learn.chatgpt.com/docs/third-party/github
13. https://docs.qodo.ai/code-review
14. https://nickbradford.substack.com/p/lessons-from-27-months-building-llm
15. https://www.cubic.dev/blog/learnings-from-building-ai-agents
16. https://arxiv.org/abs/2608.09290
17. https://blog.cloudflare.com/ai-code-review
18. https://arxiv.org/abs/2509.01494
19. https://arxiv.org/abs/2501.15134
20. https://platform.claude.com/docs/en/build-with-claude/prompt-caching
21. https://arxiv.org/abs/2606.15689
22. https://platform.claude.com/docs/en/build-with-claude/batch-processing
23. https://arxiv.org/abs/2505.17928
