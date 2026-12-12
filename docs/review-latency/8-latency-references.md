# Latency references

This file records the public evidence of the second investigation. It supports latency
goals that scale with the size of a change. It lists how long other tools take, how they
limit size and time, how long one model request takes, and how long developers wait.

Evidence status: **Reported**. Three investigations read public sources on 2026-12-12.
Page fetches pass through a summarizer, so quotes are close to the source but are not raw
text. Most vendor numbers are self-reported. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **M**: measured by a third party (request latency).
- **C**: computed.
- **S**: page read directly (fetched by the investigator).
- **snip**: search snippet only. The page was not read.
- **full**: full page read (report 2 calls this "F"). Report 2 "S" means snippet only
  and is written here as **snip**. This avoids a clash with the label **S** above.
- **Read**: value read in code or config at the cited URL.
- **Inference**: calculated or estimated by the investigator.

## Summary

- No published SLO or SLA exists. No target exists for a size bucket, for a file, for 100
  lines or for a finding.
- Targets use a median (Uber, Kuaishou), a percentile threshold (Cursor: 90% of runs under
  three minutes) or informal size ranges (Greptile).
- Every tool caps size or time and lowers coverage. None runs longer to cover more.
- The number of sequential steps decides how latency scales. The number of calls does not.
  Fan-out in parallel with fixed stages stays flat. Sequential loops grow with size.
- Output decode dominates request time. Prefill adds only 1 to 6 s, even at 200k input.
- P99 is about 12 times the median in one measurement (OpenRouter, Claude Sonnet 4.5).
- Tolerated wait has three classes: up to 1-2 min, 2-10 min and 10-60 min.
- The most similar open project (alibaba/open-code-review) measures 9.5 min for 2 files,
  27 min for 26 files and 47 min for 35 files.

## Latency and change size

Source: report 1, section (a).

| Source | Size information | Latency | Label |
|---|---|---|---|
| Greptile developer quick reference (greptile.com/docs/developer-quick-reference) [1] | Small, medium and large PRs. The sizes are not defined. | Small about 1-2 min, medium about 3 min, large 3-5 min | V, S |
| Greptile review tiers (greptile.com/docs/code-review/review-tiers.md) [2] | Example rule: more than 30 changed files sends the PR to the "Apex" tier | "Higher tiers take longer". No numbers. | V, snip |
| Cursor Bugbot June 2026 (cursor.com/blog/bugbot-updates-june-2026) [3] | No size information | "90% of Bugbot runs now finish in under three minutes", "over 3x faster". A snippet says the average went from about 5 min to about 90 s. | V, S (90 s from snip) |
| Cursor forum thread 162451 [4] | 272 files (develop to main merge); 1-2 files | 272 files in 53 s; 1-2 files in 6-10 min. Staff say runtime "doesn't depend on the number of files". Bugbot filters lockfiles, generated files, dist and very large files, then reviews "within a fixed budget". | T (user report), S |
| Cursor forum thread 153402 [5] | "Small" PRs | 9-12 min. Staff say "a few minutes" is expected and 9-12 min is "a bit high". | T, S |
| Uber uReview (uber.com/blog/ureview) [6] | Every commit in CI. More than 90% of about 65k diffs per week. | Median 4 min. Stages are generate, grade, dedup and classify. No P95 and no breakdown by size. | V, S |
| Kuaishou, arXiv 2505.17928, App. K/N [7] | Average 8.02 C++ files and 416.8 added lines per MR | Median 6.2 min per MR, against a 15-30 min CI pipeline | V (industrial paper), S |
| Bugdar, arXiv 2503.17302 [8] | 14 PRs, average 1,689 changed lines | Average 56.4 s per PR, about 30 lines/s | V (paper), S |
| JPHutchins/code-review issue #282 | Their PRs: median 264 lines, p90 988 | Median 16.8 min, p90 20.4, max 25.2 (n=96). This is a multi-agent route. The duration and size samples cannot be joined. | T (self-measured), S |
| BitsAI-CR (ByteDance), arXiv 2501.15134 [9] | 99% of samples are under 8,192 tokens. Diffs are split by hunk. | No end-to-end latency. Users ask for more speed (9/12). | S |
| dev.to "60 minutes to 8, seven parallel lenses" | No size information | 60 min down to 8 min | T, snip |

## Size caps, tiers and timeouts

Source: report 1, section (b).

| Tool | Rule | Label |
|---|---|---|
| CodeRabbit | Skips the review above 500 selected files, counted after path filters. Seat plans allow 150 or 300 files per review. Usage plans bill in blocks of 25, 50 or 100 files per "review". | S |
| GitHub Copilot review | Old limit: 300 files or 20,000 LOC. This limit "no longer applies" (changelog 2026-08-27). No new number is given. Skips lockfiles, logs and SVG. "Around 30% of PRs on GitHub include more than 20 files" (changelog 2025-07-02). | S |
| Cursor Bugbot | Skips PRs above 100,000 lines or 3M characters with a "too large" comment. Skips oversized files one by one. Uses a fixed inference budget. | snip (limits), S (budget) |
| GitLab Duo classic | Sends diffs plus full files. On failure, it retries without the full files. Fails if the AI Gateway request takes more than 120 s. | S |
| GitLab Code Review Flow | Files over 10,000 lines send only the diff. The pre-scan output can be cut before the review step. Docs say to split the MR. | snip |
| Qodo / PR-Agent | Sorts patches by tokens and drops the rest at the token cap. Optional chunking makes more calls. | snip |
| Greptile | Uses rules (for example, more than 30 files) to move the PR to a deeper and slower tier | snip |
| claude-code-action | The default timeout is unclear: 10 or 30 min, or the input was removed in favour of job `timeout-minutes`. Not verified. | snip |
| Anthropic Code Review docs | Quick, Standard and Deep levels. Pipeline is find, verify, rank, post. The docs page gives no time and no size cap. | S |

## Sizes of real changes

Source: report 1, section (c).

- **Graphite** (graphite.com/research/median-pr_size) [10]: median 47 lines (added plus
  deleted) for active developers. PRs with several reviews have a median of 94. The page
  gives no percentiles and no file counts. S.
- **Google** (Sadowski et al., ICSE-SEIP 2018): median about 24 lines, and about 90% of
  changes touch fewer than 10 files. Secondary sources only. snip.
- **Packmind** (10k public PRs): median 3 files. snip.
- **vLLM/SGLang** (arXiv 2608.13884) [11]: median 18-26 added lines and 2 files. snip.
- **DX**: median PR size grew from about 46 to about 102 lines (2025 to 2026). A second
  DX-based figure says 44 to 72. The two figures conflict. snip.
- **Copilot changelog**: about 30% of PRs have more than 20 files. S.
- **LinearB**: P75 is under 100 lines. snip.
- **Jellyfish** (2M PRs): uses bins of 1-5, 6-10, 11-30 and 30+ files. The shares are only
  in charts. S.
- **Not found**: a credible P90/P99 for PR files or lines.

## How others state a target

Source: report 1, section (d).

- Most sources give one median per PR and no size buckets: Uber "median of 4 minutes",
  Kuaishou "median runtime per MR".
- Cursor uses a percentile threshold: "90% of runs under three minutes".
- Greptile gives informal ranges per size class.
- Ultrareview and CodeRabbit combine a time range with a hard file cap.
- GitLab and Bugbot use a fixed timeout or budget. When the limit is reached, coverage goes
  down, but the review does not take longer.
- Kuaishou frames latency relative to the CI pipeline: the review is shorter than CI, so it
  does not block.
- **Not found**: any published SLO/SLA, any target normalized per file, per 100 lines or
  per finding, or any target set per size bucket.

## Designs of open projects

Source: report 3. Values are **Read** in code or config at the URLs in the source list [12].

| Project | Calls as a function of size | Concurrency / 429 handling | Size cap | Timeouts / turns | Verification |
|---|---|---|---|---|---|
| **PR-Agent** (repo moved to The-PR-Agent/pr-agent) | `/review`: **1 call** for each PR. Optional chunking (`enable_large_pr_chunking=false`) uses at most `max_number_of_calls=3` chunk calls in parallel (gather, see issue #3810). `/describe` large PR: `max_ai_calls=4`, `async_ai_calls=true`. `/improve` now runs `/review`, and the self-reflection model is "unused". | Parallel chunks. `num_retries=4` with Retry-After (up to 30 s), then `fallback_models` | `max_model_tokens=256000`. Files that do not fit the budget are dropped, and a coverage footer reports them. `num_max_findings=6` | `ai_timeout=120` s for each request | None by default (`min_finding_confidence=0`) |
| **CodeRabbit ai-pr-reviewer** (original repo deleted; forks read) | One light summarize call for each file (parallel), then one heavy call for each 10 summaries (**sequential loop**), then 3 sequential heavy calls (final summary, release notes, short summary), then one heavy review call for each file that triage marks NEEDS_REVIEW (parallel). Hunks are packed into one call until the token limit | `openai_concurrency_limit=6`, `openai_retries=5` | `max_files=150`. A hunk that is too large is skipped | `openai_timeout_ms=360000` (6 min) | None. Light triage gates the review |
| **claude-code-security-review** | 1 Claude Code agent session (multi-turn), then **1 filter call for each finding, in sequence** | Sequential. `DEFAULT_MAX_RETRIES=3`, `RATE_LIMIT_BACKOFF_MAX=30` | It reads only the first page of PR files (`per_page=100`). If the prompt is too long, it retries without the diff | `SUBPROCESS_TIMEOUT=1200` (20 min); `claudecode-timeout` input `20`; `DEFAULT_TIMEOUT_SECONDS=180` for each API call | Filter for each finding, on by default (`ENABLE_CLAUDE_FILTERING: 'true'`) |
| **code-review plugin** (claude-plugins-official) | Haiku gate, Haiku CLAUDE.md lister, Sonnet summary, **4 parallel reviewers** (2 Sonnet, 2 Opus), then **parallel validator agents, one for each finding** (Opus for bugs, Sonnet for CLAUDE.md issues) | Parallel subagents | None stated | None in the plugin | Validation for each finding, mandatory |
| **claude-code-action** | Agent with your prompt. Turns depend on the model | n/a | n/a | No `timeout`/`max-turns` input. The example shows `--max-turns 10` commented out | n/a |
| **alibaba/open-code-review** | 1 grouping call, then groups of at most 10 files. For each group: optional plan call (at least 50 lines in one file or at least 100 lines in the group) plus `MAX_REVIEW_ROUNDS` agent loops (low/medium/high = 1/2/3, default medium = 2), each with up to 100 tool turns. Then a `REVIEW_FILTER_TASK` filter call for each file | `--concurrency 8` groups | Per-group prompt token limit. An optional `--max-tokens-budget` stops dispatch when it is exceeded | `--timeout 15` min x rounds (30 min at medium); `llm_timeout` 300 s; the Action accepts 1-120 min | Filter for each file, on by default (`--no-filter` skips it) |
| **Gito** | **1 call for each file**, all in `llm_parallel`, plus 1 summary call | Not verified (library default) | `max_code_tokens=32000`. A file that exceeds the context is skipped with a warning | `retries=3` | None |
| **Shippie** | 1 agent session for the whole PR (`session.prompt`) | n/a | Glob ignores only | Not visible (runtime) | None. Default model `claude-sonnet-4-6` |
| **Codex `/review`** | 1 review sub-agent. Collab and MultiAgentV2 are disabled. `review_model` is optional | n/a | n/a | n/a | None |
| **run-gemini-cli PR review** | 1 agent session | n/a | n/a | **`timeout-minutes: 7`, `maxSessionTurns: 25`** | None |

### Measured latency

Values are **Read** from issues.

- open-code-review #2113 (https://github.com/alibaba/open-code-review/issues/2113):
  - 2 files, 1 group: about 9.5 min.
  - 26 files, 6 groups, concurrency 12: about 27 min.
  - 35 files, 7 groups, concurrency 16: about 47 min. "The longest group dominates."
    More concurrency did not help.
  - A 429 (RPM limit) failed a whole group.
  - Unconfirmed: the source of issue #2113. It could come from the integration of the
    investigator.
- open-code-review #1418: 1 commit took more than 20 min and about 1.3M tokens.
- open-code-review #1027: 2 files took 10m48s, with 16 requests at concurrency 1.

### Derived table

**Inference.** Assumptions: 20-90 s for each request. An agent turn counts as 1 wave. A
single-agent session takes about 5 turns for a small change and 25+ turns for a large
change. F means findings. Only the open-code-review numbers are measured. The turn counts
and wall-clock ranges are estimates.

| Design | Small (up to 5 files) | Medium (about 20 files) | Large (about 70 files) | Very large (300+ files) |
|---|---|---|---|---|
| PR-Agent `/review` | 1 call / 1 wave, 0.3-1.5 min | 1 / 1 | 1 / 1 (files dropped) | 1 (up to 3 if chunking) / 1. Low coverage |
| CodeRabbit OSS | 14 calls / 6 waves, 2-9 min | 45 / 13, 4-20 min | 150 / 34, 11-51 min | about 318 / 68 (capped at 150 files), 23-100 min |
| Security review | about 5 turns + F sequential, 2-10 min | 10+F | 20+F | capped by the 20 min timeout and 100 files |
| code-review plugin | about 5 waves of agents. Calls = 7 agents + F | same waves | same waves | same waves. Each agent does more turns |
| open-code-review | 1 + 1 group x 2 rounds x about 7 turns, about 10 min (measured) | 2-6 groups in 1 dispatch wave, about 27 min (measured) | 7+ groups, 47 min or more | 30+ groups = 4 dispatch waves. Hours, or the 30 min/group timeout cuts them off |
| Gito | 6 calls / 2 waves, 0.7-3 min | 21 / 2 | 71 / 2 (if not throttled) | 301 / 2+ (provider rate limit) |
| Shippie / Codex / Gemini | 1 session, about 5 turns | about 10-15 turns | 25+ turns. Gemini stops at 25 turns / 7 min | turn cap or context limit |

### Designs with constant sequential waves

- PR-Agent: 1 call. Coverage drops instead.
- Gito: fan-out for each file plus 1 summary.
- code-review plugin: fixed stages plus parallel validation for each finding.
- open-code-review is constant only while groups are at most the concurrency. Its group
  length grows with group size.
- CodeRabbit OSS grows linearly because of its sequential summary batches.
- Security review grows with findings because its filter runs in sequence.

### Design rules

**Inference.** These rules make latency scale well.

1. Fan out in parallel and keep stages fixed. Do not use sequential loops over batches or
   findings.
2. Keep each parallel unit small and bounded (file or at most N lines). One large group sets
   the wall-clock time (open-code-review #2113).
3. Run verification in parallel for each finding (plugin), not in sequence (security review).
4. Set a turn cap for each unit and a job cap (Gemini: 25 turns / 7 min). Report the
   coverage that you skipped. Do not stall.
5. Put cheap models on triage and summary stages (CodeRabbit light/heavy, plugin Haiku
   gate). Skip trivial files.
6. Treat 429 retries as part of the time budget, and throttle the dispatch. Concurrency
   above the provider RPM limit gives no gain.
7. Give each stage a token budget, and drop or report the overflow (PR-Agent 256k,
   open-code-review budget).

## Time of one request

Source: report 2, Part A. Model names and figures are from the live pages in December
2026. Artificial Analysis (AA) shows no data date. Its figures are 5-day averages measured
with 10k-input prompts, so a single run can differ a lot.

### A1. Output speed and time to first answer token

TTFAT includes thinking. Source: AA model pages, **full**, **M**.

| Model (class) | tok/s, Low to Max effort | TTFAT Low / Med / High / Xhigh / Max (s) |
|---|---|---|
| Claude Haiku 5.5 (fast) | 214-257 | 5.7 / 9.7 / 17 / 43 / 168 |
| Gemini 4 Hydrogen (mid) | 182-192 | 5.8 / 10 / 15 / 41 / - |
| Claude Sonnet 5.5 (mid/frontier) | 137-147 | 2.7 / 4.0 / 9.1 / 26 / 265 |
| Claude Opus 5.5 (frontier) | 107-117 | 4.6 / 12 / 19 / 84 / 351 |
| GPT-6.2 Sol | 54-57 | 2.4 / 4.9 / 16 / 47 / 128 |
| GPT-6.3 Astra (frontier) | 53-60 | 2.3 / 2.8 / 7.0 / 16 / 94 |
| Small open models on OpenRouter (gpt-oss-120b, DeepSeek V4.1 Flash) | 450-850 | TTFT p50 0.13-0.23 s (OpenRouter discover, full, M) |

- Output speed stays almost the same at every effort level. Effort changes the number of
  thinking tokens, not the speed.
- AA output speed counts reasoning tokens and includes TTFT (methodology page, full).

### A2. Prefill and caching

- Epoch AI (full, M; thinking off, small cached prefix) gives fitted TTFT values:
  - 50k input: 0.95-2.8 s.
  - 100k input: 1.3-3.9 s.
  - 200k input: 2.1-6.0 s.
  - Opus is the slowest model in that study, at about 26-46k tok/s prefill. GPT-5.6 and
    Sonnet 5 prefill at about 55-140k tok/s.
  - At 10k input, TTFT is about 0.6-2 s, but this value is extrapolated.
- Caching (snip, M): one arXiv study measured 13-31% lower TTFT across providers with
  10k-token prompts.
- Larger claims (snip, V): a 67-85% reduction for prompts above 100k tokens. These figures
  come from blogs and vendor claims.
- Anthropic (full, V): cache reads do not count toward the input-tokens-per-minute (ITPM)
  limit.

### A3. Expected wall time

**C** (computed by the investigator). Wall time = output tokens / speed + prefill. The
prefill is about 1 s for (a), 1-3 s for (b) and 2-6 s for (c).

| Request | 30 tok/s | 60 | 100 | 200 |
|---|---|---|---|---|
| (a) 15k in / 4k out | ~135 s | ~68 s | ~41 s | ~21 s |
| (b) 60k in / 6k out | ~202 s | ~102 s | ~62 s | ~32 s |
| (c) 200k in / 5k out | ~170 s | ~87 s | ~54 s | ~29 s |

Output decode is the main cost. Prefill adds only 1-6 s, even at 200k input.

### A4. Rate limits and parallelism

- Anthropic (full, V) standard limits for Opus 5.5, Sonnet 5.5 and Haiku 5.5:
  - Start tier: 4,000 RPM, 2M ITPM, 400k OTPM.
  - Build tier: 10,000 RPM, 5M ITPM, 1M OTPM.
  - Scale tier: 13,000 RPM, 10M ITPM, 2M OTPM.
  - New organizations start in an Evaluation tier with lower limits.
  - "Ramp limits" return 429 when usage rises sharply or when requests come in a burst of
    a few seconds. Anthropic says to ramp up by one step per minute.
  - Limits are enforced over short intervals, so 60 RPM can mean 1 request per second.
- OpenAI (snip): limits are per model and per tier (RPM and TPM). No official current GPT-6
  table was found. A forum post (not official) says GPT-5 Tier 1 rose to 500k TPM.
- Parallelism guidance (snip, V): Anthropic's multi-agent research post uses 3-5 parallel
  subagents, which cut research time by "up to 90%". Multi-agent runs use about 15x the
  tokens of a chat.
- **Inference**: at a concurrency of 2-8, Start-tier token limits do not bound a run.
  Evaluation-tier limits and ramp limits can.

### A5. Tail latency, timeouts and errors

- Tail (full, M): OpenRouter measured Claude Sonnet 4.5 on two providers over one day. p50
  was 6.3 s and 7.8 s. p99 was 77 s and 92 s. That is about 12 times the median.
- Blogs (snip) report p99 at 2-7 times p50 inside one size bucket.
- Timeouts (snip, V): Anthropic recommends streaming or the Batch API for requests longer
  than 10 minutes [13][14].
  - The SDKs reject non-streaming requests that they expect to exceed about 10 minutes.
  - The TypeScript SDK default timeout is 10 minutes. With a large `max_tokens`, the SDK
    calculates the timeout dynamically, up to about 60 minutes.
  - A timeout returns 504 `timeout_error`.
- Errors (snip): the Claude API status page showed about 99.0% uptime over 90 days
  (undated snapshot). Third-party trackers list several 529 `overloaded_error` incidents
  in 2026, lasting 1-6 h. No rate of 529 errors per request was found.

## Tolerated wait

Source: report 2, Part B. The label **full** is a full page read. The label **snip** is a
snippet or a secondary summary.

1. Nielsen (snip): 1 s keeps the flow of thought. 10 s is the limit of attention.
2. Pre-commit hooks (snip, practitioner blogs, no survey): a budget of about 3-10 s.
   Developers start to use `--no-verify` when a hook takes about 30 s.
3. Google SWE book, Ch. 20, on Tricorder (full):
   - IDE analysis must take less than 1 s, ideally less than 100 ms.
   - At code review, "there is time for analyses to run, even if they take several
     minutes," because authors wait for human reviewers.
   - Checks must have less than 10% effective false positives.
   - The Tricorder paper is a PDF that did not parse, so its own text was not read.
4. Google AutoCommenter (full): the target is sub-second latency in the IDE. In review,
   it runs on each snapshot, and a median of 2 s was acceptable there.
5. Fowler, CI (full): the "ten-minute build" for the commit stage. A slower second stage
   can take hours.
6. Uber uReview (full): a median of 4 min per commit in CI, so authors fix issues before
   human review. 65% of comments are addressed and 75% are rated useful.
7. AI review bots (snip, from Greptile, a competing vendor): Copilot about 30 s,
   CodeRabbit about 3.5 min, Greptile about 4.8 min.
8. ByteDance BitsAI-CR (full): no latency target. 9 of 12 interviewed developers wanted
   faster processing. Reasoning-first inference (31 s per sample) was rejected for
   production.
9. Google code review case study (snip): first human feedback takes a median of less than
   1 h for small changes. The full review takes a median of less than 4 h.
10. Meta (snip): stale = no action for 24 h. They track P75 time in review, which
    correlates with developer satisfaction.
11. Parnin (snip): after an interruption, programmers need 10-15 min to resume editing.
12. Google build-latency study, Jaspan & Green 2023 (snip): above a threshold, developers
    switch tasks. Predictability matters as much as speed. The exact threshold was not
    found.

The primary PDFs for the Parnin, Google case-study, Meta and Jaspan figures were not
opened, so those numbers rest on secondary summaries.

## Inferences of the investigators

This section is **Inference**. It is not evidence. The goals in [9-goals.md](9-goals.md)
use the local data in [7-saved-runs.md](7-saved-runs.md) for the final numbers.

### Size tiers (report 1, section e)

The ranges are for a pipeline with parallel discovery plus a verification step. Size
counts reviewable files after the exclusion filters.

1. **S: up to 5 files and 200 lines.** Covers about 60-70% of PRs (Graphite median 47
   lines; median 2-3 files). Target median 2-4 min, P95 8 min or less.
   - Evidence: Greptile small 1-2 min; uReview median 4 min; Bugbot P90 under 3 min;
     Cloudflare median 3:39.
2. **M: 6-30 files, up to 1,000 lines.** Target median 5-8 min, P95 15 min or less.
   - Evidence: Kuaishou 6.2 min median at about 8 files / 417 lines; Cloudflare P99
     10:21; Bugbot P95 13.3.
3. **L: 31-150 files, up to 5,000 lines.** Target median 10-20 min, P95 30 min or less.
   - Evidence: ultrareview 5-15 min; Anthropic Code Review about 20 min; JPHutchins
     multi-agent median 16.8 / p90 20.4; CodeRabbit P95 41.
4. **XL: above 150 files or 5,000 lines.** Set no latency target. Use a wall-clock budget
   (for example 45-60 min) and require an explicit opt-in. Report the result as partial
   coverage, not as a full pass.
   - Evidence: every vendor caps, samples, retries with less context, or skips at this
     size. CodeRabbit and ultrareview both cap at 500 files.

Verification time grows with the number of candidate findings, not with diff size. The
investigator suggests recording "time per verified finding" as a diagnostic metric. No
source uses it as a target.

### Per-request budget and latency classes (report 2, synthesis)

- **Per-request budget:**
  - **Verification** (15k in, 4k out): median 30-70 s on mid-tier and frontier models.
    Budget p95 at about 2-3 min.
  - **Discovery** (60-100k in, 6k out): median 45-110 s. Fast models take about 30 s.
    Models at about 55 tok/s take about 110 s. Budget p95 at 3-5 min.
  - **Sequential chain:** 4 rounds multiply the time by 4, so 3-7 min median.
  - **Timeout:** set it at 8-10 min. This sits under the SDK's 10-minute guard for
    non-streaming requests.
- **Latency classes:**
  - **Interactive wait: up to 1-2 min.** The developer watches the command and attention
    holds with progress output. Only one or two sequential request rounds fit.
  - **Coffee break: 2-10 min.** This matches the 10-minute commit build and bot medians of
    0.5-5 min. The developer probably switches task, with a 10-15 min cost to resume.
  - **Asynchronous: 10-60 min.** This is acceptable only when results arrive before human
    review (first feedback median less than 1 h).
- **Local CLI:** report 2 suggests a median of 3-5 min and a p95 of 10 min or less. The
  evidence for a blocking local command is anecdotal. It suggests developers tolerate less
  there than for an asynchronous bot.

## Not found

Merged from the three reports.

- A measured curve of AI review latency against files or lines from any vendor.
- Latency figures from Graphite, Sourcery, Ellipsis, Macroscope, cubic, Baz, Kodus, Bito,
  Korbit, Augment, Devin, Seer, Amazon Q/CodeGuru, Gemini, Jules or Codex.
- A status-page latency metric.
- Google AutoCommenter latency for code review. The paper states only a sub-second target
  for the IDE.
- LLM call counts per review in BitsAI-CR, uReview and Kuaishou.
- Latency data for Atlassian, Ericsson, Mozilla, Tencent or Meta. Report 1 did not search
  them by name. Report 2 found no data for Ericsson, Atlassian or Mozilla.
- Any published SLO/SLA, any target per file, per 100 lines or per finding, and any target
  per size bucket.
- A credible P90/P99 for PR files or lines.
- A study that links bot comment latency to whether comments are read or acted on, or a
  "comments after N minutes are ignored" threshold.
- The exact threshold in the Google build-latency study.
- The Tricorder paper's own runtime wording (the PDF did not parse).
- Measured TTFT with thinking on at 200k input, and a rate of 529 errors per request.
- An official GPT-6 rate-limit table, and Microsoft or DORA figures (not fetched).
- Not opened by report 1: the Google paper, the Bugbot size-limit source and the
  claude-code-action `action.yml`. Those numbers are snippet-level only.
- Unreadable or closed repositories: kodus-ai/kodus-ai (GitHub API returns 404),
  coderabbitai/ai-pr-reviewer (deleted, forks used), Sourcery (closed source).
- Not checked: Amp/Cody, goose/Continue and the gemini-cli code-review extension.
- Not verified: the Gito concurrency default (it is in the ai-microcore library) and the
  Shippie step cap (it is in the flue runtime).
- PR-Agent chunk parallelism comes from issue #3810. A grep of `pr_reviewer.py` returned
  nothing.
- Unconfirmed: the source of open-code-review issue #2113.

## Sources

Report 1 (latency against change size). Citations [1] to [11]. Report 1 gives some pages
only as a domain and path.

1. greptile.com/docs/developer-quick-reference
2. greptile.com/docs/code-review/review-tiers.md
3. cursor.com/blog/bugbot-updates-june-2026
4. Cursor forum thread 162451
5. Cursor forum thread 153402
6. uber.com/blog/ureview
7. https://arxiv.org/abs/2505.17928 (Kuaishou)
8. https://arxiv.org/abs/2503.17302 (Bugdar)
9. https://arxiv.org/abs/2501.15134 (BitsAI-CR)
10. graphite.com/research/median-pr_size
11. https://arxiv.org/abs/2608.13884 (vLLM/SGLang)

Report 3 (open projects). Citation [12] covers all URLs below.

12. Project code and issues:
    - https://github.com/The-PR-Agent/pr-agent/blob/main/pr_agent/settings/configuration.toml
    - https://github.com/The-PR-Agent/pr-agent/issues/3810
    - https://github.com/TypicalDefender/coreduck/blob/main/action.yml
    - https://github.com/TypicalDefender/coreduck/blob/main/src/review.ts
    - https://github.com/anthropics/claude-code-security-review/blob/main/claudecode/constants.py
    - https://github.com/anthropics/claude-code-security-review/blob/main/claudecode/findings_filter.py
    - https://github.com/anthropics/claude-code-security-review/blob/main/claudecode/github_action_audit.py
    - https://github.com/anthropics/claude-code-security-review/blob/main/action.yml
    - https://github.com/anthropics/claude-plugins-official/blob/main/plugins/code-review/commands/code-review.md
    - https://github.com/anthropics/claude-code-action/blob/main/action.yml
    - https://github.com/anthropics/claude-code-action/blob/main/examples/claude.yml
    - https://github.com/alibaba/open-code-review/blob/main/cmd/opencodereview/shared_flags.go
    - https://github.com/alibaba/open-code-review/blob/main/internal/config/template/effort.go
    - https://github.com/alibaba/open-code-review/blob/main/internal/agent/grouping.go
    - https://github.com/alibaba/open-code-review/blob/main/action.yml
    - https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/architecture.md
    - https://github.com/alibaba/open-code-review/issues/2113
    - https://github.com/Nayjest/Gito/blob/main/gito/core.py
    - https://github.com/Nayjest/Gito/blob/main/gito/project_config.py
    - https://github.com/mattzcarey/shippie/blob/main/src/workflows/review.ts
    - https://github.com/mattzcarey/shippie/blob/main/src/common/models.ts
    - https://github.com/openai/codex/blob/main/codex-rs/core/src/tasks/review.rs
    - https://github.com/google-github-actions/run-gemini-cli/blob/main/examples/workflows/pr-review/gemini-review.yml

Report 2 (request time and tolerated wait). The report names its sources but gives no
URLs. It names: Artificial Analysis model pages and methodology page, OpenRouter,
Epoch AI, Anthropic rate-limit and timeout docs [13][14], Nielsen, Google SWE book Ch. 20,
Google AutoCommenter, Fowler on CI, Uber uReview, Greptile, ByteDance BitsAI-CR, Meta,
Parnin and Jaspan & Green 2023.

13. Anthropic rate-limit and timeout documentation (no URL in the report)
14. Anthropic Batch API and streaming guidance (no URL in the report)
