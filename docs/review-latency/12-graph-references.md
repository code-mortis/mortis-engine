# Code graph references

This file records public evidence on how other tools and published research use a code
graph, a repo map or program structure together with an LLM. It shows what that use does
to tokens, time and quality. It does not describe this engine.

Evidence status: **Reported**. Two investigations read public sources on 2026-12-12. Page
fetches pass through a summarizer, so quotes are close to the source but are not raw text.
Most numbers are vendor or author self-measurements. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **S**: page or source read in full (report 1).
- **full**: full text read (report 2). For Kuaishou, about the first 2/3.
- **snip**: search snippet or abstract only.

Report 1 covers tools. Report 2 covers published research. Report 1 did not read the
RepoGraph, Agentless or LocAgent papers in full. Report 2 did not do a full-text check on
most "snip" rows.

## Summary

- A graph used as an optional tool of the agent adds turns and tokens. A graph used for
  deterministic slicing and relationship questions (callers, impact) saves tokens.
- For review, the diff alone is too little. A change-anchored data-flow slice is best.
  Kuaishou: key bug inclusion 23.7 for the diff against 37.0 to 39.3 for slices.
- Flat extra context next to the diff often lowers quality. In RepoGraph, 2 hops are worse
  than 1 hop, at 4.5 times the tokens.
- Measured savings: Codebase-Memory about 10 times fewer tokens and 2.1 times fewer tool
  calls, with 9 points lower quality. code-review-graph 6.65 times fewer tokens than a
  top-3 grep baseline.
- Grounding verification in deterministic facts removed 94 to 98% of false positives,
  against 26 to 52% for a plain prompt, in one study of static-analysis alarms (Tencent).
- Counter-evidence: several tools moved from prefetched context to agent loops and report
  better quality. Cody, Cline and Claude Code dropped indexes.
- Call graphs are incomplete (PyCG recall 69.9%), so a missing edge proves nothing.
- Not found: any reviewer that closes a finding from a graph fact with no model call, any
  tool that deduplicates findings by symbol identity, any measured miss rate for review
  depth chosen by risk.

## Tools that use a graph or an index with an LLM

Source: report 1, section (a). Labels: S read in full, snip snippet only, V vendor claim,
T third-party measurement.

| Tool | Graph content | How built | How the LLM uses it | Measured effect |
|---|---|---|---|---|
| Aider repo map (S: [blog](https://aider.chat/2023/10/22/repomap.html), [repomap.py](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py)) | File→file edges through def/ref identifiers | tree-sitter tag queries. Per-file cache keyed by mtime | PageRank personalized to chat files and mentioned identifiers. Binary search fits the map into `--map-tokens` (1k by default). Signatures only | None published |
| Greptile (S: [docs](https://www.greptile.com/docs/how-greptile-works/graph-based-codebase-context), [v3](https://www.greptile.com/blog/greptile-v3-agentic-code-review)) | Dirs, files, functions, classes, variables. Calls, imports, usage | Parsed at repo add | v2 was a fixed pipeline. v3 is an agent loop with search tools that follows nested calls | V: action rate 34.75%→59.24%. About 3x more context tokens. About 75% lower inference cost from cache hits |
| CodeRabbit (S: [blog](https://www.coderabbit.ai/blog/how-coderabbit-delivers-accurate-ai-code-reviews-on-massive-codebases). snip: [docs](https://docs.coderabbit.ai/integrations/code-graph-analysis)) | Definitions and references, plus co-change from commit history | Built per review. Embeddings of functions, tests and past PRs | Prefetches definition, reference and related files. Agents run grep/ast-grep checks in a sandbox before they post | No numbers |
| Cursor ([semsearch](https://cursor.com/blog/semsearch) S. [indexing](https://cursor.com/blog/secure-codebase-indexing) snip) | Embedding chunks | Merkle-tree sync. Simhash reuse of a teammate's index | Semantic search tool next to grep | V: +12.5% answer accuracy. +2.6% code retention on repos with 1,000+ files. Time to first query from hours to seconds |
| Cursor Bugbot (S: [blog](https://cursor.com/blog/building-bugbot)) | None stated | n/a | v1: 8 parallel passes, majority vote, validator model, dedup against prior runs. Then fully agentic with dynamic retrieval | V: resolution rate 52%→70%+ |
| Sourcegraph Cody (S: [blog](https://sourcegraph.com/blog/how-cody-understands-your-codebase)) | Search index. SCIP for navigation | Trigram/BM25. Embeddings were dropped | Search → global rank → top-N snippets | Embeddings were dropped for privacy, admin cost and scale |
| Copilot code review (S: [blog](https://blog.github.com/ai-and-ml/github-copilot/60-million-copilot-code-reviews-and-counting/), [adaptive](https://blog.github.com/changelog/2026-11-17-copilot-code-review-adaptive-effort-secret-detection-and-more/)) | Not disclosed | n/a | Agentic exploration. A review plan for long PRs. Adaptive effort (Lite/Balanced/Max) by "complexity and risk" | V: +8.1% positive feedback. A stronger model gave +6% feedback at +16% latency |
| Claude Code / Cline (snip: [Cline](https://cline.bot/blog/why-cline-doesnt-index-your-codebase-and-why-thats-a-good-thing)) | None by default. Optional LSP plugins ([docs](https://code.claude.com/docs/en/plugins/code-intelligence)) | n/a | grep, glob and read in an agent loop | Claude Code dropped an early embedding index (snip, secondary sources) |
| Augment (S: [review blog](https://augmentcode.com/blog/how-we-built-high-quality-ai-code-review-agent)) | Semantic context engine | Not disclosed | Diff and comments are injected deterministically. Context engine is called as a tool | V: F1 53.8% on 10 PRs. 30–32% fewer tokens than Claude Code (snip) |
| Windsurf/Devin SWE-grep (S: [blog](https://cognition.com/blog/swe-grep)) | None (grep/read/glob) | RL-trained subagent | Up to 8 parallel calls × 4 turns | V: agentic search "commonly 10–20 serial turns". Over 60% of the first turn goes to retrieval |
| Serena (S: [README](https://github.com/oraios/serena)) | LSP symbols and references | Language servers | MCP symbol tools | Qualitative claims only |
| code-review-graph (S: [README](https://github.com/tirth8205/code-review-graph)) | Functions, classes, imports, calls, inheritance, tests. Edges carry confidence tiers | tree-sitter → SQLite. SHA-256 incremental | Blast radius plus risk score. Minimal slice | Self-measured: 6.65x median fewer tokens than a top-3-grep baseline. Impact precision 0.546 |
| Codebase-Memory (S: [paper](https://arxiv.org/html/2603.27277v1)) | Typed graph: calls, imports, tests, co-change, Louvain communities | tree-sitter, 66 languages. Django in 6 s. Incremental in 1.2 s | 14 MCP tools | Authors: quality 0.83 vs 0.92 for a file explorer. About 1k vs 10k tokens. 2.3 vs 4.8 tool calls |
| Glean (S: [Meta](https://engineering.fb.com/2024/12/19/developer-tools/glean-open-source-code-indexing/)) | Per-language fact schemas | Indexers. Stacked immutable databases. Cost is O(changes) to O(fanout) | "Diff sketches" (new classes, removed methods, new call sites) feed lint rules and review navigation | Lookups take about 1 ms |
| stack-graphs (S: [repo](https://github.com/github/stack-graphs)) | Name resolution | Incremental, needs no build | n/a | **Archived on 9 Sep 2025** |
| open-code-review (S: [README](https://github.com/alibaba/open-code-review)) | No call graph | n/a | Deterministic file selection and filtering. Related files bundled into isolated sub-agents | Values exist only in an image |
| pr-agent (S: [docs](https://github.com/qodo-ai/pr-agent/blob/main/docs/docs/core-abilities/dynamic_context.md)) | None | n/a | Context grows up to the enclosing function or class. Cap of 10 lines before the hunk, 1 line after | Rationale only |

## Research on program structure with LLMs

Source: report 2, section (a). Labels in the last column: full text read, or snip
(abstract or search snippets only). All numbers are as the authors report them.

| System | Structural artifact | How the LLM uses it | Effect on tokens, turns, latency, cost | Effect on quality | URL | Read |
|---|---|---|---|---|---|---|
| Kuaishou defect-focused CR | AST, data-flow and control-flow slices: Diff, Parent Function, Left Flow (L-values), Full Flow (+R-values, callee signatures) | One slice per change, with Reviewer, Meta-Reviewer and Validator roles. Comments are scored 1–7 for nitpick, fake and severity, then Top-5 are kept | No token, latency or cost numbers | KBI (key bug inclusion): Diff 23.7, Parent 31.9, Left 37.0, Full 39.3. With Validator: Left 20.0/CPI 22.1 > Full 20.0/21.0 > Diff 11.1/10.5. Full Flow loses to Left Flow after filtering ("distraction"). Each slice finds unique bugs | https://arxiv.org/abs/2505.17928 | full |
| RepoGraph | Line-level def/ref graph with invoke and contain edges. About 1.4k nodes and 26k edges per repo | k-hop ego-graph, flattened into the prompt or exposed as a tool | +$0.04–0.16 per task, +5–30% tokens. 1-hop flattened = 2.3k tokens; 2-hop = 10.5k tokens and lower quality | +2.0 to +2.7 pts resolve rate. File localization +5.6 to +6.7 pts. 2-hop flattened: 26.0% vs. 29.7% for 1-hop | https://arxiv.org/abs/2410.14684 | full |
| Agentless | Repo tree → file skeletons (signatures) → edit lines | Fixed hierarchical localization, no agent loop | $0.70 per issue vs. about $2.5 for SWE-agent | 32% on SWE-bench Lite, best open-source result at the time | https://arxiv.org/abs/2407.01489 | snip |
| AutoCodeRover | AST-level class and method search APIs | Agent with structure-aware tools | 37k tokens, 195 s, $0.43 per task vs. 245k tokens and $2.51 for SWE-agent | 19% (later 37% on Lite) | https://arxiv.org/abs/2404.05427 | snip |
| LocAgent | Heterogeneous graph: files, classes, functions, imports, invokes, inheritance | Graph traversal tools | Fine-tuned 32B model: about 86% lower cost than proprietary models | File localization up to 92.7% | https://arxiv.org/abs/2503.09089 | snip |
| CGM | Function and file graph | Adapter puts graph structure into attention. Agentless graph-RAG pipeline | Not found | 43.0% on Lite with an open 72B model | https://arxiv.org/abs/2505.16901 | snip |
| KGCompass | Knowledge graph that links issues and PRs to code | Multi-hop candidates, then a single LLM | $0.20 per repair | 45.7% (58.3% with Claude-4). 69.7% of bug functions need multi-hop | https://arxiv.org/abs/2503.21710 | snip |
| CodexGraph | Graph database | LLM writes Cypher queries | Not found | On SWE-bench, a single query beat multiple queries: 22.96 vs. 17.90 | https://arxiv.org/abs/2408.03910 | snip |
| Meta-RAG | Hierarchical natural-language code summaries | LLM routes through the summaries | Codebase text is 79.8% smaller | File 84.7%, function 53.0% on Lite | https://arxiv.org/abs/2508.02611 | snip |
| OrcaLoca | Distance-aware context pruning | Agent | Not found | Function match 65.3% | https://arxiv.org/abs/2502.00350 | snip |
| RANGER | Repository knowledge graph | Cypher for entity queries, MCTS for natural-language queries | MCTS adds latency (authors' own limitation) | Beats embedding retrieval | https://arxiv.org/abs/2509.25257 | snip |
| AACR-Bench | No context / BM25 / embedding / agent retrieval | Review | Agent posts 0.09–0.15 comments per patch vs. 0.9–2.5 for the others | Agent precision is higher (Claude 8.7→39.9%) but recall falls (42.9→10.1%). BM25 and embedding retrieval give mixed results, model by model | https://arxiv.org/abs/2601.19494 | full |
| SWE-PRBench | AST function extraction plus import-graph context layers, 2.0k→2.5k tokens | Flat context added next to the diff | Same budget | Diff-only scored best for all 8 models (Sonnet 0.190→0.122). Contextual-issue score fell by half | https://arxiv.org/abs/2603.26130 | full |
| SWR-Bench | Full project context | Aggregation of several independent reviews | More calls | F1 up to +43.7% | https://arxiv.org/abs/2509.01494 | snip |
| BitsAI-CR (ByteDance) | 219-rule taxonomy | RuleChecker LLM → ReviewFilter LLM | Not found | Precision 75% (aggregator figure). Go outdated rate 26.7% | https://arxiv.org/abs/2501.15134 | snip |
| Tencent false-alarm study | Static-analysis path constraints (LLM4PFA) vs. sink-neighbourhood context (LLM4SA) | Verifies analyzer alarms, majority of 3 | LLM4PFA: 16 s, $0.006–0.12 per alarm. LLM4SA: 60 s. Basic prompt: 2 s | Basic prompt removes 26–52% of FPs. LLM4PFA removes 94–98% of FPs, recall 0.79–0.88 | https://arxiv.org/abs/2601.18844 | full |
| LLM4PFA | Path feasibility | Agent plus constraints | Not found | Removes 72–96% of FPs, recall 0.93 | https://arxiv.org/abs/2506.10322 | snip |
| RepoAudit | Demand-driven data-flow exploration, path-condition validator | Agent | $2.54 and 0.44 h per project | Precision 78–88%. 174 of 185 new bugs confirmed | https://arxiv.org/abs/2501.18160 | snip |
| LLift | UBITect output | LLM resolves the inconclusive 40% of warnings | 818 cases | 26 flagged, 13 real (about 50%) | https://arxiv.org/abs/2308.00245 | snip |
| IRIS | CodeQL | LLM infers taint specifications, CodeQL runs the query | Not found | 55 vs. 27 vulnerabilities found. False discovery rate 84.8% (−5 pts) | https://arxiv.org/abs/2405.17238 | snip |
| LLMDFA | Source/sink → data-flow summaries → path feasibility (scripts) | Task split into steps | Not found | Precision 87.1%, recall 80.8% vs. CodeFuseQuery 74.6% / 60.2% | https://arxiv.org/abs/2402.10754 | snip |
| Agentic Code Reasoning | None (bash exploration) | Single call vs. agent, with a "semi-formal certificate" | Agent: 20–43 steps vs. 1 | Patch equivalence (Opus): single call + file 87.5%, agent 87.0%, agent + certificate 93.0%. Fault localization: agent +5–8 pts Top-5 | https://arxiv.org/abs/2603.01896 | full |
| Long-context limits | n/a | 64k tokens in one call vs. a short-step agent | Successful agent runs stay under 20–30k tokens | Single call at 64k: 7% / 0% | https://arxiv.org/abs/2602.16069 | snip |
| Prompt caching | Shared prefix | Cache the stable prefix | Cost −41 to −80%, TTFT −13 to −31%. Full-context caching can add latency | n/a | https://arxiv.org/abs/2601.06007 | snip |
| Predictive test selection (Meta) | Build-dependency reachability plus an ML model | Selection analogy | About 1/3 of tests, half the infrastructure cost | Catches >99.9% of faulty changes, >95% of failures | https://arxiv.org/abs/1810.05286 | snip |
| PyCG / Jarvis | Python call graph | n/a | n/a | PyCG precision 99.2%, recall only 69.9% | https://arxiv.org/abs/2103.00587 | snip |

## Patterns

Source: report 1, section (b). Each pattern lists who does it and how strong the evidence
is, in the words of the report.

1. **Deterministic prefetch before the first call.**
   - Who: CodeRabbit (definition, reference and co-change files) and Augment (diff
     injected). Cloudflare writes per-file patch files and one shared context file
     ([S](https://blog.cloudflare.com/ai-code-review)).
   - Counter-trend: Greptile v3, Bugbot and cubic moved to agent pull, and their quality
     rose (V).
   - Evidence: mixed.
2. **Symbol slices instead of whole files.**
   - Who: Aider sends signatures only (S). repomix `--compress` claims about 70% fewer
     tokens (snip, no method shown). Agentless localizes file → class/function → line on
     a repo skeleton, at $0.34 per issue (snip). pr-agent extends to the enclosing
     function (S).
   - Evidence: moderate.
3. **Grouping by dependency cluster.**
   - Who: open-code-review bundles related files (S). Codebase-Memory has Louvain
     communities (S).
   - Evidence: the investigator found no measured gain.
4. **Risk triage.**
   - Who: Cloudflare uses trivial, lite and full tiers by line and file count, with forced
     full review for security paths. Cost per tier: $0.20, $0.67 and $1.68 (S, V).
     Copilot uses Adaptive effort (S). code-review-graph computes a risk score (S).
   - None of these uses fan-in or public API, as far as the sources say.
5. **Shared cached prefix.**
   - Who: Cloudflare reports an 85.7% cache hit rate (S). Greptile reports about 90%
     (snip) and 75% lower cost (S). cubic uses caching to pay for overlapping micro-agent
     context (S).
   - Anthropic pricing ([S](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)):
     reads cost 0.1x of base input (0.05x on Opus/Sonnet 5.5). Writes cost 1.25x. There
     are at most 4 breakpoints.
   - **A parallel request cannot hit a cache entry until the first response starts.**
     Warm the cache first.
6. **Verification by graph facts.**
   - Closest examples: CodeRabbit runs agent-written grep/ast-grep checks (S). Glean diff
     sketches feed static lint rules (S).
   - The investigator found no reviewer that closes a finding from a graph fact without a
     model call.
7. **Dedup by symbol identity.**
   - Not found. Bugbot clusters findings by similarity and dedups against prior runs. It
     does not use symbol identity (S).

## Techniques for discovery and for verification

Source: report 2, section (b). The evidence for each item is named in the item.

### Discovery stage

1. **Pre-assemble a data-flow slice for each changed function.** This replaces the rounds
   in which the model asks for more source. Use Left Flow plus callee signatures, not
   2-hop graphs. Evidence: Kuaishou (KBI 24→37%, CPI about 2x after filtering) and
   RepoGraph (1-hop beats 2-hop by 3.7 pts at 1/4.5 of the tokens).
2. **Inline signatures and skeletons, not whole files.** Agentless and AutoCodeRover show
   3–6x fewer tokens than exploring agents, with equal or better results.
3. **Keep a one-shot, bounded query tool for the residual cases.** CodexGraph found that a
   single query beat several queries.
4. **Decide review depth by reachability, risk and churn.** Meta's test selection is the
   analogue: about 1/3 of the work for >99.9% catch. The investigator found no published
   miss rate for LLM review that uses this approach.
5. **Run several cheap, independent passes, then aggregate.** SWR-Bench reports F1 up to
   +43.7%. Kuaishou shows that each slice type finds unique bugs.
6. **Cache the stable prefix.** Put the instructions, then the shared slice, first. This
   cuts cost by 41–80%.

### Verification stage

1. **Ground each candidate in deterministic facts.** These are path constraints, def-use,
   callers and callees. Evidence: Tencent LLM4PFA removes 94–98% of FPs vs. 26–52% for a
   plain prompt, at about $0.006 per alarm.
2. **Decompose verification into checks.** First locate the source and sink, then
   summarize the data flow, then test feasibility. LLMDFA improves F1 by 0.12–0.35.
3. **Require a structured certificate** (premises, traced path, conclusion). This gave +6
   to +7 pts in patch equivalence.
4. **Send a slice, not the whole file.** Single call + file context was within 0.5 pts of
   an agent with about 20 steps.
5. **Group candidates by program element.** This lets one call share one slice and cache
   prefix. This is an inference; the investigator found no paper that measures it
   directly.
6. **Use a cheap rule or model first.** Escalate only the survivors (the BitsAI-CR
   two-stage design). The investigator found no published cost split for it.

## How much context is best for a review

Source: report 2, section (c).

- The diff alone is too little. Kuaishou measured KBI 24% for the diff vs. 37–39% for
  slices.
- Adding flat context next to the diff often hurts. This held for whole files and
  repositories (AACR-Bench: recall falls as scope grows, for all non-agent methods). It
  also held for structured AST and import layers (SWE-PRBench), even at about 500 extra
  tokens. SWE-PRBench blames attention dilution away from the changed lines, not the
  token count.
- The evidence favours a minimal, change-anchored data-flow slice.
- Clearly mark which lines changed. Kuaishou's inline line labels raised
  line-localization success to 91%.
- Go no further than 1 hop. Successful runs stay under about 20–30k tokens.

Limit stated by the investigator: SWE-PRBench uses very small budgets (2.0–2.5k tokens),
so its result applies to flat structured layers, not to slices in general.

## Savings and counter-evidence

Sources: report 1, section (c), and report 2, section (d).

### Savings (report 1)

- Codebase-Memory: 10x fewer tokens and 2.1x fewer tool calls, but 9 points lower
  quality (S).
- code-review-graph: 6.65x fewer tokens than grep top-3 (S). Its 63x figure compares
  against the whole corpus, which the README calls an upper bound.
- Augment: 30–32% fewer tokens (V, snip).
- Cloudflare: median review 3m39s, $0.98 median cost (S).

### Counter-evidence (report 1)

- PipesHub (S, [link](https://pipeshub.com/blog/code-graph-benchmark)): graph tools did
  not significantly improve SWE-bench localization (89.7%→90.3%, p=0.80). Prompt tokens
  rose 44% and time rose 51%.
- JioHotstar (S via
  [InfoQ](https://www.infoq.com/news/2026/11/jiohotstar-codingagent-retrieval/)):
  retrieval layers "did not consistently" cut tokens. Agents preferred text search and
  symbol lookup.
- BLAgent (snip): LocAgent's unbounded graph traversal hit timeouts and token limits.
- Greptile v3 used 3x more tokens for better quality.
- Cody, Cline and Claude Code (Cody S, the others snip) dropped embeddings or indexes for
  search.
- Pattern in the evidence: graphs as *optional agent tools* add turns and tokens. Graphs
  used for *deterministic slicing and relationship questions* (callers, impact) save
  tokens.

### Counter-evidence and failure modes (report 2)

- **Agents can still win.** Agentic exploration beat single-shot by 5–8 pts on fault
  localization (Agentic Code Reasoning). Agents also gave the highest precision on
  AACR-Bench, at a large recall cost.
- **Gains are small for the cost.** RepoGraph adds only about 2 pts and raises cost.
- **Call graphs are incomplete.** PyCG misses about 30% of Python call edges. Static
  offline graphs go stale on fast-changing code (RANGER's own limitation).
- **More hops can mislead.** 2-hop flattened graph text lowered RepoGraph's results.
- **Recall stays limited.** LLM false-positive filters leave recall at 0.75–0.88, below
  the 0.9 that industry expects (Tencent).
- **Prompt injection is a risk.** Comment-based injection did not degrade security
  detection in one study (https://arxiv.org/abs/2602.16741). Bias injection through PR
  metadata did manipulate review (https://arxiv.org/abs/2603.18740). Treat identifiers
  and comments from the graph as data.

## Inferences of the investigators

This section is inference, not evidence. The proposals for this engine are in
[6-proposals.md](6-proposals.md) and use the measured data in
[11-source-requests.md](11-source-requests.md).

### Shortlist (report 1, section (d))

1. **One deterministic context packet per changed unit.** It holds the changed symbol
   body, the signatures of callees and callers ranked Aider-style, and the linked tests.
   It is assembled before the first discovery request and replaces most of the up-to-4
   follow-up rounds. Needs: reference/call level, with an import-level fallback.
2. **Cluster batches with one cached prefix per cluster.** Discovery and every assessment
   request in a cluster share the prefix, and only the finding varies at the end. Warm
   the cache with one request before you fan out. Needs: file/import level.
3. **Symbol slices in assessment instead of whole file plus diff.** Attach the slice for
   the finding's symbol and its neighbours. This should reduce the roughly 40% of
   requests that ask for more files. Needs: symbol/definition level.
4. **Graph-metric triage of review depth.** Skip or use lite review for generated files,
   docs and units with no inbound references. Use deep review for high fan-in, exported
   API and security paths. Needs: import level plus symbol level.
5. **Graph-fact pre-checks and dedup.** Answer "is X defined / who calls X / is X tested"
   from the graph. Attach these facts to the request, or reject findings that contradict
   a resolved fact. Treat unresolved or ambiguous edges as unknown, not as proof. Dedup
   findings by (symbol ID, category). Needs: reference level, plus definition level for
   dedup.

### Proposed pipeline (report 2, section (e))

Deterministic steps:

- Diff → changed symbols.
- Graph slice for each symbol: the def-use chain inside the function, 1-hop callers and
  callees as signatures, and the related tests.
- Risk and reachability score, which selects the review depth (skip, light or deep).
- Grouping of units that share a slice.
- Before verification: deduplicate candidates by symbol and line, and check cheap facts
  deterministically (is the symbol reachable, does the path exist, is the null checked
  upstream).

LLM steps:

- One discovery call for each slice group, with no exploration rounds. A bounded tool call
  is allowed only when the slice says that a fact is unresolved.
- Optionally a second, independent pass for deep-tier units only.
- One verification call for each symbol cluster. It gets the slice and the candidates, and
  it must return a certificate.
- An agent fallback only for unresolved or high-severity candidates.

Expected direction of change:

- Sequential steps: from up to 4 discovery rounds + verification to about 2 waves.
- LLM calls: fewer (clusters instead of single candidates, and low-risk units skipped).
- Input tokens: much lower (slices instead of files, plus a cached prefix).
- Precision: probably the same or higher.
- Recall: at risk where the graph is incomplete. Keep the fallback and measure it.

## Not found

Report 1, section (e):

- **Not covered (not researched):** internals of Zed, JetBrains AI, Continue, Roo,
  DeepWiki, Potpie, Blar, code-graph-rag and Amp. Details of Kythe, SCIP, ast-grep and
  universal-ctags.
- **Searched but nothing concrete:** Graphite, Ellipsis, Sourcery, Korbit, Bito and Kodus.
- **Snippets only:** Macroscope, Baz and Qodo. They describe AST graphs and impact
  analysis but publish no detail.
- **Not found:** any published A/B test of graph prefetch vs agent loop for code review
  latency. Any vendor that uses fan-in for triage. Any vendor that dedups findings by
  symbol identity.

Report 2, section (f):

- The token or latency cost of slicing in the Kuaishou paper.
- Measured miss rates when review is skipped by risk.
- Any study that measures how clustering verification calls changes cost.
- The details of HCGS.
- Meta's or Google's published numbers for LLM triage of static-analysis findings. The
  nearest is Meta's JiTTests blog: 60% true positives with an LLM judge.
- Studies of prompt injection through identifiers.
- Graph build-cost numbers, apart from RepoGraph saying that building is "a little long".
- Tencent, Ericsson and Mozilla review experience reports with context ablations.

Closing caveats of the reports:

- Report 1: it did not read the RepoGraph, Agentless or LocAgent papers in full. Most
  numbers are vendor or author self-measurements that nobody else has checked.
- Report 2: it did not do a full-text check on most "snip" rows. Paper versions disagree
  on some numbers (IRIS, LLift, KGCompass). SWE-PRBench uses very small budgets (2.0–2.5k
  tokens), so its result applies to flat structured layers, not to slices in general.

## Sources

### Report 1 (tools)

- https://aider.chat/2023/10/22/repomap.html
- https://github.com/Aider-AI/aider/blob/main/aider/repomap.py
- https://www.greptile.com/docs/how-greptile-works/graph-based-codebase-context
- https://www.greptile.com/blog/greptile-v3-agentic-code-review
- https://www.coderabbit.ai/blog/how-coderabbit-delivers-accurate-ai-code-reviews-on-massive-codebases
- https://docs.coderabbit.ai/integrations/code-graph-analysis
- https://cursor.com/blog/semsearch
- https://cursor.com/blog/secure-codebase-indexing
- https://cursor.com/blog/building-bugbot
- https://sourcegraph.com/blog/how-cody-understands-your-codebase
- https://blog.github.com/ai-and-ml/github-copilot/60-million-copilot-code-reviews-and-counting/
- https://blog.github.com/changelog/2026-11-17-copilot-code-review-adaptive-effort-secret-detection-and-more/
- https://cline.bot/blog/why-cline-doesnt-index-your-codebase-and-why-thats-a-good-thing
- https://code.claude.com/docs/en/plugins/code-intelligence
- https://augmentcode.com/blog/how-we-built-high-quality-ai-code-review-agent
- https://cognition.com/blog/swe-grep
- https://github.com/oraios/serena
- https://github.com/tirth8205/code-review-graph
- https://arxiv.org/html/2603.27277v1
- https://engineering.fb.com/2024/12/19/developer-tools/glean-open-source-code-indexing/
- https://github.com/github/stack-graphs
- https://github.com/alibaba/open-code-review
- https://github.com/qodo-ai/pr-agent/blob/main/docs/docs/core-abilities/dynamic_context.md
- https://blog.cloudflare.com/ai-code-review
- https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- https://pipeshub.com/blog/code-graph-benchmark
- https://www.infoq.com/news/2026/11/jiohotstar-codingagent-retrieval/

### Report 2 (research)

- https://arxiv.org/abs/2505.17928
- https://arxiv.org/abs/2410.14684
- https://arxiv.org/abs/2407.01489
- https://arxiv.org/abs/2404.05427
- https://arxiv.org/abs/2503.09089
- https://arxiv.org/abs/2505.16901
- https://arxiv.org/abs/2503.21710
- https://arxiv.org/abs/2408.03910
- https://arxiv.org/abs/2508.02611
- https://arxiv.org/abs/2502.00350
- https://arxiv.org/abs/2509.25257
- https://arxiv.org/abs/2601.19494
- https://arxiv.org/abs/2603.26130
- https://arxiv.org/abs/2509.01494
- https://arxiv.org/abs/2501.15134
- https://arxiv.org/abs/2601.18844
- https://arxiv.org/abs/2506.10322
- https://arxiv.org/abs/2501.18160
- https://arxiv.org/abs/2308.00245
- https://arxiv.org/abs/2405.17238
- https://arxiv.org/abs/2402.10754
- https://arxiv.org/abs/2603.01896
- https://arxiv.org/abs/2602.16069
- https://arxiv.org/abs/2601.06007
- https://arxiv.org/abs/1810.05286
- https://arxiv.org/abs/2103.00587
- https://arxiv.org/abs/2602.16741
- https://arxiv.org/abs/2603.18740
