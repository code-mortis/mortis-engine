# Why reviews miss defects

This file explains why the four ReviewBench `dev` runs of
[20-measured-baseline.md](20-measured-baseline.md) missed golden defects. It tells which
part of a design can raise recall: what reaches discovery, what discovery reports, or
what assessment keeps.

Evidence status: **offline analysis of saved runs**, done on 2026-12-13. No provider,
engine or judge ran. The inputs are the four engine reports, their run histories (opened
read-only) and the ReviewBench golden findings. The classifications of section 3 and the
manual review of class D are one reviewer's judgment.

## 1. What a discovery request contains

Checked against the engine source:

- Each reviewed file is sent whole. `split_units` (`review/planning.py:458-510`) cuts the
  head file into contiguous chunks of up to 48 KiB, and together the chunks cover every
  line. Batches hold several files, up to 96 KiB (`review/planning.py:611,713-723`).
- The model can read more source: `read_source` up to 400 lines a read, 10 reads and
  64 KiB a round; `search_source` 2 searches a round; 4 rounds at `effort = high`
  (`review/engine.py:31-35,167`, `review/source_navigation.py:17`).
- A finding must be inside an assigned unit (`review/engine.py:417`).

So when a file completed review, all its lines were in the request.

## 2. Was the code of each missed defect in the request?

345 misses in the four runs (88, 86, 88 and 83), 103 different golden findings.

| Class | Pooled | Share |
| --- | ---: | ---: |
| A: the golden lines, and every other file the golden text names, were in the request | 257 | 74% |
| B: the file was reviewed but its lines were not sent | 0 | 0% |
| C: the golden file was not a review target | 4 | 1% |
| D: a needed file, or the PR description, was in neither the request nor the reads | 84 | 24% |

- The four runs agree: A is 60 to 68 and D is 19 to 23 in each.
- In A, the model also had a finding of its own near the defect: 99 of the 257 misses have
  a published finding within 5 lines, and 179 have one in the same file. The model looked
  at the code and reported another issue.
- About half of the A misses are outside the four core categories of the discovery
  prompt (correctness, reliability, security, performance): maintainability 39, testing
  33, accessibility 31, API 11, documentation 4.
- D misses need unchanged files that no request fetched: manifests (`package.json`,
  `pyproject.toml`, a gemspec), callee signatures, controllers, test-suite code and
  constants. 8 need the PR description, which these runs do not send. 8 need a file that
  was reviewed in another batch of the same PR.
- Misses are stable. 64 golden findings were missed in all four runs: 46 of class A, 17
  of class D and 1 of class C.
- D is a lower bound: it only counts golden findings whose text names a file or the PR
  description.

## 3. Did assessment reject real defects?

51 misses had a rejected or uncertain candidate within 5 lines. In 34 of them the
candidate described a different issue. In 17 (about 4 for each run, 3% of the golden
findings) the candidate described the golden defect:

| Reason | Pooled |
| --- | ---: |
| Rejected as pre-existing (attribution). All 5 golden findings are labelled `exacerbated-by-pr` | 5 |
| Rejected for missing or refuting evidence | 3 |
| Rejected as not a defect, speculative or by design | 6 |
| Still uncertain after the evidence rounds (one golden finding in 3 runs; the test-suite source never arrived) | 3 |

Six of the 17 lacked a caller, producer or framework file, which overlaps with class D.
The independent-assessment runs had 8 and 5 of these, against 0 and 4. That is too few to
separate from the change of candidates between runs.

## 4. Conclusions

1. **Recall is limited mainly by what discovery reports (74% of misses).** The code was
   in the request, and in most cases the model reported something nearby. A design that
   only changes what reaches discovery (slices in design 1, the agent that fetches
   source in design 2) does not act on these misses. Changes that act on them: more
   independent looks at the same code (the second pass already gives the best measured
   gain), narrow tasks or specialist checks (design 3), and the scope of the prompt for
   non-core categories.
2. **Context is the second limit (at least 24%).** The missing pieces are specific:
   manifests, callee signatures, controllers, test helpers and constants of unchanged
   files. This is the part that slices with one-hop definitions (design 1) or a
   bounded fetch of those files could address.
3. **Assessment loses little recall (about 3% of golden findings).** The attribution rule
   for `exacerbated-by-pr` defects and "speculative" verdicts are the two largest parts.
   It is not the place to raise recall first.

## 5. Limits

- "In the request" means that the lines were sent. It does not mean that the model
  attended to them.
- Read coverage comes from the arguments of `read_source` calls; the history does not
  store the returned text.
- The comparison of a candidate with a golden finding is manual, and the 5-line rule can
  miss a candidate a little farther away.
- 12 PRs and 4 runs. One CSS-heavy PR and one PR with many callers contribute many rows.
  The misses inherit the judgment of the live judge.
