# Transport and scheduling

This file records the limits that come from the request layer, not from the amount of
work. Paths are relative to `src/mortis_engine/`.

Evidence status: **Checked** for `admission.py:16`, `llm_http.py:189,291-301`,
`workflow.py:175-178,255-265`, `review/service.py:40-42`, `review/execution.py:90,221`
and `review/settings.py:44,52`. All other references are **Reported**.

## Concurrency

- The model is asyncio in one event loop. Each slot has one request in flight.
- `concurrency` defaults to 2 and accepts 1 to 8 (`review/settings.py:52`). Discovery uses
  it at `review/execution.py:221`, verification at `review/workflows.py:301` and
  assessment at `review/workflows.py:594`.
- `CAPACITY = 8` (`admission.py:16`) is a set of file-lock slots for each connection key.
  All stages, runs, processes and repositories share these slots.
- The effective maximum for one run is the smaller of `concurrency` and the free slots.

Requests run strictly one at a time in these places:

- The source rounds and repairs of one discovery batch.
- The members of one connected group in assessment. See [3-assessment.md](3-assessment.md).
- A legacy assessment with `assessment_token_budget`.
- A stage with a token budget and `max_output_tokens = 0`, because one request reserves
  all remaining budget (`workflow.py:196-209`).

## Reservations

- A reservation is the encoded body size in bytes, plus fixed overheads, plus
  `max_output_tokens` (`gateway.py:33`, `workflow.py:204`). It counts one byte as one
  token, so it is about 3 to 4 times the real input (estimate).
- `token_budget` defaults to None. Then nothing waits for budget.
- With a budget, the reservations of the requests in flight count fully.

## Timeouts and retries

- A review request has 300 seconds by default (`review/service.py:40-42`). The fallback in
  the discovery loop is 120 seconds (`review/execution.py:90`). The range is 5 to 900.
- The HTTP timeout of each operation equals the full remaining time (`llm_http.py:589`).
  One stuck request can hold its slot for the full limit.
- A request has at most 3 attempts, with a backoff of 1 second, then 2 seconds
  (`workflow.py:109-119`).
- Only 429 and connection errors are retried (`llm_http.py:638,652-654`).
- A 5xx response or a timeout sets consumption to unknown and is not retried
  (`llm_http.py:612-613,640,656`).
- No streaming: the body sets `"stream": False` (`llm_http.py:189`), and an event-stream
  response is rejected.

## Unknown consumption stops the stage

`Session._dispatch` refuses a new request when an earlier request of the same stage has
unknown consumption and is not running (`workflow.py:175-178`). The check does not depend
on a token budget.

Result: one timeout or one 5xx response fails every later request of that stage. In the
cancelled run, this stopped the second pass after 10 of 27 batches. A benchmark case was
lost to two 503 responses for the same reason.

## One model and one effort for all stages

- `effort` defaults to `medium`, and every stage uses the same value
  (`review/settings.py:44`, `review/workflows.py:82,205,383,419`, `review/engine.py:360`).
- A run has one model and one connection (`review/settings.py:43`, `workflow.py:65`).
- The default output limit is 16384 tokens (`workflow.py:264`).
- A different model for a stage needs explicit, saved options for that stage, with its own
  credential lookup and no fallback.

## Prompt caching

- Anthropic protocol: a breakpoint on the system text, and on the last user block only
  when tools are present (`llm_http.py:291-301`).
- Bedrock converts these markers to `cachePoint` (`llm_bedrock.py:117-124`).
- OpenAI protocol: `prompt_cache_key` (`llm_http.py:223-224,254-255`).
- Cache read and cache write tokens are recorded (`llm_http.py:336-364`).
- Gap: requests made with `ask()` have no tools and one user message. Only the
  instructions are cached.

## Not present

- No provider batch API and no asynchronous job API. Each call is one synchronous POST.
- No material SQLite cost: two commits for each attempt, which is seconds at hundreds of
  requests (estimate).

## Benchmark records

From the companion `mortis-benchmarks` project. No file records the time of each stage.

| Source | Cases | Requests | Total case time | Tokens |
| --- | ---: | ---: | --- | --- |
| `martian-crb/results/README.md:72` | 50 | 608 | About 5 hours | 11.2M input, 2.4M output (2.2M reasoning), 4.0M cache read |
| `martian-crb/results/README.md:38` | | 897 | About 8 hours | 15.9M input, 4.2M output (3.7M reasoning), 4.6M cache read |
| `review-improvements/results/README.md:94-122` | | 3 to 6 for each case | 12.65 to 100.36 seconds | |

Inference: a case has about 12 requests in about 6 minutes, and reasoning is about 90% of
the output. Request chains and the time to generate reasoning set the duration. The pool
size alone does not.
