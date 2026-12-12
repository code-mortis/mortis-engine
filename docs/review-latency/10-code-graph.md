# The code graph today

The engine has an optional code graph. This file records what the graph is, what it costs
and where a review uses it today. It is the base for the proposals that use graph data.

Paths are relative to `src/mortis_engine/` unless stated. All `path:line` references use
commit `6986cb4`.

Evidence status: **Reported**. One read-only investigation on 2026-12-12 read the source.
No test, no Docker run and no provider call ran.

## Summary

- Today the graph only adds text to requests. That text is sent again in every source
  round, so it can only add tokens.
- It changes no planning, unit split, batching, round count, tool or deduplication.
- It has files, declared symbols with line ranges and import sites. It has no call edges,
  references, inheritance, types or test links.
- Imports resolve only for relative Python and JS/TS imports and for unique absolute
  Python modules.
- Extraction is cheap: about 2.05 s for 456 files and about 0.65 s for 133 files.
- No benchmark measures its effect on quality, tokens, rounds or time. `--graph` also turns
  off incremental reuse.

## What the graph contains

| Has | Does not have |
| --- | --- |
| Files (`code_graph/contracts.py:91`) | Call edges |
| Declaration symbols: name, kind, byte range and line range (`contracts.py:134`) | References |
| Import sites (`contracts.py:145`) | Inheritance |
| A count of calls for each file (`unresolved_calls`, `contracts.py:98`; `extract.py:298`) | Types |
| | Test links |

- Languages: the extractor uses Tree-sitter 0.27 with 12 pinned grammars
  (`code_graph/requirements.txt:2-14`). The languages are py, js/jsx, ts/tsx, go, rs, java,
  c, cpp, rb, cs, php and sh (`code_graph/syntax.py:7-22`). Ruby and bash have no import
  kinds (`syntax.py:18,21`).
- Import resolution:
  - `relative_target` resolves only unambiguous relative imports for Python and JS/TS
    (`syntax.py:79-107`).
  - `python_module_targets` resolves absolute Python modules that are unique in the
    repository (`syntax.py:37-76`).
  - `import_target` leaves all other languages unresolved (`syntax.py:110-122`).
- `syntax_tree` and `recover_grammar_gaps` mask valid syntax that the grammars reject. The
  masks keep the same length, so they keep byte offsets (`extract.py:35-89,109-223`).
- Versions: `EXTRACTOR_VERSION = "tree-sitter/0.27.0-mortis/11"`, and 5 older versions are
  still accepted (`contracts.py:25-30,243-246`). The schema is `code-graph/v2`
  (`contracts.py:160`).
- Limits:
  - Defaults are 1000 files, 1 MiB per file and 8 MiB total.
  - Maximums are 5000 files, 4 MiB per file and 32 MiB total (`contracts.py:14-19,38-47`).
  - Other limits are 20k tree entries, 100k facts, 32 MiB result and 120 s
    (`contracts.py:20-24`).
  - Settings field: `settings.py:53`. CLI flags: `cli/review.py:331-334`.
- Symbol identity is per snapshot (path, bytes, kind), not per name (`contracts.py:138-142`).

## Build and cost

- `mortis graph build` builds `mortis-engine-parser:0.1.5` (`cli/analysis.py:98-107`,
  `build.py`, `transport.py:17`).
- Each run starts one `docker run` with no network, a read-only root, 512 MB memory, 1 CPU
  and no capabilities. It uses `--pull=never`, has no mounts and gets the request on stdin
  (`transport.py:61-65`).
- The host reads every admitted blob of the whole tree at HEAD. It checks each blob SHA and
  redacts secrets (`enrichment.py:34-76`).
- There is no cache per blob and no incremental build. `history.review_graphs` stores only
  the enrichment output of one run, for resume (`history.py:97`, `service.py:270-278`).
- Recorded extraction times (`mortis-benchmarks/code-graph/results/README.md:63-71`):

| Repository | Files | Extraction time |
| --- | --- | --- |
| Code Mortis | 456 | about 2.05 s |
| Engine | 133 | about 0.65 s |

- Non-Docker path: the `graph` extra lets in-process callers, for example the app worker,
  import `extract` directly (`pyproject.toml:31-32`). The review always uses Docker.
- `--graph` forces a full review, with no incremental reuse (`comparison.py:27-28`).

## Where a review uses the graph

- Path through the code:
  - `--graph` (`cli/review.py:331`) goes to `review_local(graph=)` (`service.py:94`).
  - `enrich` runs after `plan_review` (`service.py:266-276`).
  - `engine.run(graph_by_path=)` (`service.py:297`) calls `prepare_batches`
    (`engine.py:304-310`).
- `enrich` keeps only `provenance == "relative_path"` edges. It drops absolute Python edges
  (`enrichment.py:112`). It adds up to 3 whole neighbor files per changed path, at most
  12 KiB per path and 48 KiB per run (`enrichment.py:27-29,118-133`).
- The model receives `payload["code_graph"][path]` with `notice`,
  `sources[{path, text, relationship:"imports_file"}]`, `capabilities` and `gaps`
  (`enrichment.py:135-143`). It also gets citation entries and one instruction sentence
  (`engine.py:53,346`).
- The graph changes no planning, unit split, batching, round count, tool or dedup. It only
  adds text. That text is in message 0, which every source round sends again
  (`engine.py:639-640`).
- If a request is too large, the graph is dropped first (`engine.py:362-370`).
- Assessment and verification get only `related_paths`, which is a list of up to 20 path
  names with no source (`workflows.py:88-96,122,173`). No assessment instruction refers to
  `related_paths` (inferred from grep).

## Other mechanisms that do graph-like work

| Mechanism | What it does today | What a graph could do instead |
| --- | --- | --- |
| `affected_callers.discover` | For deleted or renamed paths, finds text and Python `ast` references to those paths and modules. Limits: `MAX_TRIGGERS=64`, 512 files, 8 MiB (`affected_callers.py:1,23-30,410`) | A graph with path-level reverse imports could replace much of this |
| `python_signatures.affected` | An `ast` check that a changed signature invalidates incremental reuse (`python_signatures.py:28-48`, `comparison.py:99`) | Not reported |
| `search_source` | A literal identifier grep over pinned blobs, 2 searches per round, 32 results (`source_navigation.py:11-30`) | A symbol table would give definitions, not homonyms |
| `related_history` | Links candidates by path and quote anchor through a fixed-point closure (`assessment.py:186-237`). It is not symbol based | Not reported |
| Unit split and batch packing | Units are split by bytes, not by syntax (`planning.py:458-516`). Batches are packed in plan order up to 96 KiB (`planning.py:715-724`) | Not reported |

## Source requests of the model

- `read_source(path, start_line, end_line)`: at most 10 per round, 400 lines each and
  64 KiB per round (`engine.py:31,34,167-180,496-591`).
- `search_source(symbol)` (`engine.py:503-515`).
- Rounds per effort: 1, 2 or 4 (`engine.py:35`).
- `supporting` sources build up across rounds (`execution.py:130`). Each round sends
  message 0 again plus all supporting sources so far (`engine.py:617,639-641`).
- Assessment uses `required_paths` and `required_base_paths`, 10 each
  (`assessment.py:107,110`). Each one adds a whole file plus its diff
  (`assessment.py:355-360`). There are 3 rounds (`workflows.py:144-166`).
- Inference: a graph could predict definitions of imported names, importers, callers and
  tests. Today only one hop of whole importer and imported files exists.

## What a request contains

Discovery batch:

- instructions;
- each unit's whole-chunk `source`, `diff` and `rules` (`planning.py:315-325`);
- affected trigger excerpts (`engine.py:243-256`);
- background, reporting policy and graph whole files (`engine.py:298-310`);
- citation list and schema.

Later rounds add supporting sources. Pass 2 adds `previous_candidates` (`engine.py:690`).

Assessment:

- the finding, the whole current file, and the whole original file when the source is not
  HEAD (`verification.py:207-210`, `assessment.py:246-247`);
- the diff (`--unified=5`), changed paths, attribution and base files of triggers up to
  64 KiB (`assessment.py:276-292`);
- history, prior candidates, background, rules and language (`assessment.py:318-324`).

Whole files that a slice could replace: unit source, graph sources, requested files, and
current and original files in assessment.

## Evidence of effect

No engine benchmark measures quality, tokens, rounds or time with the graph on and off.

- `engine-eval` only plans graph off/on/gap cells
  (`engine-eval/harness/acceptance_protocol.json:20-211`). The M5 run used graph off.
- Historical app experiment (2026-10-26, `code-graph/results/context-quality.json`), 6 cases
  per arm:

| Arm | Tokens | Total time | Defects |
| --- | --- | --- | --- |
| Graph | 87,652 | 34.6 s | 0 target defects found, 2 correct fixed controls |
| Baseline | 87,909 | 36.5 s | Not reported |

The decision was "no broader rollout or token-saving claim".


- The engine enrichment benchmarks time only the host side: 1000 paths went from 1,498 ms
  to 6.7 ms (`results/README.md:44-49`). Model effect is "unmeasured" (`:77`).

## App side

- The engine exports only the contracts, `extract` and `enrich`. There is no public
  `operations.py` or `review/__init__.py` export (`review/__init__.py:14`).
- `transport.APP_IMAGE` and `APP_EXTRACTOR_VERSION` support the app image
  (`transport.py:22,52-55`).
- No persisted, queryable index exists locally. "Persistent graph storage and querying
  belong to the app" (`README.md:500`; `PLAN.md:14`).

## Constraints for a redesign

These come from `AGENTS.md`:

- treat source as data;
- keep the parser with no network, mounts, credentials or Docker socket;
- bump the extractor version with a compatible image and fresh snapshots, and keep old
  versions accepted;
- keep the snapshot and blob identity checks (`validation.py:18-95`);
- keep exclusions and redaction before the parser (`enrichment.py:54-71`);
- keep bounded evidence;
- keep saved runs and pinned prompt and graph inputs (`service.py:270-281`).

## Where graph data could replace work (inference)

This section is the investigator's inference. It was not checked.

| # | Idea | Code location | What the graph lacks |
| --- | --- | --- | --- |
| 1 | Fetch source before the first request to cut rounds. Send the definitions of the symbols that changed units use, not whole neighbor files | `prepare_batches` (`engine.py:304`) | Reference-to-definition edges and absolute and aliased imports |
| 2 | Slice files to the changed symbols and their neighbors | `split_units` (`planning.py:458`) and assessment `build_context` (`verification.py:207-210`) | Enclosing-scope lookup. Symbol ranges exist |
| 3 | Batch by dependency cluster. The graph runs after planning today (`service.py:266`), so it must move earlier | The packing loop (`planning.py:715`) | File-level import clusters |
| 4 | Triage risk before discovery. Skip or lower effort for units with no fan-in or no exported symbol changes | `engine.py:343` rounds | Reverse edges and export facts |
| 5 | Group and dedup candidates by symbol key | `related_history` (`assessment.py:186`) | A stable symbol identity across revisions. The current key is local to one snapshot |
| 6 | Select assessment evidence before the request. Replace `required_paths` round trips and the unused `related_paths` with sliced caller and callee source | `workflows.py:152-164` | Call edges, which do not exist today (calls are only counted) |

The proposals that use these ideas are in [6-proposals.md](6-proposals.md). The measured
source requests are in [11-source-requests.md](11-source-requests.md).

## Not checked

`assessments.py`, `workflow.py` evidence ordering and the cli JSON shape. Graphify output
was truncated, so all claims rest on direct reads. Risk: `--graph` turns off incremental
reuse and sends its graph text again in every source round. Today it can only add tokens.
