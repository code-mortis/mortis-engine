# Changelog

## Unreleased

## 0.1.14 - 2026-12-06

- Anthropic and Bedrock Claude requests no longer send the JSON Schema keywords that Claude structured outputs reject: `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `maxItems`, `uniqueItems` and `minItems` above 1. Each removed limit is added to the field description. Responses are still checked against the full schema. Before this change, structured requests with these keywords, such as reviews, failed with HTTP 400 on these connections. Other protocols send the schema unchanged.
- When Anthropic rejects a response schema because its compiled grammar is too large, Mortis sends the request once more without the constraint and with the schema in the system prompt. The rejection occurs before generation, so no tokens are charged twice. The process remembers up to 256 such schemas and sends them unconstrained at once. Unconstrained output is still validated, but it can fail validation more often than constrained output.
- Known schema rejections get the error codes `schema_too_large` and `schema_unsupported` # Changelog

## Unreleased

## 0.1.14 - 2026-12-06

- Anthropic and Bedrock Claude requests no longer send the JSON Schema keywords that Claude structured outputs reject: `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `maxItems`, `uniqueItems` and `minItems` above 1. Each removed limit is added to the field description. Responses are still checked against the full schema. Before this change, structured requests with these keywords, such as reviews, failed with HTTP 400 on these connections. Other protocols send the schema unchanged.
- When Anthropic rejects a response schema because its compiled grammar is too large, Mortis sends the request once more without the constraint and with the schema in the system prompt. The rejection occurs before generation, so no tokens are charged twice. The process remembers up to 256 such schemas and sends them unconstrained at once. Unconstrained output is still validated, but it can fail validation more often than constrained output.
- Known schema rejections get the error codes `schema_too_large` and `schema_unsupported` with fixed messages, in place of `provider_error`. They are never retryable, even when `retry_codes` includes 400. Provider error text is still not copied into errors.

## 0.1.13 - 2026-12-06

- New public module `mortis_engine.review.assessment_policy` for hosts that run their own review jobs, such as the Code Mortis app. It returns the assessment instructions, the `low_noise` refutation request and the built-in review rule, and re-exports the response checks. It has no I/O. Policy `mortis-assessment/v2` is the 0.1.12 behavior. Policy `mortis-assessment/v1` is the evidence bar from before 0.1.12, without refutation.
- Saved reviews and pinned assessment inputs record their assessment policy. A resumed review or retried assessment keeps it. A run saved by 0.1.12 resumes with v2, an earlier run with v1, and an unknown policy is rejected. New reviews send the same requests as 0.1.12.

## 0.1.12 - 2026-12-06

- Review discovery reports likely defects, including a failure on an unchanged line that a changed caller, lock, contract or control flow makes reachable or worse. Assessment still checks the trigger, consequence and source evidence of every candidate. New reviews use PR prompt `mortis-pr-prompt/v3` and a shorter built-in review rule, so the first incremental or unchanged-tree comparison after upgrading runs in full. Saved runs now record their prompt version. A resumed review keeps the prompt it started with, and a run saved before this release resumes with the v2 prompt.
- Assessment confirms a defect when normal operation can trigger it, such as concurrent requests or workers, configured settings, supported clients or ordinary inputs, and no supplied counterevidence rules it out. Unsynchronized access to shared mutable state no longer needs a demonstrated interleaving. Missing context makes a verdict uncertain only when it could rebut the defect. Speculative future changes, preference-only refactoring and disproven claims stay rejected.
- With `review_sensitivity = "low_noise"`, each confirmed candidate gets a second assessment that tries to refute it, and only a finding that survives is reported. This uses more assessment requests, so a tight `assessment_token_budget` may need to be raised. `balanced` and `broad` are unchanged.
- A discovery result that cannot be parsed gets one repair request when its token usage is known. Unknown usage still fails the batch without a retry.
- `prepare_batches` accepts the v2 PR prompt again for callers such as the Code Mortis app.
- On the Martian Code Review Bench offline set (50 PRs, Claude Opus 4.6 judge, `balanced`, revision 7e701d2), Core F1 rose from 46.2 to 53.1 and recall from 36.7% to 54.4%. Precision fell from 62.4% to 51.8%. The `low_noise` refutation was measured only with a proxy judge. Evidence: [mortis-benchmarks](https://github.com/code-mortis/mortis-benchmarks/blob/main/martian-crb/results/martian-crb-2026-12-05.json).

## 0.1.11 - 2026-12-03

- Review tool folder exclusions match only a folder whose own name starts with a dot and ends with `review`, such as `.codereview/` or `src/.aireview/`. Files such as `.github/actions/code-review/action.yml` are eligible again.
- Private key exclusions no longer exclude program source whose name contains a key suffix. Files such as `src/api.key.ts` are eligible again. Any other name with a `.pem`, `.key`, `.p12` or `.pfx` part stays excluded, whatever follows it, such as `certs/server.KEY.bak`, `server.key.bak1`, `server.pem.~1~`, `cert.pem.in` and `server.pem.json`.
- Reviews, graph extraction and security scan analysis use the narrowed exclusions. The file policy version changes from 2 to 3. New review plans and graph requests get a new policy digest, so the first incremental or unchanged-tree comparison after upgrading runs in full. Resumed reviews keep their saved plan. Run `mortis graph build` again before using `--graph`: a parser image built from an earlier release rejects graph requests that contain source for a newly eligible file, and graph context is then unavailable.

## 0.1.10 - 2026-12-03

- Code graph extraction resolves absolute Python imports of unique local modules from the repository root and regular package roots. Review context still uses relative-file imports only. Run `mortis graph build` again to create parser image `mortis-engine-parser:0.1.4`; saved reviews keep their retained graph context.
- Absolute resolution is off for repositories with a Python path deeper than 32 parts, which bounds the work of the parser and the host validator.
- The optional `graph` extra installs the pinned Tree-sitter grammars for callers that run the extractor in their own isolated process.
- Importing `mortis_engine.code_graph` no longer loads the review or Docker transport modules. Python callers of `mortis_engine.code_graph.enrich` must import it from `mortis_engine.code_graph.enrichment`.

## 0.1.9 - 2026-11-28

- Security scans check dependency coverage for each supported manifest against inventory from the same directory and ecosystem. They recognize PEP 751 Python lockfiles and can verify an empty npm project from its manifest and lockfile. A dependency fix stays uncertain when the affected package may have moved.
- New scans start semantic analysis with the assigned file and relevant Trivy checks. If a response reaches its output limit and token usage is known, Mortis can request a shorter response once per task within the same budget. Validated findings still go to assessment if a later source request fails.
- New scans retain evidence from overlapping scans and confirmed assessment retries in the same scope. Resume uses the history and analysis policy saved when the scan started. A missing source file or a Trivy check lost on resume can leave the scan partial, with its findings available and its grade withheld.
- Reviews and security scans redact GitHub App installation tokens from sanitized text, including diffs and serialized findings, even when the token is absent from the selected connection.

## 0.1.8 - 2026-11-27

- Working-tree reviews handle unstaged file-to-directory and directory-to-file replacements and honor Git's `text=auto` line-ending rules. Staged reviews omit files marked only with `git add -N` and include genuinely staged empty files.
- Reviews find more callers of deleted or renamed files, including shell paths with escaped spaces and Python relative imports, multiline imports and calls through aliases. Assessment receives the deletion or rename verified against the merge base and head when checking an unchanged caller.
- Incremental reviews recheck previously reviewed Python importers when a module-level function is removed, switches between synchronous and asynchronous, or changes how existing arguments bind to positional, keyword or variadic parameters. Compatible optional additions still permit reuse. The first comparison after upgrading establishes a fresh baseline. Interrupted reviews retain their saved plan.
- Review planning reads selected source directly from its validated Git blob, and graph-enabled reviews collect neighboring imports in one pass across the import edges.

## 0.1.7 - 2026-11-26

- Incremental branch reviews recheck previously reviewed Python importers when a module-level function's required parameters change or it gains or loses `*args` or `**kwargs`. Fully reverting a reviewed file change triggers a fresh review of the remaining branch diff when coverage would otherwise be reused. The first comparison after upgrading establishes a new baseline.
- Caller discovery recognizes absolute Python imports of deleted or renamed modules under `src/`, including imports in unchanged files.
- New reviews count source lines the same way Git does, including in files with bare carriage returns or Unicode line separators. Resumed reviews keep their saved line numbering. Citation repair distinguishes an unknown source from a line range outside the supplied excerpt.
- Graph-enabled reviews report where optional graph context was dropped to fit a discovery request. JSON records the path, reason and affected review units in `code_graph.discovery_omissions`.
- Identical review candidates have separate assessment attempts. Resuming an interrupted assessment retry reuses its saved response when available.
- Inference distinguishes DNS lookup failures from endpoint policy rejections and can retry temporary DNS failures. Failures known to occur before dispatch release the token reservation. An uncertain dispatch still blocks replay.

## 0.1.6 - 2026-11-25

- Branch, staged and working-tree reviews look for surviving references to deleted or renamed files, including in eligible unchanged files. Previews and review reports list the affected caller ranges separately. When caller coverage is partial, the CLI returns exit code 2 and reports any validated findings.
- A changed branch tree with an eligible deletion or rename gets a full comparison so callers are checked again. Unchanged-tree skips can reuse complete caller coverage from a compatible run. The first comparison after upgrading needs a new baseline, and interrupted reviews keep their saved scope.
- Rebuild the optional code graph parser with `mortis graph build` before using `--graph` after upgrading. The new image uses Python 3.15, Tree-sitter 0.27 and updated C# and PHP grammars.
- Review workflow evaluation harnesses and historical results moved to the companion `mortis-benchmarks` repository. The source distribution retains the Engine regression tests and their fixtures.

## 0.1.5 - 2026-11-24

- Use `mortis ask --base main --question-file question.txt` to ask about a local Git comparison. Answers cite eligible diff hunks by path, commit and line range. Use `--path`, `--line` and `--side` together to select lines across one or more hunks.
- Use `mortis describe --base main` to draft a title, narrative and grouped changes from the same comparison. The draft stays local.
- Both commands use the selected connection and the base commit's review settings. JSON uses `mortis.ask/v1` or `mortis.describe/v1`. Inspect `status` for `insufficient_context` and `limited_context` when present for hunks omitted by the context budget.

## 0.1.4 - 2026-11-24

- Use `mortis review --base main --incremental` to analyze files changed since a compatible, fully covered branch review. The summary still covers the branch comparison, and reports distinguish new analysis from reused coverage.
- Use `--skip-unchanged` to skip model calls when a compatible review already covered the same Git tree. The saved report links to the previous run. Both options are off by default and can be set independently in `[review]` or passed as Python `overrides`.
- Keep the chosen scope when resuming a review. Incomplete or incompatible history triggers a full comparison, and previews continue to show the full scope without reading history.

## 0.1.3 - 2026-11-21

- Harden local snapshots and private history. Working-tree reviews read files without following symlinks or running Git filters. Files that cannot be read remain visible as coverage gaps, with Git change and rename metadata when available. Private key files remain excluded even with backup suffixes.
- Preserve readable code graph facts when another file fails extraction. Interrupted reviews reuse their saved graph context when available. Run `mortis graph build` again before using `--graph` after upgrading.
- Check the original and current paths when verifying findings. Withhold saved assessment evidence that current exclusions disallow. Security scans keep validated results and withhold the grade when required supporting evidence is unavailable.
- Validate custom `extra_body` options before inference. Reject overrides of engine-managed fields, including whole `reasoning`, `text` and `output_config` values. Bedrock bearer authentication cannot use AWS signing header names.
- Check the release tag against the triggering commit and `origin/main` before running tagged code. Reject private files with mixed-case extensions or backup suffixes in distribution archives.

## 0.1.2 - 2026-11-19

- Run eligible review and scan assessments and AI fix checks as slots open. Related candidates remain ordered, verification preserves report order, and older runs resume with their saved assessment policy.
- Release execution slots while requests wait for retries or temporary token reservations. Smaller recovery batches share the original analysis concurrency limit and budget.
- Connect to validated endpoint addresses while preserving TLS hostname checks. The private-endpoint option permits HTTP only for private or loopback addresses. Protect Bedrock signing headers and the session-scoped prompt cache key for OpenAI Responses.
- Validate security evidence paths and line ranges and reject graph facts without validated source. Malformed saved reports fail Markdown export with a clear error while preserving the original report.
- Require Trivy 0.76.2 for scans and update the optional code graph parser. Rerun `mortis graph build` before using `--graph` with this version.

## 0.1.1 - 2026-11-17

- Bundle the portable Mortis Engine skill in the wheel and source distribution. Use `mortis agent install` to install or update it for detected coding agents.
- Use Bedrock Converse for inference, including tool calls, structured output and reasoning replay. Bedrock connections need a model or inference profile that supports the Converse features in use.
- Honor explicit Anthropic output limits. With no Mortis output cap and an unlimited token budget, Anthropic uses the selected model's reported output capacity and Bedrock lets the service choose its default.
- Pass operation deadlines through to HTTP and Bedrock inference, removing the adapters' additional timeout cap.

## 0.1.0 - 2026-11-15

Initial Mortis Engine release, available on [PyPI](https://pypi.org/project/mortis-engine/0.1.0/).

- Review working-tree, staged, branch and full-tree Git snapshots with pinned evidence.
- Assess and verify findings; preserve reports, local history and incomplete coverage.
- Export JSON/Markdown reports, retry failed assessments and record local finding decisions.
- Scan repository security with Trivy and the selected AI connection.
- Extract optional isolated code graph context and support an opt-in second discovery pass.
- Package the Python library and `mortis` CLI for Python 3.13–3.15, with Python 3.15 as the development default.


## 0.1.13 - 2026-12-06

- New public module `mortis_engine.review.assessment_policy` for hosts that run their own review jobs, such as the Code Mortis app. It returns the assessment instructions, the `low_noise` refutation request and the built-in review rule, and re-exports the response checks. It has no I/O. Policy `mortis-assessment/v2` is the 0.1.12 behavior. Policy `mortis-assessment/v1` is the evidence bar from before 0.1.12, without refutation.
- Saved reviews and pinned assessment inputs record their assessment policy. A resumed review or retried assessment keeps it. A run saved by 0.1.12 resumes with v2, an earlier run with v1, and an unknown policy is rejected. New reviews send the same requests as 0.1.12.

## 0.1.12 - 2026-12-06

- Review discovery reports likely defects, including a failure on an unchanged line that a changed caller, lock, contract or control flow makes reachable or worse. Assessment still checks the trigger, consequence and source evidence of every candidate. New reviews use PR prompt `mortis-pr-prompt/v3` and a shorter built-in review rule, so the first incremental or unchanged-tree comparison after upgrading runs in full. Saved runs now record their prompt version. A resumed review keeps the prompt it started with, and a run saved before this release resumes with the v2 prompt.
- Assessment confirms a defect when normal operation can trigger it, such as concurrent requests or workers, configured settings, supported clients or ordinary inputs, and no supplied counterevidence rules it out. Unsynchronized access to shared mutable state no longer needs a demonstrated interleaving. Missing context makes a verdict uncertain only when it could rebut the defect. Speculative future changes, preference-only refactoring and disproven claims stay rejected.
- With `review_sensitivity = "low_noise"`, each confirmed candidate gets a second assessment that tries to refute it, and only a finding that survives is reported. This uses more assessment requests, so a tight `assessment_token_budget` may need to be raised. `balanced` and `broad` are unchanged.
- A discovery result that cannot be parsed gets one repair request when its token usage is known. Unknown usage still fails the batch without a retry.
- `prepare_batches` accepts the v2 PR prompt again for callers such as the Code Mortis app.
- On the Martian Code Review Bench offline set (50 PRs, Claude Opus 4.6 judge, `balanced`, revision 7e701d2), Core F1 rose from 46.2 to 53.1 and recall from 36.7% to 54.4%. Precision fell from 62.4% to 51.8%. The `low_noise` refutation was measured only with a proxy judge. Evidence: [mortis-benchmarks](https://github.com/code-mortis/mortis-benchmarks/blob/main/martian-crb/results/martian-crb-2026-12-05.json).

## 0.1.11 - 2026-12-03

- Review tool folder exclusions match only a folder whose own name starts with a dot and ends with `review`, such as `.codereview/` or `src/.aireview/`. Files such as `.github/actions/code-review/action.yml` are eligible again.
- Private key exclusions no longer exclude program source whose name contains a key suffix. Files such as `src/api.key.ts` are eligible again. Any other name with a `.pem`, `.key`, `.p12` or `.pfx` part stays excluded, whatever follows it, such as `certs/server.KEY.bak`, `server.key.bak1`, `server.pem.~1~`, `cert.pem.in` and `server.pem.json`.
- Reviews, graph extraction and security scan analysis use the narrowed exclusions. The file policy version changes from 2 to 3. New review plans and graph requests get a new policy digest, so the first incremental or unchanged-tree comparison after upgrading runs in full. Resumed reviews keep their saved plan. Run `mortis graph build` again before using `--graph`: a parser image built from an earlier release rejects graph requests that contain source for a newly eligible file, and graph context is then unavailable.

## 0.1.10 - 2026-12-03

- Code graph extraction resolves absolute Python imports of unique local modules from the repository root and regular package roots. Review context still uses relative-file imports only. Run `mortis graph build` again to create parser image `mortis-engine-parser:0.1.4`; saved reviews keep their retained graph context.
- Absolute resolution is off for repositories with a Python path deeper than 32 parts, which bounds the work of the parser and the host validator.
- The optional `graph` extra installs the pinned Tree-sitter grammars for callers that run the extractor in their own isolated process.
- Importing `mortis_engine.code_graph` no longer loads the review or Docker transport modules. Python callers of `mortis_engine.code_graph.enrich` must import it from `mortis_engine.code_graph.enrichment`.

## 0.1.9 - 2026-11-28

- Security scans check dependency coverage for each supported manifest against inventory from the same directory and ecosystem. They recognize PEP 751 Python lockfiles and can verify an empty npm project from its manifest and lockfile. A dependency fix stays uncertain when the affected package may have moved.
- New scans start semantic analysis with the assigned file and relevant Trivy checks. If a response reaches its output limit and token usage is known, Mortis can request a shorter response once per task within the same budget. Validated findings still go to assessment if a later source request fails.
- New scans retain evidence from overlapping scans and confirmed assessment retries in the same scope. Resume uses the history and analysis policy saved when the scan started. A missing source file or a Trivy check lost on resume can leave the scan partial, with its findings available and its grade withheld.
- Reviews and security scans redact GitHub App installation tokens from sanitized text, including diffs and serialized findings, even when the token is absent from the selected connection.

## 0.1.8 - 2026-11-27

- Working-tree reviews handle unstaged file-to-directory and directory-to-file replacements and honor Git's `text=auto` line-ending rules. Staged reviews omit files marked only with `git add -N` and include genuinely staged empty files.
- Reviews find more callers of deleted or renamed files, including shell paths with escaped spaces and Python relative imports, multiline imports and calls through aliases. Assessment receives the deletion or rename verified against the merge base and head when checking an unchanged caller.
- Incremental reviews recheck previously reviewed Python importers when a module-level function is removed, switches between synchronous and asynchronous, or changes how existing arguments bind to positional, keyword or variadic parameters. Compatible optional additions still permit reuse. The first comparison after upgrading establishes a fresh baseline. Interrupted reviews retain their saved plan.
- Review planning reads selected source directly from its validated Git blob, and graph-enabled reviews collect neighboring imports in one pass across the import edges.

## 0.1.7 - 2026-11-26

- Incremental branch reviews recheck previously reviewed Python importers when a module-level function's required parameters change or it gains or loses `*args` or `**kwargs`. Fully reverting a reviewed file change triggers a fresh review of the remaining branch diff when coverage would otherwise be reused. The first comparison after upgrading establishes a new baseline.
- Caller discovery recognizes absolute Python imports of deleted or renamed modules under `src/`, including imports in unchanged files.
- New reviews count source lines the same way Git does, including in files with bare carriage returns or Unicode line separators. Resumed reviews keep their saved line numbering. Citation repair distinguishes an unknown source from a line range outside the supplied excerpt.
- Graph-enabled reviews report where optional graph context was dropped to fit a discovery request. JSON records the path, reason and affected review units in `code_graph.discovery_omissions`.
- Identical review candidates have separate assessment attempts. Resuming an interrupted assessment retry reuses its saved response when available.
- Inference distinguishes DNS lookup failures from endpoint policy rejections and can retry temporary DNS failures. Failures known to occur before dispatch release the token reservation. An uncertain dispatch still blocks replay.

## 0.1.6 - 2026-11-25

- Branch, staged and working-tree reviews look for surviving references to deleted or renamed files, including in eligible unchanged files. Previews and review reports list the affected caller ranges separately. When caller coverage is partial, the CLI returns exit code 2 and reports any validated findings.
- A changed branch tree with an eligible deletion or rename gets a full comparison so callers are checked again. Unchanged-tree skips can reuse complete caller coverage from a compatible run. The first comparison after upgrading needs a new baseline, and interrupted reviews keep their saved scope.
- Rebuild the optional code graph parser with `mortis graph build` before using `--graph` after upgrading. The new image uses Python 3.15, Tree-sitter 0.27 and updated C# and PHP grammars.
- Review workflow evaluation harnesses and historical results moved to the companion `mortis-benchmarks` repository. The source distribution retains the Engine regression tests and their fixtures.

## 0.1.5 - 2026-11-24

- Use `mortis ask --base main --question-file question.txt` to ask about a local Git comparison. Answers cite eligible diff hunks by path, commit and line range. Use `--path`, `--line` and `--side` together to select lines across one or more hunks.
- Use `mortis describe --base main` to draft a title, narrative and grouped changes from the same comparison. The draft stays local.
- Both commands use the selected connection and the base commit's review settings. JSON uses `mortis.ask/v1` or `mortis.describe/v1`. Inspect `status` for `insufficient_context` and `limited_context` when present for hunks omitted by the context budget.

## 0.1.4 - 2026-11-24

- Use `mortis review --base main --incremental` to analyze files changed since a compatible, fully covered branch review. The summary still covers the branch comparison, and reports distinguish new analysis from reused coverage.
- Use `--skip-unchanged` to skip model calls when a compatible review already covered the same Git tree. The saved report links to the previous run. Both options are off by default and can be set independently in `[review]` or passed as Python `overrides`.
- Keep the chosen scope when resuming a review. Incomplete or incompatible history triggers a full comparison, and previews continue to show the full scope without reading history.

## 0.1.3 - 2026-11-21

- Harden local snapshots and private history. Working-tree reviews read files without following symlinks or running Git filters. Files that cannot be read remain visible as coverage gaps, with Git change and rename metadata when available. Private key files remain excluded even with backup suffixes.
- Preserve readable code graph facts when another file fails extraction. Interrupted reviews reuse their saved graph context when available. Run `mortis graph build` again before using `--graph` after upgrading.
- Check the original and current paths when verifying findings. Withhold saved assessment evidence that current exclusions disallow. Security scans keep validated results and withhold the grade when required supporting evidence is unavailable.
- Validate custom `extra_body` options before inference. Reject overrides of engine-managed fields, including whole `reasoning`, `text` and `output_config` values. Bedrock bearer authentication cannot use AWS signing header names.
- Check the release tag against the triggering commit and `origin/main` before running tagged code. Reject private files with mixed-case extensions or backup suffixes in distribution archives.

## 0.1.2 - 2026-11-19

- Run eligible review and scan assessments and AI fix checks as slots open. Related candidates remain ordered, verification preserves report order, and older runs resume with their saved assessment policy.
- Release execution slots while requests wait for retries or temporary token reservations. Smaller recovery batches share the original analysis concurrency limit and budget.
- Connect to validated endpoint addresses while preserving TLS hostname checks. The private-endpoint option permits HTTP only for private or loopback addresses. Protect Bedrock signing headers and the session-scoped prompt cache key for OpenAI Responses.
- Validate security evidence paths and line ranges and reject graph facts without validated source. Malformed saved reports fail Markdown export with a clear error while preserving the original report.
- Require Trivy 0.76.2 for scans and update the optional code graph parser. Rerun `mortis graph build` before using `--graph` with this version.

## 0.1.1 - 2026-11-17

- Bundle the portable Mortis Engine skill in the wheel and source distribution. Use `mortis agent install` to install or update it for detected coding agents.
- Use Bedrock Converse for inference, including tool calls, structured output and reasoning replay. Bedrock connections need a model or inference profile that supports the Converse features in use.
- Honor explicit Anthropic output limits. With no Mortis output cap and an unlimited token budget, Anthropic uses the selected model's reported output capacity and Bedrock lets the service choose its default.
- Pass operation deadlines through to HTTP and Bedrock inference, removing the adapters' additional timeout cap.

## 0.1.0 - 2026-11-15

Initial Mortis Engine release, available on [PyPI](https://pypi.org/project/mortis-engine/0.1.0/).

- Review working-tree, staged, branch and full-tree Git snapshots with pinned evidence.
- Assess and verify findings; preserve reports, local history and incomplete coverage.
- Export JSON/Markdown reports, retry failed assessments and record local finding decisions.
- Scan repository security with Trivy and the selected AI connection.
- Extract optional isolated code graph context and support an opt-in second discovery pass.
- Package the Python library and `mortis` CLI for Python 3.13–3.15, with Python 3.15 as the development default.
