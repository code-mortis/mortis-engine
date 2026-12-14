# Program analysis with a model: more evidence

This file records public evidence on deterministic analysis used together with a model in
a review: analyzer findings as candidates, reduction of the change before the review,
review depth by risk, the unit of review, and filters after the model. It adds to
[12-graph-references.md](12-graph-references.md), which holds the evidence on code graphs,
slices and model-guided static analysis. It does not repeat that content.

Evidence status: **Reported**. One investigation read public sources on 2026-12-12. Many
papers were read as the abstract only. The coordinator fetched 8 of the sources a second
time and compared about 15 claims. Those claims have the label **R**. Labels:

- **V**: vendor claim.
- **T**: third-party measurement.
- **P**: paper. "Abstract" means that only the abstract was read.
- **S**: source code or official documentation read directly.
- **snip**: search snippet only.
- **Inference**: calculated by the investigator or the coordinator.
- **R**: the coordinator read the source again and the claim agrees with it.

## Summary

- The only published capture curve for a risk ranking is for production incidents, not for
  review findings. A risk model captured 84.6% of severe incidents when it gated the
  riskiest 50% of the diffs (P, R). Thus the lower half holds about 15% of them.
- A router of review depth cut model cost by 21% in a vendor test (V, R). Its rules never
  send a doubtful change to a lighter tier.
- When a static analyzer made the final rejection, no confirmed bug was lost. When the
  model made it, 27.5% to 45.0% of the confirmed bugs were lost, with one model (P,
  abstract, R).
- Products that filter analyzer findings with a model report the noise that they remove.
  None reports the true positives that the filter removes. One vendor's own log gives 96%
  agreement with humans on true positives and 41% on false positives (V, R).
- Text that describes the change helped more than code around the change in one benchmark:
  F1 36.08 with the hunk only, 42.56 with the code before, 64.37 with the issue and PR
  descriptions (P, R). The local `pr-text` arm did not reproduce this
  ([14-tested-variants.md](14-tested-variants.md)).
- Facts from a language server gave a small gain in one study: 21.83% to 23.71% (P, R).
- A diff that knows about moves and extractions reduces the lines to read: a median of
  14.5 to 2 for moves and 113 to 55 for extractions (P, abstract, R). No source measures
  this with a model reviewer.
- Published effects of the unit of review are small, and they come from units cut by
  syntax. The variants tested here cut by bytes or changed only the prompt.
- Analyzers that need a build (CodeQL for compiled languages, Infer) conflict with the
  rule that analyzed source is never executed.

## Analyzer findings as candidates, a model as the filter

| Product or study | How it works | Quality | Time and cost | Label, source |
| --- | --- | --- | --- | --- |
| Semgrep Assistant | Each finding goes to a model with: "additional lines of code at each step of the finding's data flow", "several dozen lines of code surrounding the finding", the rule metadata, "previous triage decisions on findings from that rule" and memories. Output: a verdict with reasons | First version: agreement with security researchers about 55% (true positives 91%, false positives 25%). Final: true positives 96%, false positives 41% (R). Vendor metric: 60% of findings filtered as noise | "30 minutes" saved for each finding. Calls and tokens are not stated | V [1][2] |
| Datadog | A model classifies each finding after the scan. A second layer with file reads and symbol search runs only for injection rules | No numbers. Prompts that keep true positives keep more false positives | Not given | V [3] |
| GitHub Copilot Autofix | A CodeQL alert and the code around its flow path go to a model that proposes a fix | It fixes. It does not filter | Median 28 minutes to commit a fix against 1.5 hours by hand (beta data, 2024) | V [4] |
| CodeRabbit | Runs 59 linters, analyzers and scanners. Infer for Java is off by default because it "may require compiling" | No numbers on the filter | Not given | S [5] |
| Analyzer output in the prompt | PMD and Checkstyle warnings go into the prompt of a small fine-tuned model | Better than the model alone. Below the analyzers alone | Java only | P [6] |
| BitsAI-CR rules | 219 rules for 5 languages. A rule stays only at about 65% precision and about 25% outdated rate over 14 days. A "rule category blocker" turns a rule off with no new training | See [5-other-tools.md](5-other-tools.md) | Not given | P [7] |
| InferROI | One model request for each method infers the acquire, release and check intents. A light static path analysis finds the leaks | 59.3% detection and 18.6% false alarms, against 43.0% and 18.6% for Infer on one benchmark | Not given | P [8] |
| ZeroFalse | The analyzer trace, the code at each step and a checklist of 10 to 20 rules go to a model. One verdict for each alert | Best F1 0.912 and 0.955 on two benchmarks. One model collapsed to recall 0.229 | Not given | P [9] |

- In these products the analyzer is the candidate source and the model is the filter.
- The context for one finding is small and fixed: the trace, some dozens of lines, the rule
  and the earlier decisions on that rule.

New details on work that [12-graph-references.md](12-graph-references.md) already lists:

| Work | New detail | Label, source |
| --- | --- | --- |
| RepoAudit | For each project: 100.67 prompts, 614,626 input and 46,153 output tokens, 1,577 s, $2.54. Without its cache of results: 3.55 times the prompts, 3.48 times the cost, 3.75 times the time | P [10] |
| IRIS | It needs a build of the project for CodeQL. Small models made its filter worse | P [11] |
| LLMDFA | Java through tree-sitter, with no compilation. $0.04 to $0.14 for each bug type | P [12] |
| Tencent false-alarm study | A manual check takes about 10 minutes for each round. With the model's explanation, about 3 minutes | P [13] |

## Who makes the final decision

EVIDENT (P, abstract, R) [14]:

- A model writes a harness for a static-analysis warning. The static analyzer Frama-C/Eva
  then decides. "A warning is filtered out only when validation passes and Eva rules out
  the reported error in the harness."
- It "filters out 48.8-63.8% of the 160 false alarms across four LLMs without missing any
  confirmed bug". The set has 200 warnings of Android kernel drivers, with 40 confirmed
  bugs.
- Baselines where the model makes the final decision "miss 27.5-45.0% of the confirmed
  bugs". That range is for one model.

Result: a rejection by a deterministic check kept the recall. A rejection by the model did
not. This is the rule of proposal C5 in [6-proposals.md](6-proposals.md). The abstract does
not say if the harness is executed, so the method needs a check before it is copied.

## Understanding the change before the review

### Reduction of the diff

| Technique | How it works | Effect | Label, source |
| --- | --- | --- | --- |
| Git rename, copy and move detection | `-M` pairs a deletion and an addition as a rename. `-C` finds copies. `--color-moved=blocks` finds moved blocks. `-w` ignores whitespace | Deterministic and local. No measurement with a model reviewer | S [15] |
| RAID (a refactoring-aware diff) | Detects refactorings and shows them as such | "the median number of lines to be reviewed decreases from 14.5 to 2 lines in the case of move refactorings and from 113 to 55 lines in the case of extractions". Human reviewers | P, abstract, R [16] |
| RefactoringMiner | Detects refactorings in commits of Java, Python and Kotlin | No precision in its README | S [17] |
| Generated and vendored files | Path lists and `.gitattributes` (`linguist-generated`, `linguist-vendored`) | Deterministic | S [18] |
| Formatting removal | Remove formatting from code in the prompt | −24.5% input tokens with the same quality. The task is code completion | P, abstract [19] |
| File filter | uReview drops "configuration files, generated code, and experimental directories" | See [16-pipeline-research.md](16-pipeline-research.md) | S [20] |

The engine already excludes generated, vendored and lock files (`review/file_policy.py`,
reported).
It does not mark moved blocks or refactorings inside the changed code files.

### Review depth by risk

| Evidence | How it works | Result | Label, source |
| --- | --- | --- | --- |
| Qodo router | A small classifier and fixed rules: the number of diff hunks, a minimum of lines and hunks for the deepest tier, no light tier for very large diffs, a safe tier when the classifier fails | Model cost −21%, tokens −30%, average run time −27%, p90 −12%. The post is not consistent about the F1 baseline ([15-review-products.md](15-review-products.md)) | V, R [21] |
| Meta diff risk score | A model scores each diff for the risk of a severe incident | It "captures 18.7%, 27.9%, and 84.6% of SEVs" when it gates the top 5%, 10% and 50% of the diffs | P, abstract, R [22] |
| Meta RADAR | A funnel: eligibility, static rules, a risk threshold, a model review that needs confidence 8 of 10, deterministic validation | Review wall time −35%. The ratios for reverts and incidents are not readable in the source | P [23] |
| Vercel | A model labels a PR LOW or HIGH and prefers a false HIGH. LOW skips the human review | 671 skipped PRs with 0 reverts | snip. The page returned an error [24] |
| Defect prediction at the line level | Rank the changed lines by risk | Recall at 20% of the effort is below 0.25 for all approaches on 10 datasets | snip [25] |

- **Inference.** If the half of the diffs with the lower risk gets no review, about 15% of
  the severe incidents are in that half (100 − 84.6).
- No source gives a miss rate for review findings when the depth is chosen by risk.
- The designs that report equal quality send a doubtful or failed classification to the
  deeper tier.
- Result: the evidence supports risk as a way to choose the depth of a unit (effort, second
  pass). It does not support risk as a reason to skip a unit.

## Context from analysis: new measurements

| Study | Setup | Result | Label, source |
| --- | --- | --- | --- |
| Go review with added context | One model, 1,438 cases from 54 repositories, 3 runs for each configuration | Main score: no added context 21.83%, random blocks 23.04%, the enclosing function 23.62%, language-server facts 23.71%, similar co-change blocks 23.99%, function and co-change 25.59%, all three 24.87% | P, R [26] |
| ContextCRBench | 1,080 entries, 9 languages, one run. Base is the hunk. B is the code before, A is the code after, I and P are the issue and PR descriptions | Hunk quality, F1, average of 4 closed models: base 36.08, +B 42.56, +A 54.61, +I+P 64.37, all 64.74. Line localization, Pass@1: base 16.41, +I 18.87, +B 16.32 | P, R [27] |
| Language server against grep in an agent | 3 tasks, 2 tools, 2 models, single runs | A larger model: equal recall, tool output tokens −31%. A smaller model with grep missed references in 2 runs, and the language server found all | T [28] |
| Language server as a free tool | 5 arms, two languages, three models | The tool raised the precision of references, not the recall. It cost +6% to +118% tokens, and models ignored it in most runs | P, abstract [29] |
| Graph from a parser against a graph from a model | 45 questions on 3 Java repositories | 43 of 45 correct against 38. Build time 2.81 to 13.77 s against 200 to 884 s | P [30] |

- The gains are a few points, and all three kinds of context together did worse than two
  in the Go study. This agrees with [12-graph-references.md](12-graph-references.md).
- A language server as a free tool of the model costs tokens. The same facts, resolved
  before the request, are the pattern of proposals C1 and C3.
- ContextCRBench measures the quality estimate of one hunk with older models. It is not
  the generation of findings.

## The unit of review

| Evidence | Unit | Result | Sample | Label, source |
| --- | --- | --- | --- | --- |
| BitsAI-CR | One hunk, expanded to the function boundary if that is within 4 times the diff size. If not, 3 times the context | No ablation of the unit | Not applicable | P [7] |
| Go review | The hunk against the hunk with its enclosing function | +1.79 points | 1,438 cases, 3 runs | P, R [26] |
| ContextCRBench | The hunk against the hunk with the code before or after | +6.5 or +18.5 F1 points on hunk quality. None on line localization | 1,080 entries, one run | P, R [27] |
| GitHub review actions | Tools that comment at the level of the PR, the file or the hunk | Comments addressed: hunk level 6.5% to 19.2%, file level 0.9% to 4.2% | 5,652 comments, different tools, no test between levels | P [31] |
| Ericsson | The enclosing method of each changed line | About 6 s for each snippet | 8 experts | P [32] |

Differences from the variants tested here ([14-tested-variants.md](14-tested-variants.md)):

- The published units are cut by syntax: a hunk with its enclosing function. The `split`
  arm cut by bytes (24 KiB) and added the whole file.
- The `hunks` arm changed only a sentence of the prompt. The papers change the input.
- No source measures recall for each token for different units.
- The effect in the Go study is +1.79 points of its own metric. A gain of that size in
  recall is 2 golden TPs on the `dev` set (Inference), which is inside the noise there.

## Filters after the model

| Filter | Where | Numbers | Label, source |
| --- | --- | --- | --- |
| A confidence threshold for each assistant, language and category. A merge by semantic similarity. Suppression of categories with a low value | Uber uReview | The filtered share is not reported | S, R [20] |
| Removal of duplicates by embedding similarity. Line tags (deleted, added, unchanged) with numbers | BitsAI-CR | The threshold is not given | P [7] |
| Earlier triage decisions in the prompt of the filter | Semgrep | See above | V, R [1] |
| A model judge of claims that the diff does not support | HalluJudge | See [16-pipeline-research.md](16-pipeline-research.md) | P [33] |
| An anchor check: the comment must point at a line of the diff | Builds of practitioners | No percentage. One reported bug: a patch line of zero length moved later line numbers by one and dropped a correct comment | snip [34] |

The engine already checks citation ranges and builds the quote from the real lines
([3-assessment.md](3-assessment.md)). Proposal A7 adds the check before the request.

## Techniques and the invariant

The engine never executes analyzed source. A technique is compatible only if it parses or
reads.

| Technique | Needs a build or execution? | Compatible |
| --- | --- | --- |
| Git options for renames, moves and whitespace | No | Yes |
| Rules that match patterns on the syntax tree (Semgrep or ast-grep style) | No | Yes, if the rule files are trusted. A rule file from the analyzed repository is untrusted data |
| RefactoringMiner | No. It parses. It is a JVM tool | Only inside the isolated parser, with a new extractor version |
| A language server | Some servers run project tooling or load plugins from the repository configuration (Inference, not checked in the sources) | Only after a check of the server, and inside the isolated parser |
| CodeQL for compiled languages, Infer | Yes: a build [5][11] | No |
| Linters that load configuration from the repository | The configuration can load code. See [18-execution-verification.md](18-execution-verification.md) | No, with the repository's configuration |

## Not found

- The true positives that a product's model filter removes from analyzer findings.
- A miss rate for review findings when the depth is chosen by risk.
- The share of comments that an anchor check drops.
- Any measurement of tokens or recall for a model reviewer with a refactoring-aware diff.
- A study of recall for each token with hunk, function, file and grouped-file units.
- Output of a type checker as context for a model reviewer.
- Sources read as the abstract only: EVIDENT, the diff risk score, RAID, the language-server
  token study and the formatting study.

## Sources

1. https://semgrep.dev/blog/2025/building-an-appsec-ai-that-security-researchers-agree-with-96-of-the-time/
2. https://docs.semgrep.dev/semgrep-assistant/metrics
3. https://www.datadoghq.com/blog/using-llms-to-filter-out-false-positives.md
4. https://blog.github.com/news-insights/product-news/secure-code-more-than-three-times-faster-with-copilot-autofix/
5. https://docs.coderabbit.ai/tools/reference.md
6. https://arxiv.org/abs/2502.06633
7. https://arxiv.org/abs/2501.15134 (BitsAI-CR)
8. https://arxiv.org/abs/2311.04448 (InferROI)
9. https://arxiv.org/abs/2510.02534 (ZeroFalse)
10. https://arxiv.org/abs/2501.18160 (RepoAudit)
11. https://arxiv.org/abs/2405.17238 (IRIS)
12. https://arxiv.org/abs/2402.10754 (LLMDFA)
13. https://arxiv.org/abs/2601.18844
14. https://arxiv.org/abs/2606.15122 (EVIDENT)
15. https://git-scm.com/docs/git-diff
16. https://arxiv.org/abs/2103.11453 (RAID)
17. https://github.com/tsantalis/RefactoringMiner
18. https://github.com/github-linguist/linguist/blob/main/docs/overrides.md
19. https://arxiv.org/abs/2508.13666
20. https://www.uber.com/blog/ureview/
21. https://www.qodo.ai/blog/building-an-adaptive-router-for-code-review-depth/
22. https://arxiv.org/abs/2410.06351
23. https://arxiv.org/abs/2605.30208 (Meta RADAR)
24. https://vercel.com/blog/58-percent-of-prs-in-our-largest-monorepo-merge-without-human-review
25. https://arxiv.org/abs/2512.00231
26. https://arxiv.org/abs/2606.01859
27. https://arxiv.org/html/2511.07017v2 (ContextCRBench)
28. https://circleci.com/blog/claude-code-lsp/
29. https://arxiv.org/abs/2608.13568
30. https://arxiv.org/abs/2601.08773
31. https://arxiv.org/abs/2508.18771
32. https://arxiv.org/abs/2507.19115 (Ericsson)
33. https://arxiv.org/abs/2601.19072 (HalluJudge)
34. https://dev.to/shy_the_a91bfb236d4eeb5bb/i-thought-my-ai-code-reviewer-was-finished-then-a-single-hallucinated-line-number-broke-everything-2a55
