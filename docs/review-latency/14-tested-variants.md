# Variants already measured

This file records the review variants that the companion `mortis-benchmarks` project has
measured with live runs. An alternative from a public source must first be compared with
these results: several of the alternatives were measured here in a narrow form.

Evidence status: **Checked**. On 2026-12-12 the coordinator read these files of
`mortis-benchmarks` at commit `3918f1b`: `reviewbench/README.md`,
`reviewbench/results/README.md`, `reviewbench/harness/prompt_variants.py`,
`reviewbench/harness/protocol.json`, `martian-crb/README.md` and
`martian-crb/results/README.md`. The result JSON files were not opened. No benchmark ran
and no provider was called. Values marked **Inference** are the coordinator's arithmetic.

All engine runs used one provider and one model (model A, as in
[7-saved-runs.md](7-saved-runs.md)) with `effort = high`, `concurrency = 4` and no file
limit.

## Summary

- About 20 arms ran on the ReviewBench sets. Two changed the review and were adopted: the
  second discovery pass and the low-severity scope. One was adopted for cost: each earlier
  assessment supplied once.
- Two runs of the same arm differ by 3 to 9 golden true positives (TPs) on a set of 126.
  Two runs for each arm cannot rank a gain below about 5 golden TPs.
- Seven variants that public sources recommend showed no gain outside this noise:
  specialist lenses, a refute-only assessment, light discovery candidates, a prompt for
  each hunk, smaller units, the PR text as background, and the one-hop import graph.
- A shared cache prefix for assessment got 226 cache-read tokens of 107,845 input tokens.
- On the Martian offline set, the engine has Core F1 53.1. Three tools are above it:
  cubic 64.1, Augment 61.4 and Qodo 61.3.
- One PR of the Martian set used a mean of 17.9 requests, 318k input tokens, 84k output
  tokens and 9.6 minutes (Inference).

## The sets

| Set | PRs | Golden TPs | Use |
| --- | ---: | ---: | --- |
| ReviewBench test set | 25 | 342 | The full sample |
| ReviewBench `dev` | 12 | 126 (74 in the core categories) | Compare arms |
| ReviewBench `holdout` | 13 | 216 | Confirm only the selected arm |
| ReviewBench `screen` | 15 | 144 (57 core) | Cheap pre-check. It did not reproduce the `dev` ranking |
| Martian offline | 50 | 173 comments (158 in the Core profile) | Compare with published tools |

- The core categories are correctness, reliability, security and performance.
- The acceptance rule of ReviewBench arms: the `dev` grounded recall gain must exceed the
  difference between two baseline runs, and micro grounded precision must stay at or above
  70%.
- The judge is a model. The first section below used the protocol judge. The later
  sections used model A as the judge. Results of different sections are not comparable.

## Noise between two runs of one arm

| Arm, `dev` set | Golden TPs, run a and run b | Difference |
| --- | --- | ---: |
| `baseline`, 0.1.14 | 15 and 18 | 3 |
| `baseline`, 0.1.16 | 20 and 20 | 0 |
| Default with the low-severity scope | 32, 30 and 29 | 3 |
| `light-refute` | 26 and 20 | 6 |
| `scope-broad` | 38 and 30 | 8 |
| `split` | 19 and 28 | 9 |
| Second pass with single history | 40 and 49 | 9 |

- The count for one PR changes by up to 4 golden TPs between runs of the same arm.
- One recall point on `dev` is 1.26 golden TPs (Inference: 126 ÷ 100). A published gain
  of 4 recall points is 5 golden TPs here, which is inside the noise.

## Results

### Engine 0.1.14, `dev` set, protocol judge

| Arm | Change | Findings | Grounded precision | Golden TPs | Tokens | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `baseline` a | Protocol flags only | 19 | 66.7% | 15 | 2.81M | Reference |
| `baseline` b | The same | 26 | 75.0% | 18 | 3.42M | Reference |
| `broad` | `review_sensitivity = "broad"` | 34 | 76.2% | 20 | 3.43M | Inside the baseline variation |
| `second-pass` | A second discovery pass on all units | 40 | 72.4% | 24 | 6.40M | Passes |
| `pr-text` | PR title and description as `background` | 24 | 65.0% | 13 | 3.80M | Fails |
| `tests` | Test files become review targets | 27 | 70.8% | 20 | 2.74M | Inside the baseline variation |
| `combo` | `broad` + `second-pass` + `tests` | 56 | 83.9% | 29 | 11.51M | Passes. Best |
| `wide` | Discovery also nominates non-runtime issues | 55 | 58.8% | 22 | 5.45M | Fails: precision below 70% |

On the `holdout` set the second pass found 51 of 216 golden TPs at 86.8% precision, against
41 at 81.6% for the baseline. The known tokens were 28.15M against 26.22M.

### Engine 0.1.16, `dev` set, model A as the judge

| Arm | Change | Golden TPs, run a and b | Grounded precision | Core recall | Known tokens |
| --- | --- | --- | --- | --- | --- |
| `baseline` | Protocol flags only | 20 and 20 | 78.3% and 89.5% | 18 and 16 of 74 | 3.03M and 2.79M |
| `refute` | Assessment keeps a plausible candidate unless the source refutes it | 19 and 22 | 81.8% and 80.0% | 15 and 18 | 2.62M and 3.35M |
| `lenses` | One more discovery request for each batch, with three narrow lenses | 23 and 23 | 87.5% and 78.6% | 21 and 20 | 4.64M and 5.73M |
| `graph` | `--graph`: whole files of import neighbors | 24 and 23 | 74.1% and 83.3% | 19 and 20 | 2.90M and 2.74M |
| `scope` | Low-severity issues are in scope | 30 and 30 | 75.8% and 80.6% | 19 and 22 | 3.69M and 5.36M |
| `broad` | `review_sensitivity = "broad"` | 26 and 23 | 78.6% and 79.2% | 23 and 20 | 3.39M and 3.20M |
| `light` | Discovery returns only location, claim, class and confidence | 20 and 22 | 76.9% and 75.0% | 16 and 17 | 5.52M and 4.93M |
| `light-refute` | `light` with `refute` | 26 and 20 | 81.2% and 74.1% | 23 and 16 | 4.34M and 4.27M |
| `split` | Units of 24 KiB, with the full file as context | 19 and 28 | 78.3% and 76.7% | 17 and 22 | 5.03M and 6.22M |
| `scope-broad` | `scope` + `broad` | 38 and 30 | 79.5% and 68.8% | 26 and 18 | 7.30M and 6.62M |

Conclusions of the results file:

- Only `scope` is outside the variation between runs. Most of its added TPs are
  low-severity, test and maintainability issues. Core recall changes little.
- `graph` enriched only 4 of 12 PRs and matched the baseline on those 4. Its gain is noise.
- `refute`, `lenses`, `light`, `light-refute` and `split` show no gain outside the noise.
- The gain of `scope-broad` over `scope` is not proven.

### `screen` set, engine 0.1.16, model A as the judge

| Arm | Change | Golden TPs | Core recall | Tokens |
| --- | --- | --- | --- | --- |
| `baseline` | Protocol flags only | 17 and 19 | 11 and 16 of 57 | 1.34M and 1.38M |
| `second-pass` | A second discovery pass | 17 | 11 | 3.05M |
| `hunks` | The prompt examines each changed hunk and function in turn | 18 and 16 | 16 and 10 | 1.99M and 2.20M |

- `hunks` fails: about 25% more findings for about 55% more tokens, and no more golden TPs.
- The second pass shows no gain on this set, but it passed on `dev` and `holdout`. Thus the
  `screen` set is not a valid pre-check yet.

### Later sections, `dev` set, model A as the judge

| Runs | Golden TPs | Grounded precision | Known tokens |
| --- | --- | --- | --- |
| Default with the low-severity scope (three runs) | 32, 30 and 29 | 78.4%, 68.6% and 73.3% | 6.83M, 5.95M and 5.97M |
| The same, with the second pass on units with a candidate (two runs) | 40 and 36 | 81.0% and 75.6% | 11.93M and 11.95M |
| The same, with each earlier assessment supplied once (two runs) | 40 and 49 | 82.1% and 77.8% | 8.79M and 11.64M |

- The second pass costs about two times the tokens. In run a, the pass itself used 2.00M
  tokens and added 59 candidates. Assessment used 7.45M tokens (62%) in 230 requests with
  no cache reads.
- Single history lowers the assessment tokens for each candidate by about 28%: 30.6K and
  31.9K against 45.5K and 41.6K.
- Note: [../second-pass.md](../second-pass.md) gives 6.05M for the second default run. The
  results file gives 5.95M.

### Assessment cache smoke test (not scored)

- Change: the assessment message puts the diff and the sources before the candidate, and
  all candidates of one file share one provider session.
- Result on one PR: 7 assessment requests had 107,845 input tokens and 226 cache-read
  tokens. The 4 later candidates of one file had 0, 0, 0 and 113.
- Discovery follow-up rounds of the same run read 98% to 99% of their input from the cache.
- Probable cause in the results file, not verified: the output schema lists the earlier
  findings of the file, so it differs for each candidate. The provider rules that support
  this cause are in [19-cost-latency.md](19-cost-latency.md).
- The first candidate of a file used 21.8K assessment input tokens on average. Each later
  candidate of the same file used 42K to 48K.

## What each tested variant was

A public design with the same name can differ from the variant that ran here.

| Variant | Exact design that ran (`prompt_variants.py`) |
| --- | --- |
| `lenses` | One specialist request for each batch, at the same time as discovery. Three lenses in one prompt: contracts, state and lifecycle, failure paths. `effort = low`, one evidence round, at most 4 findings. The same model. No judge merges the outputs: the candidates join the units before assessment |
| `refute` | One added paragraph in the assessment instructions: confirm a plausible defect unless the supplied source refutes its trigger or consequence |
| `light` | Discovery returns a unit, lines, a one-sentence claim, a defect class and a confidence. The harness fills the other required fields with a placeholder. Assessment writes cause, trigger, consequence and evidence |
| `split` | Units of at most 24 KiB, cut by bytes, one unit for each batch. The full current file (up to 64 KiB) is a supporting source |
| `hunks` | A prompt sentence only. The request input does not change |
| `pr-text` | The PR title and description go into the `background` setting, as trusted project background |
| `graph` | The `--graph` flag of today ([10-code-graph.md](10-code-graph.md)) |
| `wide` | Discovery and assessment also accept API, test, documentation, accessibility and maintainability issues |

## Why golden defects are missed

- First test-set run: "The low grounded recall comes mostly from few published findings
  per PR".
- Protocol note of 2026-12-07: most missed golden TPs are in reviewed files that already
  have a candidate.
- With the second pass on units with a candidate:
  - golden TPs in a file with another candidate or finding go from 77 to 57 and 62;
  - golden TPs next to a rejected or uncertain candidate go from 3 to 13 and 15.
  With single history, the second value is 11 and 8.
- Martian run of 2026-12-04: the arm with all candidates, rejected ones included, got Core
  F1 48.1 against 46.2. Rejection removed 9 candidates and 4 matches. At that time
  assessment was not the main cause of the low recall. 16 PRs had no finding and held 41 of
  the 100 missed Core golden comments.
- `gs-scope` on one PR: discovery nominated 3 defects that match golden TPs. Assessment
  rejected all 3 on attribution, because the lines are unchanged context.

Result: discovery misses most of the golden defects, and with the second pass the
assessment rejects a larger number of true defects than before.

## Position against published tools

Martian offline set, Core profile, 158 golden comments, one judge model for all rows
(`martian-crb/results/README.md`):

| Tool | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| cubic-v2 | 64.3 | 63.9 | 64.1 |
| augment | 59.5 | 63.3 | 61.4 |
| qodo-extended-v2 | 61.9 | 60.8 | 61.3 |
| **Engine, run of 2026-12-05** | **51.8** | **54.4** | **53.1** |
| greptile-v4-1 | 49.4 | 48.1 | 48.7 |
| Engine, run of 2026-12-04 | 62.4 | 36.7 | 46.2 |
| kodus-v2 | 60.0 | 36.1 | 45.1 |
| claude-code | 42.5 | 43.0 | 42.8 |
| coderabbit | 33.0 | 59.5 | 42.4 |

- The published tools reviewed GitHub PRs with a title and a description. The engine
  reviewed a local branch comparison with no PR text.
- One engine run and one judge. The prompt changes of the second run were selected on the
  same 50 PRs.
- How the three tools above the engine are built is in
  [15-review-products.md](15-review-products.md).

## Requests, tokens and time for one PR

All values in this section are **Inference**: totals of the results files divided by the
number of PRs.

| Run | PRs | Requests for each PR | Tokens for each PR | Time for each PR |
| --- | ---: | ---: | --- | --- |
| Martian, 2026-12-04 (one pass, earlier prompts) | 50 | 12.2 (608 ÷ 50) | 224k input, 48k output, 80k cache read | About 6 min (5 h ÷ 50) |
| Martian, 2026-12-05 (recall changes) | 50 | 17.9 (897 ÷ 50) | 318k input, 84k output, 92k cache read | About 9.6 min (8 h ÷ 50) |
| ReviewBench test set, 0.1.12 | 25 | 31.2 (780 ÷ 25) | 1.21M total (30.2M ÷ 25) | Not recorded |
| ReviewBench `dev`, 0.1.16 baseline | 12 | Not recorded | 0.23M to 0.25M total | Not recorded |
| ReviewBench `dev`, default with the scope | 12 | Not recorded | 0.50M to 0.57M total | Not recorded |
| ReviewBench `dev`, with the second pass on candidates | 12 | Not recorded | 0.99M to 1.00M total | Not recorded |

- The Martian time is the total case time divided by the number of cases. Two or three
  cases ran at a time.
- Reasoning is 3.7M of the 4.2M output tokens in the second Martian run (88%).
- The same values for other tools are in [19-cost-latency.md](19-cost-latency.md).

## What an alternative must show

1. Name the tested variant that it resembles, and state the difference in the design.
2. Expect a gain of more than about 8 recall points on `dev` (10 golden TPs), or plan more
   runs or more PRs. Smaller gains are not visible with two runs.
3. State the tokens. Five tested variants cost 1.5 to 2 times the baseline with no gain.

Variants that did **not** run in any form:

- units cut by syntax (a hunk with its enclosing function);
- two or more passes at the same time, with a vote or a judge;
- more than one model in a run, or a different model or effort for a stage;
- review depth chosen by risk;
- rules or filters learned from triage decisions;
- candidates from a rule engine;
- deterministic facts as the decider in assessment;
- one judge request for several candidates;
- an assessment output with the verdict only.

## Limits

- One provider and one model. All judges are models, and one judge pass ran for each run.
- Two judges were used. Only sections with the same judge are comparable.
- Provider failures, timeouts and requests with unknown consumption affected several runs.
  Their token totals are lower bounds.
- The PRs of both benchmarks are public. Models can know them.
- These are benchmark runs of public PRs. They are not the saved runs of
  [7-saved-runs.md](7-saved-runs.md).
