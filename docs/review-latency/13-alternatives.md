# Alternative review approaches

This file compares the review techniques of the engine with the techniques that other
tools and published research use and the engine does not. For each alternative it gives
the measured effect on quality, time and tokens, the result of the local benchmark if one
exists, and the fit with the engine. It then describes combinations.

**These are findings and candidates. There is no plan.** The candidates in this file are
not in [6-proposals.md](6-proposals.md). Every effect on the engine is an estimate until it
is measured.

Evidence status: this file is a synthesis. The evidence is in six files:

| File | Content |
| --- | --- |
| [14-tested-variants.md](14-tested-variants.md) | The variants that the companion benchmarks project measured, the noise, and the position against other tools |
| [15-review-products.md](15-review-products.md) | Products and open reviewers: design, time and price |
| [16-pipeline-research.md](16-pipeline-research.md) | Research on passes, agents, models, verifiers, effort and company pipelines |
| [17-analysis-hybrids.md](17-analysis-hybrids.md) | Analyzer findings as candidates, reduction of the change, depth by risk, the unit of review |
| [18-execution-verification.md](18-execution-verification.md) | Verification by execution, and the substitutes with no execution |
| [19-cost-latency.md](19-cost-latency.md) | Tokens and cost of a review, cache rules, effort, faster inference |

- Statements about the engine are **Reported** by one read-only investigation of the
  source, except the lines marked **Checked**, which the coordinator read.
- Estimates for the engine are **Inference**, with the arithmetic shown.
- The labels of public evidence (V, T, P, S, R) are defined in the six files. Most product
  numbers are vendor claims.

## Summary

1. **Time.** Other tools produce less output for one review, in fewer sequential steps.
   One PR of the engine's Martian run used 84k output tokens. The one company that
   publishes tokens used about 16k for a review, at a median of 3 minutes 39 seconds.
2. **Quality.** The engine has Core F1 53.1 on the Martian set. Three tools have 61 to 64.
   None of the three publishes time, tokens or model for a review.
3. **More discovery work gives little.** More passes, more agents and more models gave
   +2.4 to +8.6 recall points at 2.5 to 5.4 times the cost. Most of these gains are inside
   the noise of the local benchmark. Narrow forms of these were tested here with no gain.
4. **No evidence supports the replacement of the second pass.** The published sequential
   loop of the same kind lowers the signal. The engine's pass raised recall and precision.
5. **The alternatives with the best evidence are in verification and transport.** They are
   independent verifiers, a lower effort for assessment, a deterministic check as the
   decider, a cache that the fan-out can use, and review depth by risk with safe rules.
   Most of them are already proposals. The public evidence makes them more specific.
6. **Seven candidates are new**: a faster inference mode on the longest chain, a pass over
   all candidates after independent assessment, claims that a tool can check, reduction of
   moves and refactorings, filters learned from triage, candidates from trusted rules, and
   a reproduction test that is written and not run.
7. **Execution conflicts with the invariant**, and its gain has a limit: about 18% of human
   review comments could become a test.
8. **The largest recoverable loss that the local data shows is in assessment.** With the
   second pass, 13 to 15 golden defects are next to a rejected or uncertain candidate, on a
   set of 126.
9. **With all the steps of the ladder below, the ideal time of the cancelled run is about
   11 to 14 minutes**, against 170 to 190 minutes projected today. Two of the steps can
   change quality and one raises the price.

## What the engine uses today

Paths are relative to `src/mortis_engine/`. The code is the same at commit `6986cb4` and at
the current head, which changed documents only.

| Stage | Technique today | Not present |
| --- | --- | --- |
| Scope | File policy with mandatory and default exclusions. Incremental reuse for each file, in commits mode. A preview with no provider call | A risk score or a depth for each file. Detection of moved blocks or refactorings |
| Units | A file's source cut at `max_unit_bytes`, at line boundaries, with the diff of those lines. Batches of up to 96 KiB | Units cut by syntax |
| Context | The unit source, the diff, rules for each path, `background` text. Callers only for deleted or renamed paths (`review/planning.py:407-417`, **Checked**). The optional graph adds whole neighbor files ([10-code-graph.md](10-code-graph.md)) | Resolved definitions, callers of changed functions, types. Output of a linter or analyzer |
| Discovery | One general prompt for each batch. Two tools: `read_source` and `search_source`. Source rounds by effort: 1, 2 or 4 (`review/engine.py:35`, **Checked**). A second pass on units with a candidate | Specialist prompts. More than one pass at the same time. A vote. More than one model |
| Candidate | Path, lines, content, category and severity (`review/contracts.py:12-18`), with the unit key, trigger, consequence and evidence (`review/engine.py:80-85`). Both **Checked** | A confidence value. No field with that name exists in `review/` (**Checked** by search) |
| Assessment | One request for each candidate, up to 3 rounds. Output: verdict first, then relationship, explanation, cause, trigger, consequence, history explanation, changed conditions (`review/workflow_contracts.py:58-70`, **Checked**). A refute request only with `low_noise` | A judge for several candidates. A rank. A cheaper model or a lower effort for the stage |
| Checks | Citation ranges, quotes built from the real lines, downgrade of an unsupported confirmation, a syntax check of a Python suggestion | A deterministic fact as the decider. A check before the request |
| Memory | Earlier findings and candidates go to assessment. Triage decisions change the status of a finding | Any learning from triage. Triage never reaches discovery or a prompt |
| Execution | None. The parser container has no network and reads source from stdin | Tests, builds, linters, type checkers |
| Transport | One model, one effort and one connection for all stages. No streaming. `concurrency` of 1 to 8 | A model, an effort or a speed for a stage |

## The engine against other tools

| | Engine | Other tools |
| --- | --- | --- |
| Core F1, Martian offline set, one judge | 53.1 (precision 51.8, recall 54.4) | 64.1, 61.4 and 61.3 for the three tools above it. 48.7 to 42.4 for the four below it |
| Requests for one PR | 17.9 (Martian run) | Not published by any product |
| Output tokens for one PR | 84k (Martian run) | About 16k (Cloudflare) |
| Total tokens for one PR | About 1.0M with the second pass (`dev` set) | About 0.8M to 0.9M, 69% of them cache reads (Cloudflare). 56K to 4.2M by model (Factory) |
| Time for one PR | About 9.6 min of case time (Martian run). 10 to 11 min for one batch with the second pass | 1.5 to 3 min for the fast products. 5 to 20 min for the deep tiers. 12 min for the one design with a scout. 60 to 70 min for one open reviewer with 7 phases |
| Price for one review | Not recorded | $0.25 to $1.50 for the fast products. $3 to $4 with a scout. $5 to $25 for the deep tiers |

- The values for the engine are **Inference** from run totals
  ([14-tested-variants.md](14-tested-variants.md)).
- The engine's total tokens are near the published case. Its output is about 5 times
  larger. Output sets the time ([7-saved-runs.md](7-saved-runs.md)).
- The engine's time is in the class of the deep tiers and of the scout design. Its F1 is
  below the tools that state a fast review. Those tools do not publish how they get both.

## Map of alternatives

The column "Here" gives the local status: **tested** (a variant ran in the benchmark),
a proposal ID of [6-proposals.md](6-proposals.md), or **new**.

### Before discovery

| Approach | Who | Measured effect | Here |
| --- | --- | --- | --- |
| Review depth chosen by risk | Qodo, Copilot, Greptile, Cursor, Anthropic, Cloudflare | Cost −21%, tokens −30%, average time −27% in one vendor test. Incident capture of a risk model: 84.6% in the riskiest half of the diffs | C4. The evidence adds safe rules and one caution: risk can choose the depth, not skip a unit |
| Reduction of moved code and refactorings before the review | Research with human reviewers. Git options | Lines to read: a median of 14.5 to 2 for moves, 113 to 55 for extractions. Not measured with a model | **New** (N4) |
| The text of the change as the intent to check | Qodo, Baz, Augment | One benchmark of hunk quality: F1 36 to 64. One company: 1 to 3 points | **Tested** as trusted background (`pr-text`): fewer golden TPs |
| Rules and filters learned from feedback | Bugbot, Qodo, Greptile, Sentry, Atlassian | A classifier on resolved comments: +15 to +20 points in one ablation. A filter against rejected comments: address rate 19% to 55% (vendor) | **New** (N5). The engine saves triage decisions and does not use them |

### Discovery

| Approach | Who | Measured effect | Here |
| --- | --- | --- | --- |
| More passes at the same time, then a merge | Research. Cursor's first version | +2.4 recall points for 3 runs at 3.4 times the cost. +4.7 for 5 runs at 5.4 times. Time of one pass and a merge, if parallel | D2. Not tested. No evidence that it equals the second pass |
| A sequential loop for missed defects | Research | Recall +5.8 points. Signal-to-noise 5.11 to 1.95 | In use: the second pass, with a better result |
| Specialist agents | Kodus, Qodo, cubic | 9 specialists and a generalist: recall +8.6 points, precision −10 points, 2.5 times the cost (vendor). Sub-agents in one study: −3.7 on one track and +6.0 on the other | **Tested** in a narrow form (`lenses`): noise, at 1.5 to 2 times the tokens |
| More than one model | Copilot, Qodo Deep | Vendor: recall +13.6% at −8% cost. One study: 3 different models gave +1.2 points, less than 3 runs of one model | Not tested. It needs explicit and saved models |
| A scout, then reviewers that verify | DoorDash | Recall 53.6% against 30.7%, at 5.2 times the cost and 4.3 times the time | The engine already nominates and then assesses. The new part is a different model for a stage: G2 |
| A prompt change | Research | +4.2 to +5.6 recall points at a similar cost | **Tested**: `scope` adopted. `hunks` and `wide` failed |
| Units cut by syntax | BitsAI-CR, research | +1.8 points in one study | C2. **Tested** only as a byte cut (`split`) and as a prompt (`hunks`): noise |
| Candidates from a rule engine | Semgrep, CodeRabbit, BitsAI-CR | 60% of analyzer findings filtered as noise. Agreement with humans: 96% on true positives, 41% on false positives. The loss of true positives is not published | **New** (N6) |
| An agent loop with tools on demand | Augment, Bugbot, Greptile | [12-graph-references.md](12-graph-references.md): a tool on demand adds turns and tokens | In use in a bounded form. C1 and D4 go the other way |
| Tool instructions | Copilot, cubic | Cost −20% at the same quality (vendor) | D4 |
| Findings go to verification during discovery | Macroscope, PR-AF | No measurement | B2, D1 |

### Verification

| Approach | Who | Measured effect | Here |
| --- | --- | --- | --- |
| One verifier for each bug idea, with no history of the others | Greptile, Sentry, Baz | Median time 5:04 to 2:25. Addressed comments 52% to 66% (vendor) | A1 |
| A lower effort for the verifier | Research | Wrong patches accepted: 67% at low, 45% at medium, 41% at high. Medium costs 20% less than high | A4. Not tested |
| A deterministic check makes the rejection | Research on analyzer alarms | No confirmed bug lost, against 27.5% to 45.0% lost with the model as the decider | C5 |
| Claims that a tool can check, in the output | Research | A required structure: +6 to +11 points of accuracy at 2.8 times the steps | **New** (N3) |
| One judge request for several candidates | Cloudflare, Qodo, CodeRabbit | No study in code review. In general, accuracy falls when the batch grows | A2, A3 |
| A verdict with no explanation | Research | Disputed. False rejection 26% to 73% in one study. 10.6% to 16.0% in its replication | A5 covers the order of the output only |
| Reject only with a refutation | Kodus | "roughly doubled delivered recall" in one comparison (vendor) | **Tested** (`refute`): noise |
| A small judge that checks if the diff supports the claim | Research | F1 0.82 to 0.85, with about 85 output tokens for each comment | A7 is the deterministic part |
| A confidence value, thresholds and suppression of categories | Uber, Sentry, cubic | 75% of comments marked useful, 65% addressed (company values). No ablation | Not present. Caution: the wider scope raised the golden TPs here |
| A pass over all candidates after independent verification | PR-AF | No measurement | **New** (N2) |
| Execution of a test or a build | ultrareview, Greptile TREX, Codex, Meta | See [18-execution-verification.md](18-execution-verification.md) | Conflict with the invariant |
| A reproduction test that is written and not run | A vendor cookbook, in the form that runs | No measurement for the form that does not run | **New** (N7) |

### Transport and budget

| Approach | Who | Measured effect | Here |
| --- | --- | --- | --- |
| A fan-out that the cache can serve | Cloudflare, Greptile | 85.7% cache hits | A6. The local test failed. The evidence gives the probable cause |
| A faster inference mode | Two providers | Up to 2.5 times the output speed, at about 2 times the price | **New** (N1) |
| Concurrency that adapts to the rate limit | One open implementation | No number | G1 |
| A budget for each stage, with partial coverage | Anthropic, Devin, Macroscope, PR-AF, Cloudflare | No number. "89% of findings ever found is found in top-3 items" in one study | G3 |
| A duplicate request against tail latency | Other kinds of systems | 99.9th percentile −40% | Conflict: it creates requests with unknown consumption |
| A review of each push that covers only the new commits | Devin, Bugbot, GitLab, CodeRabbit | About 80% of PRs under $1 with all pushes (vendor) | In use: `incremental`, in commits mode. It turns the default second pass off |

## Alternatives that the evidence does not support

| Alternative | Reason |
| --- | --- |
| Replace the second pass with parallel passes | The best controlled study gives +2.4 points for 3 runs. The published loop of the same kind as the second pass lowers the signal, and the engine's pass does not. Parallel passes lose the avoid-repeat context |
| More specialist prompts on the same model and the same input | The local `lenses` arm: noise at 1.5 to 2 times the tokens. A vendor's larger design lost 10 precision points |
| A union of runs or models with no filter after it | 7% of the added findings were real in one experiment. Every union lowered F1 in one paper |
| The same verifier a second time | No verdict changed in 20 repeated reviews |
| A higher effort than today | High was not shown better than medium in one study. The highest level cost 2.8 times more for the same F1 in one vendor benchmark |
| A model that decides alone to reject, with a batch of candidates | No evidence for code review. Two results warn against it: the batch effect, and the loss of true defects when the model is the decider |
| Execution of analyzed code | It conflicts with the invariant. A PR's linter configuration gave code execution at one vendor |
| Duplicate requests | They conflict with the rule for unknown consumption |
| Risk as a reason to skip a unit | A risk model that sees half of the diffs still misses about 15% of the severe incidents |

## Public evidence for the proposals that exist

| Proposal | What the evidence adds |
| --- | --- |
| A1: independent assessment | A product measured the same change of design: verifiers with no shared history, median time 5:04 to 2:25. A study of review in rounds measured a fall of F1 from 0.65 to 0.29 when the context of earlier rounds grows, for one small model |
| A2, A3: a judge for several candidates | Keep the batch small (about 6 items or fewer) and change the order between runs. A rejection by the model alone loses true defects in two studies. Prefer a rejection that a resolved fact supports |
| A4: effort for assessment | Medium is the first level to measure: about 20% less cost than high, with no shown loss. Low is much worse |
| A5: verdict first | `AssessmentResult` already declares the verdict as its first field (**Checked**). Reasoning is 86% to 93% of the output ([11-source-requests.md](11-source-requests.md)), so the order of the visible fields can change little. The explanation fields are the open question: two studies disagree on their effect |
| A6: shared cache prefix | The schema is part of the prefix at two providers, and the engine's schema differs for each candidate. Make the schema the same for all candidates, send one request first, and then the rest. One test separates the two possible causes of the failed local test ([19-cost-latency.md](19-cost-latency.md)) |
| C2: symbol slices | The published unit is a hunk with its enclosing function, within a limit of 4 times the diff size. The expected effect is small, and it needs more runs or more PRs than two runs on 12 PRs |
| C4: depth by risk | Three rules from the one design with a measurement: the number of hunks as a signal, a doubtful or failed classification goes to the deeper tier, and a very large change never gets a light tier |
| C5: deterministic facts | The first direct evidence for its rule: with a static check as the decider, no confirmed bug was lost |
| D2: two passes at the same time | No evidence in its favor, apart from the wall time |
| D4: line numbers in the unit source | A vendor cut cost by 20% with new tool instructions and no change of model. The instructions are a second cause to check, next to the line numbers |
| G1: higher `concurrency` | Start low and increase. Two providers return 429 responses for a fast increase |
| G2: a model for a stage | Models with a similar recall differ by 9 times in time and 10 times in output tokens in one benchmark. Cross-vendor pairs were best at one company. A fallback is never silent |
| G3: a time budget | Rank the candidates before assessment, so that a budget cuts the least important ones. A fixed limit on the number of findings lost recall in one study |
| R2: streaming | Some provider features pause a stream and send pings about every 30 seconds. An idle timeout must accept them |

## New candidates

These candidates follow the rules of [6-proposals.md](6-proposals.md): new behavior applies
to new runs only, behind a saved marker, with no silent change of provider or model.

### N1: a faster inference mode on the longest chain

**Basis.** Request time follows the output tokens. Two providers sell up to 2.5 times the
output speed for their large models at about 2 times the price
([19-cost-latency.md](19-cost-latency.md)). It is the only option found that makes a
request shorter with no change of its content.

**Change.** An explicit and saved speed option. It applies to the requests on the critical
path: the rounds of the longest discovery batch and the last assessment requests. A review
of one batch is almost all critical path.

**Effect.** Time: up to 2.5 times less for those requests, as a best case. Tokens: no
change. Price: about 2 times for those requests.

**Constraints.**
- The provider and the model must offer the mode. It is not available at every provider.
- One provider can serve a request at standard speed with no error. The engine must record
  the tier that served each request, and must not report a fast run when it was not.
- A change of speed breaks the prompt cache at one provider.

### N2: one pass over all candidates after independent assessment

**Basis.** Proposal A1 removes the results of earlier candidates from the context. Its
rule keeps two candidates connected only when their locations overlap. Assessment marked
231 of 5,649 candidates as duplicates, and only 113 of those overlap another candidate by
location ([11-source-requests.md](11-source-requests.md)). Thus about half of the
duplicates would not be seen. One open reviewer runs a resolver over all findings after
its parallel reviewers ([15-review-products.md](15-review-products.md)).

**Change.** After assessment, one request reads a compact record of each confirmed
candidate (ID, path, lines, title, cause) and marks duplicates. It cannot reject a
candidate for another reason.

**Effect.** One more sequential request, with a small output. It can run at the same time
as the summary. The cost for each candidate stays constant.

**Risk.** A wrong duplicate mark hides a finding. The mark must be explicit in the report.
No source measures this step.

### N3: claims that a tool can check, in the assessment output

**Basis.** A required structure for the reasoning raised accuracy by 6 to 11 points in one
study, at 2.8 times the steps. A deterministic check as the decider lost no confirmed bug
([18-execution-verification.md](18-execution-verification.md)).

**Change.** The assessment output states its claims in a form that the parser and the
graph can check: a symbol is defined at a line, a call exists, a value has no check before
a line. A failed check makes the verdict uncertain or starts one more round. It never
removes a candidate. Proposal C5 gives facts in the input. This candidate checks the
output.

**Effect.** More output for each request, so more time for that request. Use it only for
candidates that reach a second round: 38.5% today, and those with 3 rounds end as
uncertain in 40% of the cases.

**Constraints.** It needs the lookups of C1 and C5. A missing fact is "unknown", never
"false".

### N4: reduction of moved code and refactorings before batching

**Basis.** A diff that knows about moves and extractions lowered the lines to read from a
median of 14.5 to 2 and from 113 to 55, for human reviewers
([17-analysis-hybrids.md](17-analysis-hybrids.md)). The cancelled run had +2,842 and
−10,443 lines.

**Change.** Before batching, mark pure renames, moved blocks and whitespace-only hunks with
Git options. Send the edits that remain, with one line for each moved or renamed region.

**Effect.** Fewer bytes give fewer batches of 96 KiB, and so fewer requests. It does not
make the chain of one batch shorter. Not known for a model reviewer.

**Risk.** A defect in moved code that the move itself causes, for example a changed scope.
The moved region must stay readable through the source tools.

### N5: filters learned from triage decisions

**Basis.** Five tools learn from feedback. The measured forms are a classifier trained on
resolved comments and a filter against rejected comments
([15-review-products.md](15-review-products.md),
[16-pipeline-research.md](16-pipeline-research.md)). The engine saves triage decisions and
uses them only for the status of a finding.

**Change.** A deterministic step after assessment gives a lower rank to a finding of a
category and path pattern that the user dismissed several times. The finding stays in the
report, with the reason.

**Effect.** No model request. No effect on review time.

**Risk.** A real defect gets a low rank. The step must rank and label. It must not remove.

**Constraints.** Personal adoption stays separate from experimental acceptance. Rules that
come from the analyzed repository are untrusted data.

### N6: candidates from trusted pattern rules

**Basis.** Products use an analyzer as a second candidate source and a model as the filter
([17-analysis-hybrids.md](17-analysis-hybrids.md)).

**Change.** Rules that match patterns on the syntax tree produce candidates at the same
time as discovery. They go to the assessment of today.

**Effect.** No model request to find them. More candidates, and thus more assessment
requests. Keep a rule only above a measured precision, as one company does.

**Constraints.** Only rules that parse. A rule file from the analyzed repository is
untrusted. Analyzers that need a build conflict with the invariant.

### N7: a reproduction test that is written and not run

**Basis.** Execution conflicts with the invariant. A test as text is data
([18-execution-verification.md](18-execution-verification.md)).

**Change.** For a confirmed finding of high severity, the report holds a proposed test. The
user runs it outside the engine.

**Effect.** More output for those findings. No source measures the value of a test that did
not run. Only about 18% of human review comments could become a test.

## Combinations

All values in this section are **Inference**. The base is the cancelled run with all 166
candidates, model A, `effort = high` and `concurrency = 8`
([9-goals.md](9-goals.md), [7-saved-runs.md](7-saved-runs.md)). The times are ideal times:
they omit the summary and the local steps.

### A ladder for a large review

| Step | Discovery | Assessment | Total | What can change |
| --- | --- | --- | --- | --- |
| Today, projected | 37 min | 134 to 153 min | 170 to 190 min | |
| 1. The same work with no waits and no serial groups (A1, D1, R1) | 21 to 28 min | 22 to 29 min | 42 to 58 min | Duplicates, without N2 |
| 2. Step 1, and assessment at medium effort (A4) | 21 to 28 min | 18 to 23 min | 39 to 51 min | The quality of the verdicts |
| 3. Step 2, and shorter discovery chains (C1, D4) | 9 to 12 min | 18 to 23 min | 26 to 35 min | Recall and precision of discovery |
| 4. Step 3, and a faster mode on the critical path (N1) | 3.5 to 4.7 min | 7 to 9 min | 11 to 14 min | The price |

Arithmetic and assumptions:

- Step 1 is the ideal of [9-goals.md](9-goals.md).
- Step 2 assumes 20% less assessment output: 22 × 0.8 = 17.6 and 29 × 0.8 = 23.2. The 20%
  is the cost ratio of medium against high in one study of a reviewer. The effect on this
  engine is not measured.
- Step 3 uses the upper bound of proposal C1: the exploration rounds are 58% of the output
  of a chain of 5 requests. 21 × 0.42 = 8.8 and 28 × 0.42 = 11.8. The longest chain of
  that run is 4.2 times the average chain, so the medians may not describe it.
- Step 4 divides by 2.5: 8.8 ÷ 2.5 = 3.5, 11.8 ÷ 2.5 = 4.7, 17.6 ÷ 2.5 = 7.0 and
  23.2 ÷ 2.5 = 9.3. It is a best case, because the vendors state "up to", and it needs a
  provider that offers the mode for model A.

Tokens for the same steps:

| Step | Effect on tokens |
| --- | --- |
| 1 | Assessment input about 3M in place of 25M to 30M ([6-proposals.md](6-proposals.md)). Output: no change |
| 2 | Assessment output about 20% lower (assumption) |
| 3 | Up to 73% of the discovery input is in round 1 and later. 72% of that is already cache reads, so the saving in cost is smaller than the saving in tokens |
| 4 | No change of tokens. About 2 times the price for the requests that use the mode |
| A cache that the fan-out can use (A6 with one schema) | 51% of the candidates share a file with an earlier candidate. Cost only |

### A small review

- A review of one batch takes a median of 11.0 minutes with the second pass
  ([7-saved-runs.md](7-saved-runs.md)). Almost all of its requests are on the critical path.
- With a faster mode on all requests, the best case is 4.4 minutes (11.0 ÷ 2.5), at about
  2 times the price.
- Shorter chains (C1, D4) remove up to 58% of the output of a chain of 5 requests.
- These two are the only alternatives found that move a small review toward the 1 to 4
  minutes of other tools. The first changes the price. The second can change quality.

### For quality

The published gains that are larger than the local noise are few:

| Source of the gain | Size | Cost | Fit |
| --- | --- | --- | --- |
| The model | Recall 43.0 to 79.6 between models in one benchmark | 2.2 to 9.1 minutes and $0.21 to $2.55 for each task | G2. An explicit choice of the user |
| A scout and reviewers | Recall 30.7% to 53.6% | 5.2 times the cost, 4.3 times the time | The engine already has both stages |
| Many specialists and a generalist | Recall +8.6 points, precision −10 points | 2.5 times the cost | The narrow local form gave no gain |
| The effort | From low to max: 36% to 57% | 23 times the cost | The engine's benchmark runs already use high |

Local data points to assessment and not to discovery for the next gain:

- With the second pass, 13 to 15 golden defects are next to a rejected or uncertain
  candidate. That is 10% to 12% of the 126 golden defects (13 ÷ 126 and 15 ÷ 126). It is
  an upper bound, because "next to" is not "the same defect".
- 57 to 62 golden defects are in a file that has another candidate or finding. Two prompts
  that ask for every defect of a hunk did not recover them.
- Candidates for a measurement, with no new model request: the explanation fields of the
  assessment output (A5), the effort of assessment (A4), a rejection only on a resolved
  fact (C5), and the attribution rule that rejected 3 real defects on unchanged lines
  ([14-tested-variants.md](14-tested-variants.md)).

## What the evidence does not answer

- How the three tools above the engine get their score in a short time. They publish no
  time, tokens or model.
- If one judge request for several candidates loses recall in code review.
- The miss rate of findings when the depth is chosen by risk.
- The effect of a lower assessment effort, of a faster mode and of shorter chains on this
  engine. Each needs a benchmark run, and a live run needs explicit authorization.
- If a gain under about 8 recall points exists at all: two runs on 12 PRs cannot show it.

## Suggested corrections to other files

These are not applied.

| File | Text | Correction |
| --- | --- | --- |
| [12-graph-references.md](12-graph-references.md), "Not found" | "Meta's JiTTests blog: 60% true positives with an LLM judge" | The 60% is the rate that engaged engineers reported. The paper gives 8 true positives of 41 reports ([18-execution-verification.md](18-execution-verification.md)) |
| [5-other-tools.md](5-other-tools.md), "Not confirmed" | The 20-minute figure for the managed Anthropic review has no primary source | A vendor post gives about 20 minutes and $15 to $25 on average. Not checked a second time ([15-review-products.md](15-review-products.md)) |
| [../second-pass.md](../second-pass.md) | 6.05M known tokens for the second one-pass run | The results file of the benchmarks project gives 5.95M |
| [6-proposals.md](6-proposals.md), A6 | The probable cause of the failed cache test is not stated | See the row for A6 above |

## How the evidence was collected

- A fourth round of six investigations ran on 2026-12-12: one read-only map of the review
  source, and five on public sources (products, research, program analysis, execution,
  cost and latency).
- The coordinator read the results files of the companion `mortis-benchmarks` project.
- The coordinator fetched 36 public sources a second time and compared about 70 claims.
  The differences found are corrected in the six files.
- No test and no benchmark ran. No provider was called. No saved run was read or changed.
