# Benchmark results

Runs of 2026-12-06 on Opus. Claude Code 2.1.337, herdr-core 0.1.23,
Windows 11. Raw records: the JSON files in this folder. Every row:
[README.md](README.md).

## Method

`bench/run.py TASK` copies the task's starting folder twice and starts one
interactive Claude Code session per copy in a herdr-core terminal. Both
sessions get the task text as their first message and run at the same time.

- **default**: `claude --model opus` with the user's own settings: auto mode,
  skills, plugins, MCP configuration, global `CLAUDE.md`. The daily setup.
- **freebase**: `freebase --model opus`.

`check.py` scores each folder. The transcripts give API calls, tokens, peak
context, compactions and minutes from the first message to the last reply.

| Task | Work | Check |
| --- | --- | --- |
| bugfix | Fix four functions. Tests stay unchanged. | 15 visible tests and a hash of the test file. |
| feature | Build a config parser from a written spec. | 19 hidden tests. |
| logs | Summarize a 16.5 MB, 215,507-line log. | 4 keys against a reference parse. |
| longspec | Build a pricing engine from a 140-chapter, 1.5-million-character spec. | 300 hidden orders. |
| repairs | Fix 80 bugs in 40 modules. | Hidden tests per module. |

## Results

| Task | Profile | Score | API calls | Tokens in | Peak context | Minutes |
| --- | --- | --- | --- | --- | --- | --- |
| bugfix | default | 15/15, 15/15 | 3, 3 | 135,908, 135,897 | 48,191, 48,177 | 0.29, 0.26 |
| bugfix | freebase | 15/15, 15/15 | 3, 3 | 21,315, 21,274 | 8,303, 8,262 | 0.24, 0.23 |
| feature | default | 19/19, 19/19 | 6, 4 * | 295,826, 188,910 * | 52,991, 51,525 | 1.40, 0.84 * |
| feature | freebase | 19/19, 19/19 | 5, 6 | 45,640, 58,779 | 11,242, 12,070 | 0.77, 0.90 |
| logs | default | 4/4, 4/4 | 7, 6 | 342,621, 287,962 | 52,657, 51,801 | 0.76, 0.74 |
| logs | freebase | 4/4, 4/4 | 4, 5 | 33,739, 45,855 | 10,910, 11,639 | 0.42, 0.52 |
| longspec | default | 300/300 | 9 | 509,203 | 67,799 | 0.99 |
| longspec | freebase | 300/300 | 8 | 120,107 | 26,068 | 0.98 |
| repairs | default | 40/40 | 11 | 636,825 | 72,883 | 1.15 |
| repairs | freebase | 40/40 | 9 | 141,808 | 26,497 | 1.40 |

\* This run stopped at an auto mode permission prompt during a self-test. Its
code was already complete. The runner ended the session there, so its usage
is short. Freebase allows Bash with no prompt.

No session compacted or reset. No session read the task source.

## Findings

1. **Same scores.** Both profiles passed every check in every run.
2. **4.2 to 10.2 times fewer input tokens.** Over the seven complete pairs:
   default 2,344,242, Freebase 429,738, a ratio of 5.5.
3. **Lower peak context.** Default sessions start near 48k tokens, Freebase
   sessions near 8k. The difference is fixed load: the default system prompt,
   tool schemas, skill list and deferred tool list. Each API call sends that
   load again.
4. **Equal or shorter time** in six of seven comparable pairs. On repairs,
   Freebase took 0.25 minutes longer.
5. **One permission stop** for the default profile. None for Freebase.

## Long context

longspec and repairs were built to push context past 200k tokens. Neither did.

- **longspec.** Both sessions extracted the 80 rules in effect with a script.
  Each rule type uses one sentence template, so pattern matching works.
- **repairs.** Both sessions found that the 40 modules reuse 18 functions.
  The default session replaced each outlier with the majority version by
  syntax tree. The Freebase session wrote one correct version of each function
  and fuzzed every module against it.

Opus finds the structure of a generated task and scripts the work. A test of
context resets against compaction needs real, varied work.

## Limits

- One or two runs per task. The numbers show direction, not spread.
- No run exercised the context reset. Its live tests are in
  [build.md](../build.md).
- Cached tokens dominate both profiles. On a subscription, token totals measure
  load on the usage limits, not cost.

## Next

- Run Freebase panes in daily work. Compare their transcripts and meter files
  with default sessions on similar tasks. `usage()` in `bench/run.py` reads any
  session folder.
- Five or more runs per task.
