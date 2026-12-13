# Changelog

## Unreleased

- `--second-pass=parallel` (`[review].second_pass = "parallel"`) gives every discovery batch a second, independent look at the same time as the first. There is no wait for the whole first pass, as with `candidates` and `all`. The second look gets the same request under its own task key and does not see the first look's candidates, so the same defect can return as two candidates in other words; only exact repeats merge. First looks take connection slots and token budget before second looks. Coverage comes from the first look, and a failed second look makes the review partial with a `second_pass_<error>` error. The report sets `second_pass.selection` to `"parallel"`. The default does not change.
  - Hosts: `execution.execute` now passes each batch's own pass to `on_outcome(unit_key, outcome, discovery_pass)`. In parallel mode a pass-2 result can arrive before the pass-1 result of the same unit, and that unit can still fail in pass 1. Use pass-2 candidates only for units whose pass 1 completed.
- `--context-package` (`[review].context_package = true`, off by default) adds related files of the reviewed revision to each discovery request, chosen without the model: the nearest build manifests of the changed files, their relative imports (Python, JavaScript, TypeScript, Ruby `require_relative`) and test support files, up to 24 KiB for each batch. They follow the usual file policy and redaction, can be cited as evidence and cannot hold findings. The new report field `context_package_omissions` lists each batch that ran without its package, with the reason `provider_context_limit` (the package is dropped before the graph) or `unavailable`. `--no-context-package` turns it off for one run; `--preview` rejects both flags.

- A new review assesses each candidate against the findings and candidates of earlier reviews only. Before, a candidate also received the candidates and findings already assessed in the same review, and related candidates, such as two candidates in one file, were assessed one at a time. Now all candidates can use the configured `concurrency`, and the input of one candidate no longer grows with the number of earlier candidates. Within one review, the engine merges only exact repeats: confirmed candidates with the same path, start line, end line, text, quoted code, source revision and suggestion. Other duplicates of one defect in the same review become separate findings, and two different defects on the same lines stay two findings. A candidate that repeats a finding of an earlier review still keeps that finding's ID. The finding of merged repeats comes from the candidate listed first, whatever order the requests finish in. During assessment, the progress count `confirmed_findings` counts distinct findings.
  - Hosts: `run_policy.new_run` returns the new marker `_assessment_order_policy` (`"independent/v1"`). A host saves it with the run, as it does the other markers, and passes it back on resume. A run saved without the marker resumes with the earlier order. An unknown value stops the run with `ValueError`. The review plan saves the marker as `assessment_order_policy`.
  - `retry_assessment` of one candidate does not merge exact repeats, so a retried candidate that repeats a finding of the same review becomes a second finding.

- Each model request record has three new fields: `queued_at`, when the request started to wait for a connection slot or a token budget; `started_at`, when it was sent; and `finished_at`, when it settled. They are Unix times in seconds, so the records of resumed runs and of different processes share one timeline. The records appear in the report `usage` and in the saved run history. A request left running by a process that stopped has no `finished_at`. Records saved before this version have none of the three fields. Other fields do not change.

## 0.1.21 - 2026-12-12

- A review report has four new fields for hosts that publish it, such as Mortis Action: `open_findings`, `earlier_open_findings`, `fully_covered` and `verified_fixes`. They give the open findings with their severity, including earlier findings that are still open, whether the review covered every selected file, and the earlier findings that a verified fix resolved. Before, a host had to derive them from `findings`, `history` and `coverage`. Other fields do not change.
- `History.export_review` and `History.import_review` carry a finalized review and the triage decisions of its scope from one history to another, for a host that keeps no history between jobs. The next review of the imported scope can use it as its baseline.

## 0.1.20 - 2026-12-12

- Hosts that run their own jobs, such as the Code Mortis app, can now run the Engine workflows without a copy of them. `mortis` commands do not change, except where a line below says so.
  - **Session.** A host subclasses `mortis_engine.workflow.Session` and overrides `send`, which dispatches one prepared request. `ask`, the repair attempt, the request text and the strict schema stay in the Engine. `ask` raises `workflow.StageResultError`, a `ValueError`, when the result fails validation again after the repair attempt.
  - **Cancellation.** `workflows.verify`, `postprocess`, `generate_summary`, `generate_background`, `verify_finding`, `assess_candidate`, `security_scans.service.scan` and `execution.execute` take a `stopped` callback. A host raises `mortis_engine.review.errors.Cancelled` from the callback or from its session. `Cancelled` is not a `ValueError`: no workflow records it as a failed unit, and it always reaches the caller. In the `workflows` functions, a callback that returns true raises `Cancelled`. `execution.execute` keeps its earlier behavior: a callback that returns true ends the unfinished units as `cancelled`.
  - **One unit at a time.** `workflows.verify_finding` and `workflows.assess_candidate` verify one finding and assess one candidate, for a host that keeps its own rows and schedule.
  - **Summary.** `generate_summary(previous=..., previous_paths=...)` offers the summary of an earlier revision to the model, which keeps it word for word when it still describes the complete change.
  - **Background.** `generate_background` accepts `instructions`, `schema`, `validate` and `evidence`, for a host that asks for more fields in the same request.
  - **Planning.** `planning.plan_review` accepts resolved `rules`, `instructions_for(path)` and `batch_by_file`. The option `_trusted_rule_path` names a JSON rule file that is read at the trusted base. When the file is absent there, the plan has no project rules.
  - **Review loop.** `execution.execute` accepts `authorize`, called on a worker thread before each source read that the model requests, and `on_outcome(unit_key, outcome, discovery_pass)`, called when a unit result arrives.
  - **Scans.** `scan` accepts `advisory_lookup`, `history_for` and `on_unit`, which receives each analyzed unit, assessed candidate and verification. `scanner.trivy` accepts `binary`, `version`, `cache_dir`, `env` and `run`. `scanner.use_identity_key` replaces the local key file with the secret of the host, so saved secret identities stay valid. A confirmed code finding also continues an earlier finding with the same fingerprint when the IDs differ, for a host that keeps its own finding IDs.
  - **Model discovery.** `discovery.list_models` raises `DiscoveryError`, a `ValueError` with a `status`: `disconnected`, `unsupported` or `unavailable`. An endpoint that the policy refuses is `unavailable`.
  - **Exclusions.** Workflows accept a merged exclusion text of up to 8,001 characters. Repository settings keep the 4,000-character limit.
  - **Related history.** `review.assessment.related_history` accepts the keyword `connected_keys`, a set. The function adds to it the path and anchor keys that connect the related history. The return value does not change.
  - **Scan problem codes.** A security scan report has `problem_details`, with one `{"code", "message"}` item for each `problems` entry, in the same order. `message` is the same value as the entry. The codes are the `PROBLEM_*` constants in `security_scans.service`, for example `snapshot`, `scanner` and `grade_unknown`. A `snapshot` message is an object `{"path", "reason"}`, as in `problems`; the other messages are text. `problems` does not change. Reports saved before this version do not have `problem_details` or `invalid_history`.
  - **Invalid scan history.** An earlier finding that fails its own checks no longer stops a security scan. The scan sets it aside: it does not use or change the finding, and leaves it out of `findings`. The report lists it in the new field `invalid_history` as `{"id", "reason", "record"}`, and the scan is partial, so `mortis scan` exits with code 2, not 1. If Trivy fails, the scan still fails with code 1. `record` keeps the set-aside finding. A later scan that reads the report sets the finding aside again and keeps its redaction rule. A set-aside finding that cannot be safely redacted for the report, for example one with a control character in its path, stops the scan before any model request. A history that is not valid as a whole still stops the scan. Invalid secret metadata in any earlier finding also still stops the scan, before any source is read. It now raises `security_scans.service.HistoryError`, a `ValueError` with a `finding_id`.
- A new review and a new `mortis verify` ask for verification explanations in the configured `language`. Runs started before the upgrade keep their request on `--resume`. `run_policy.new_run` returns the new marker `_verification_language_policy`; a host saves it with the run, as it does the other markers.
- When Trivy fails, the security scan report is now redacted in the same way as a completed report. Before, it returned the earlier findings without redaction.
- A security scan with a time limit above five minutes can now use it. Before, Trivy stopped itself after five minutes.
- A repository path that cannot be used as evidence, for example one with a backslash, no longer stops a security scan. The scan reports the path as a problem and is partial.
- The coverage of a security scan names the files that the `exclusions` setting removed from AI analysis. Before, it gave them the reason for unsupported file types.
- `mortis scan --discard-invalid FINDING_ID` removes a set-aside earlier finding from the scan history. Later scans of the same scope keep the discard, also when they combine the history of several earlier runs, and do not report the finding again. Use the ID from `invalid_history`; a finding without a text ID cannot be removed. An ID that the history does not set aside, for example one discarded before, is an error. `--discard-invalid` cannot be used with `--resume`. `mortis scan` still removes the secret value of a discarded secret finding from model requests, because it keeps the redaction rules of earlier runs. `operations.run` accepts the same IDs as `discarded`, and `--resume` uses the saved list.
- `mortis triage` of a finding that is not in the current scan history now reports an error. Before, it stopped with an internal error.
- An HTTP 402 response from a provider now gives the error code `quota`, is not retried, and has `consumption_unknown=False`. Before, it gave `provider_error` and marked the token use as unknown, so a host stopped the run with unknown usage.

## 0.1.19 - 2026-12-11

- New public module `mortis_engine.review.run_policy` for hosts that plan their own review runs, such as the Code Mortis app. `new_run` returns the policy markers and the resolved second pass of a new run. `mortis review` now takes them from the same function, so its behavior does not change. `new_run` rejects a `review_sensitivity` or `second_pass` value that repository settings do not allow. A host that saves these options with each run adopts new Engine policies with the upgrade, and its saved runs keep their own.
- `mortis connect` rejects an extra header value shorter than 8 characters, as it does for an API key. Mortis removes every occurrence of these values from source and reports, so a short value such as `beta` changed ordinary text. Whitespace at the ends does not count. A profile with a shorter saved header value must get a longer value, or remove that header, the next time you save it with `mortis connect`. The error names the header. An extra header value entered as JSON must be a string. Hosts can apply the same rule with `mortis_engine.security.check_new_secret`, which accepts an empty value.
- Redaction of a credential that has an empty line, such as a key with a blank line between its parts, no longer adds `[redacted]` on that empty line. A credential saved with whitespace at its ends is now also removed without that whitespace, when the trimmed value has at least 8 characters.
- New public names for hosts: `assessment_policy.status_on_recurrence`, `llm_http.response_json`, `llm_http.request_id`, `llm_http.bounded` and `llm_bedrock.aws_session`.

## 0.1.18 - 2026-12-11

- Anthropic and Amazon Bedrock connections now request prompt caching. The instructions and tools are cached for every request that shares them, and a request with source tools also caches its earlier tool rounds. A request without tools caches only the instructions, because its content is unique. The provider caches a prefix only above the model's minimum size, 512 to 4,096 tokens. A cache write costs more than uncached input, so a request with tools where the model makes no tool call can cost up to 25% more input; later rounds read the cache at a fraction of the price. Read `cache_read_tokens` and `cache_write_tokens` in the report usage to see the effect. If an Anthropic-compatible endpoint rejects `system` as a list of text blocks, or a Bedrock model rejects `cachePoint` blocks, set the connection option `"prompt_caching": false` to send the earlier request form. OpenAI Chat Completions connections to `api.openai.com` now send the session-scoped `prompt_cache_key`, which `extra_body` cannot replace. Other providers on the Chat Completions protocol are not changed. Saved runs resume without change.
- Candidate assessment requests are smaller. A request for a later candidate listed each related assessment that had created a finding in the same review three times: in the finding, again inside that finding's snapshot, and again as a prior candidate. A finding carried from an earlier review was listed twice. New reviews supply each one once. Only exact repeats are removed: a prior candidate stays when the finding does not hold all of its proposal, and validation still uses the full history. In two measured reviews of 12 pull requests, this removes 35% to 37% of the assessment context. New review plans record the policy (`single-history/v1`). A run started before the upgrade keeps its request form on `--resume` and when an assessment is retried, and the first incremental or unchanged-tree comparison after upgrading runs in full. Hosts that call `workflows.postprocess` with their own options keep the earlier form.
- Reviews now run a second discovery pass by default. The pass revisits only the units where the first pass nominated a candidate (`second_pass = "candidates"`). On the ReviewBench dev set, two runs found 40 and 36 of 126 known defects, against 29 to 32 without the pass, with grounded precision of 81.0% and 75.6%. The pass about doubles token use and review time. Use `--second-pass=off` or `[review].second_pass = false` to disable it. A review with `--incremental` or `--skip-unchanged` runs no second pass unless you select one. A run started before the upgrade keeps no second pass on `--resume`. Hosts that call `engine.run` with their own options are not changed. Reports of default reviews now have the `second_pass` object, and a second pass that fails or reaches a configured token or time limit makes the review partial (exit status 2) with `second_pass_*` entries in `errors`; first-pass results stay. `mortis config show` prints `"second_pass": null` when the repository does not set it.
- A new review with `review_sensitivity = "low_noise"` no longer reports low-severity issues such as style and formatting. Before, the prompt told the model to exclude minor consequences and also said that low-severity issues were in scope. Saved runs keep the scope they started with.
- Scans now require Trivy 0.77.0. Upgrade Trivy before the next `mortis scan`.
- Security scans work again for Go repositories. Trivy lists a Go main module without a version, and Mortis rejected the whole report. A dependency without a version now makes coverage partial and no longer fails the scan.
- Trivy's notice that a severity came from another vendor no longer makes a scan partial. Other Trivy warnings still do.
- The locked dependencies are updated: botocore 1.44.22, cryptography 51.0.1, httpx 0.29.0 and idna 3.21. The code graph parser image uses the current Python 3.15 base image. Its Tree-sitter versions do not change, so an existing `mortis-engine-parser:0.1.5` image stays compatible.
- A security scan no longer marks a finding as resolved in the same scan that confirms it again. Before, AI analysis that confirmed an earlier scanner finding kept that finding's old `fixed` verdict, so the scan resolved it and left it out of the grade.
- A security scan no longer reports complete when two files differ only in letter case or Unicode normalization, for example `infra/Main.tf` and `infra/main.tf`. On a case-insensitive file system, such as the macOS default, one file replaced the other and Trivy checked only one. Mortis now scans neither file and reports each path as a problem, so the scan is partial on every platform.
- An empty `XDG_STATE_HOME` no longer stops security scans. Scans now use `~/.local/state`, as reviews do.
- `mortis connect` rejects an API key shorter than 8 characters. Mortis removes every occurrence of the key from source and reports, so a short placeholder such as `x` changed file paths like `src/index.ts` and caused requests to be withheld. Use a placeholder of at least 8 characters for a local provider without authentication.
- `mortis review --preview` rejects run limits that a preview does not use, such as `--token-budget` and `--timeout-seconds`. Before, the preview ignored them without a message. `--max-files` still applies.
- The text review report shows reviewed and reused files separately, for example `Coverage: 0 reviewed, 12 reused, of 12 files.` Before, a `--skip-unchanged` review showed `0/12 files fully reviewed`. JSON is unchanged.
- When `--output` export fails, `mortis review` and `mortis scan` now print the report on stdout first. The exit code stays 1 and stderr still names the saved run.
- A new `mortis summary` report records the reviewed head commit in `ref` instead of `HEAD`. Resumed summary runs keep their saved `ref`.
- The documentation now states that exit code 2 also means a command usage error, with a usage message on stderr and no JSON on stdout.
- The package now declares macOS and Linux as its supported platforms. Reviews and scans do not support Windows yet.
- Reviews now exclude credential-like files without a usual extension: `id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519`, `.netrc`, `.npmrc`, `.pypirc`, `.pgpass`, `.htpasswd` and `*.env`. Copies such as `id_rsa_backup`, `netrc.bak` and `prod.env.bak`, and the files in a `*.env` directory, are excluded too. An earlier open finding in one of these files can no longer be verified; dismiss it with `mortis triage` after you check it.
- Working-tree reviews honor the default global Git ignore file (`~/.config/git/ignore`). A `core.excludesFile` in your global Git configuration replaces it, as in Git.
- A recurring review finding that was resolved is reopened.
- A summary request loads credentials when all selected files fail planning.
- A review whose time limit expires during planning now saves a failed `deadline` report. Before, the run kept no report and could not be resumed. A run resumed after its time limit keeps the results it already validated and sends no new analysis requests.
- An untracked file whose name Mortis cannot use, for example one with a backslash or the macOS `Icon\r` file, is excluded instead of stopping the review.

## 0.1.17 - 2026-12-09

- A discovery result that fails validation, or cannot be parsed, after the model has used every source round now still gets its one repair request. The repair request offers no source tools. Before, the file failed with `invalid_result` or `malformed_response`, and every finding in that result was lost, even when only one finding had a wrong line range. Models that read much source, for example GPT-6.2 Sol, reached this limit often. New review plans record `final_repair_policy = "final-repair/v1"`; a run started before the upgrade keeps the earlier behavior on `--resume`, and the first incremental or unchanged-tree comparison after upgrading runs in full.
- Reviews now also report low-severity issues in the changed code: style, formatting, naming, readability, maintainability, test, documentation and accessibility problems. Before, discovery was told not to report style preferences or optional improvements, and assessment rejected them. Assessment now confirms such an issue when the current source verifies it. Speculation stays excluded at every sensitivity. Pure personal preferences are no longer excluded. Reviews therefore publish more findings and use more tokens. On the ReviewBench dev set (12 PRs, 126 golden issues, `muse-spark-1.3-contributor`), three runs of this change found 32, 30 and 29 golden issues, against 20 in each of two 0.1.16 runs. Pooled grounded precision fell from 83.3% to 73.5%, and token use was about 2.1 times that of 0.1.16. This is supporting evidence from a small set and an LLM judge; there is no holdout result. Details: [mortis-benchmarks](https://github.com/code-mortis/mortis-benchmarks/blob/main/reviewbench/results/README.md).
- New review plans record the review scope policy (`review-scope/v1`). A run started before the upgrade keeps its original scope on `--resume` and when an assessment is retried, and the first incremental or unchanged-tree comparison after upgrading runs in full. Hosts that use `mortis_engine.review.assessment_policy` keep the original scope.
- Code graph extraction now reads valid syntax that the pinned Tree-sitter grammars reject. Before, such files were reported as partly parsed, and the declarations around the error could be missing from the graph. The newest grammar releases do not fix these cases yet. Covered syntax:
  - JSX (`.jsx`, `.tsx`): a bare `&` in a quoted attribute, for example `<Link to="/?a=1&b=2">`.
  - TypeScript: `export type * from`, `in`/`out` variance annotations, `interface A extends import("x").B`, escapes in template literal types, `global { }` inside `declare module`, anonymous `export default function` overload signatures, and keywords such as `abstract` used as property names.
  - JavaScript and TypeScript: a class field without `;` before a computed key, and reserved words as export names, for example `export { a as null }`.
  - Python: `lazy import` (3.15) and type parameter defaults (3.13).
  - C23 `auto` declarations, C++23 explicit object parameters (`this S& self`) and `if consteval`, Rust `safe` items in `unsafe extern` blocks, and Java module imports.
- A file whose whole parse tree is an error no longer stops code graph extraction for the whole repository. Diagnostics for deeply nested files are also faster.
- The extractor version is now `tree-sitter/0.27.0-mortis/11`. Run `mortis graph build` again to create parser image `mortis-engine-parser:0.1.5`; saved reviews keep their retained graph context.

## 0.1.16 - 2026-12-07

- `--second-pass=candidates`, or `[review].second_pass = "candidates"`, limits the optional second discovery pass to units whose first pass nominated a candidate. The bare `--second-pass` and `second_pass = true` still revisit every validated unit. The report adds `second_pass.selection` only for the new selection.
- When a discovery request for several units, in the first or the second pass, still fails validation after its one repair, Mortis now sends one narrowed request for each unit instead of failing all of them as `invalid_result`. The invalid draft is not carried over, and no request is sent when the consumption of the failed answer is unknown.
- Reviews now include test files as review targets by default, for example `test_*.py`, `*.test.ts` and files under `__tests__/`. Before, they were excluded with the reason `default_test`. A review of a PR that changes tests therefore uses more tokens. Fixtures, snapshots, `testdata` and generated files stay excluded. To exclude tests again, add their globs to `[review].exclusions` (or `[review.rules].exclude`) on the base branch, for example `exclusions = "tests/**, **/test_*.py, **/*.test.ts"`. Tests excluded this way are also no longer read as supporting evidence. A run started before the upgrade keeps its saved plan on `--resume`. Tests are still never executed.
- `mortis ask` and `mortis describe` also read test files now. `mortis verify` keeps the earlier rule: it reads tests only as supporting evidence.
- New review plans record the test target policy, so the first incremental or unchanged-tree comparison after upgrading runs in full.
- Code graph context (`--graph`) now also admits test files. The graph reads the whole repository, so a repository with many tests can exceed the default graph limits of 1,000 files or 8 MB of source. Graph context is then unavailable for that review, and the review continues without it. Raise `[review.code_graph_limits]` or exclude tests to keep graph context. The parser image does not need a rebuild.
- On the 25-PR ReviewBench test set, `--second-pass` on the released 0.1.14 raised holdout grounded recall from 19.0% to 23.6% (41 to 51 of 216 golden issues) and grounded precision from 81.6% to 86.8%. On the dev set it used 6.40M tokens against about 3M for one pass. This is supporting evidence from one run per arm and an LLM judge. The `candidates` selection and the test file default have no live measurement yet. Details: [docs/second-pass.md](docs/second-pass.md#live-measurement).

## 0.1.15 - 2026-12-06

- Fixes Anthropic answers that were sent without the schema constraint after a `schema_too_large` rejection. In live tests with Claude Haiku 5.5, about a quarter of these answers put prose before the JSON object, so the result failed as `malformed_response`. The fallback instruction now asks for only one JSON object, from `{` to `}`. If an answer still has prose or a Markdown fence before the object, Mortis takes the object that starts a line and runs to the end of the answer, and checks it against the full schema. Constrained answers are parsed strictly, as before.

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
