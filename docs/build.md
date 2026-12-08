# Freebase build

Build steps, install and status. Design: [design.md](design.md).

## Status

| Step | Content | Status |
| --- | --- | --- |
| 1 | Prompt, launcher, program entry | Done. Live test passed. |
| 2 | Meter: hook and status line | Done. Live test passed. |
| 3 | Reset command and helper | Done. Live test passed. |
| 4 | Install script | Done. Installed on the development machine. |
| 5 | Meter mod for herdr-app | Done. Live test passed. |
| 6 | Side-by-side runs against the default profile | Done. Results in [runs/summary.md](runs/summary.md). |
| 7 | Context edit, model-run compaction, cost in the meter | Done. Live test passed. |
| 8 | Context budget | Done. Live test passed. |
| 9 | Cost of context actions | Prompt and meter done. Long-task benchmark open. |

## Step 1: prompt, launcher, program entry

Files:

- `prompt/freebase.md`: the system prompt.
- `lib/launch.py`: builds the `claude` command line and the settings JSON,
  sets `FREEBASE_HOME`, `FREEBASE_STATE`, `FREEBASE_HANDOFF` and `PATH`, writes
  a new meter file, and runs `claude` as a child process.
- `bin/freebase`, `bin/freebase.cmd`: call `lib/launch.py` with `python -I`.
  `bin/freebase` uses `python3` when `python` is not on `PATH`.
- `herdr/programs.json`: the Herdr agent menu entry.

Live test: `hc run --bg --name fbl --cwd <folder> -- <repo>/bin/freebase.cmd --model haiku`.
The pane reported `claude-code` status. The project `CLAUDE.md` was in context.
`FREEBASE_HANDOFF` reached the Bash tool.

## Step 2: meter

Files:

- `lib/status.py`: status line command. Saves the current call's usage to
  `~/.freebase/live/<key>.json`. Prints the short meter.
- `lib/meter.py`: `PostToolUse` hook. Totals from the transcript, plus the live
  snapshot for the call that is not on disk yet.

Finding: the transcript ends one API call early when the hook runs. The first
build read the transcript only, and its meter lagged one call. A wait in the
hook did not help. The status line runs before the hook with the current
call's usage. The meter now combines the two. Details in
[design.md](design.md#source).

Live test: two tool calls showed `turn 1` and `turn 2`, context against the
1,000,000 window. The status line showed in the pane.

## Step 3: context reset

Files:

- `lib/reset.py`, `bin/freebase-reset`: the command the model runs. Checks the
  notes file and starts the helper terminal.
- `lib/helper.py`: waits for the turn to end, archives the notes, counts the
  reset, sends `/clear`, then the seed.

Live test: the model wrote a secret to `$FREEBASE_HANDOFF` and ran
`freebase-reset`. The new session read the notes and reported the secret. Its
meter line showed the turn count carried over and `resets 1`. The meter file
held two sessions. The archive held `t1g-1.md`.

## Step 4: install script

`install.py`:

1. Merges `herdr/programs.json` into `<app home>/programs.json`. Other entries
   and keys stay. An existing file gets a timestamped backup first. A repeat
   install with no change writes nothing.
2. Copies `mods/freebase-meter/` to `<app home>/mods/freebase-meter/`.
3. Prints the `PATH` entry for `bin/`. The script does not change `PATH`.

`--uninstall` removes the programs entry and the mod folder. It keeps the mod
folder if it holds files that Freebase did not install. `--dry-run` prints the
changes and writes nothing. `--app-home` overrides the app home
(default: `HERDR_APP_HOME`, else `~/.config/herdr-app`).

```sh
python -I install.py --dry-run
python -I install.py
python -I install.py --uninstall
```

## Step 5: meter mod

`mods/freebase-meter/`:

- `mod.json`: `"place": "none"`, so install leaves the layout alone. The
  command palette entry "Freebase meter" toggles it as an overlay. A layout can
  dock it as a block.
- `main.js`: reads `~/.freebase/meter/*.json` and reloads on each change through
  `watchFolder`. It joins each file to `agents()` by terminal ID and draws one
  row per live Freebase agent: status dot, space and tab, terminal ID, context
  bar against the window, tokens in with cached share, tokens out, turns,
  resets and elapsed minutes. The bar turns to the theme's `working` color above
  50% and `blocked` above 80%. A click focuses the agent's pane, or opens a peek
  for an agent with no pane. A 60-second timer updates the minutes and restarts
  the watch if the folder did not exist yet.

`herdr-app check` passed on the repo copy and the installed copy. It writes
`jsconfig.json` and `.d.ts` files into the mod folder. `.gitignore` excludes
them.

Live test: a Freebase tab ran two tool calls. The overlay showed one row with
`5k / 1.0M`, `in 9k (75% cached) out 89` and `turn 2 resets 0`. These match the
meter file.

## Step 6: side-by-side runs

Files:

- `bench/run.py`: runs one task in a default Claude pane and a Freebase pane at
  the same time, scores both, reads both transcripts, and writes a record to
  `docs/runs/`. Run folders go to `~/.freebase-bench/<run>/<task>/<profile>`.
- `bench/tasks/<task>/`: `task.md` (the first message), `seed/` (starting
  files), `setup.py` (generated files), `check.py` (the score).
  `feature/reference.py` validates the hidden tests. `longspec/gen.py` and
  `repairs/gen.py` generate the task and its reference answers.

```sh
python -I bench/run.py bugfix --model opus
python -I bench/run.py repairs --model opus --timeout-min 120 --approve
```

The runner answers the folder trust dialog. It waits until each session is
done and stays done for 20 seconds; a Freebase reset makes a session work
again. It ends a session at the first `blocked` state. With `--approve` it
answers permission prompts with Enter and counts them. The record holds API
calls, tool calls, tokens, peak context, compactions, Freebase resets, minutes,
and a flag for any session that read the task source under `bench/tasks`.

Tasks:

| Task | Work |
| --- | --- |
| bugfix | Fix four functions against 15 visible tests. |
| feature | Build a config parser from a spec; 19 hidden tests. |
| logs | Summarize a 16.5 MB log; 4 keys against a reference parse. |
| longspec | Build a pricing engine from a 140-chapter spec; 300 hidden orders. |
| repairs | Fix 80 bugs in 40 modules; hidden tests per module. |

Results: [runs/summary.md](runs/summary.md).

Finding: a `freebase` started inside another Freebase session, with no
terminal ID, inherited the parent's `FREEBASE_HANDOFF`. The launcher now
removes the variable in that case. A unit test covers it.

## Step 7: context actions and cost

Finding: in a 98-call Freebase session, context grew from 250k to 415k tokens
and the model never reset. A reset clears everything but the notes, and in an
interactive pane it also clears the conversation the person sees. The cost of
the action was too high for routine use. The meter showed running totals and
no cost.

Files:

- `lib/transcript.py`: lists transcript items and writes an edited copy as a
  new session.
- `lib/context.py`, `bin/freebase-context`: `show` and `drop`.
- `lib/reset.py`: adds `--compact TEXT`.
- `lib/helper.py`: modes `reset`, `compact`, `edit`.
- `lib/launch.py`: relaunches `claude --resume` after an edit.
- `lib/status.py`, `lib/meter.py`: cost at API rates, counts of the three
  actions.
- `prompt/freebase.md`: states that each call sends the whole context again,
  and lists the commands.

Spike: a headless two-turn session, a copy with the first turn removed and the
chain relinked, then `claude --resume` on the copy. The copy knew only the
second codeword. A copy with a `[context note]` entry used the note.

Live test, Haiku, one terminal: the model ran `freebase-context show`, then
`freebase-context drop 1-3 --note ...`. The pane restarted on the edited
session and the seed arrived. The model reported the codewords from the note
and could not see the dropped output. Then the model ran
`freebase-reset --compact ...`. The transcript gained a manual
`compact_boundary`. The meter showed `compacts 1, edits 1` and kept the turn
count.

Finding: `claude --resume` and `-c` send the system prompt recorded on the
conversation's first request, until a compaction. A session continued with
`freebase -c` kept its old prompt and never saw the context commands. The
launcher now passes `--system-prompt-snapshot off`. Test: a resumed headless
session reported the old prompt's codeword with the default and the new one
with the flag.

Finding: the first real compaction request, 2,100 characters, arrived in the
pane as a chat message. Claude Code runs a slash command only from a short
line. The helper now sends a fixed short `/compact` and delivers the model's
text in the message after the summary.

Test: the next compaction of the build session. Claude Code wrote a
`compact_boundary` entry with trigger `manual`: 413,825 tokens before, 4,539
after, 55 seconds. The notes message arrived after the summary. The helper
now counts a compaction only after the boundary entry appears.

## Step 8: context budget

Finding: a 93-turn Freebase session on another project reached 102,407
tokens and ran no context command. The meter showed 10% of a 1,000,000
window. Nothing marked a point to act.

Change: the meter shows a context budget next to the window. Above the
budget, it shows `OVER BUDGET`, and the prompt tells the model to drop,
compact or reset before its next step. `FREEBASE_BUDGET` or `budget` in
`~/.freebase/config.json` sets it. The default is 80,000.

Test: one Freebase session on another project, 3,570 API calls over 23 hours
with the budget at 80,000.

| Action | Count | Median context | Under the budget |
| --- | --- | --- | --- |
| Drop | 63 | 71,813 | 56 |
| Compact | 68 | 75,019 | 55 |
| Reset | 10 | 84,406 | 3 |

The model acted near the budget, not at task boundaries far below it. 147
calls ran above the budget. The largest context was 115,588 tokens, before
the budget existed.

Finding: the helper reported 21 of 57 compactions as failed. In the cases
checked, the compaction worked: the `idle` status arrived in the same second
as the `compact_boundary` entry, and the check ran before the entry reached
the file. The model read `Compaction failed` and compacted again. The helper
now checks for the entry for up to 30 seconds.

## Step 9: cost of context actions

The Dwarf Fortress session (terminal `t2h`) kept 2,851 calls on disk. Its
tokens, with cache reads at 0.1 and cache writes at 1.25 times the input
price, and output at 5 times:

| Part | Tokens | Share of cost |
| --- | --- | --- |
| Cache reads | 129.0M | 47% |
| Cache writes | 5.3M | 24% |
| Output | 1.6M | 29% |
| Uncached input | 0.006M | 0% |

Findings:

- The short prompt saves about 40,000 cached tokens per call. Over 2,851
  calls that is about 114M cache-read tokens, near the 129M the session read.
  This saving needs no action from the model.
- A context action rewrites the cache after the changed point. The session
  made about 100 actions. Cache writes are 24% of its cost, high for a
  session that mostly appends.
- A cut pays back only over later calls. A drop of 30,000 from 75,000 rewrites
  45,000 tokens (56,000 units at 1.25) and saves 3,000 units per later call:
  about 19 calls to break even.
- A compaction also writes its summary as output, at 5 times the input price.

Changes:

- The prompt states the cost of a change and that large cuts at the end of a
  piece of work cost least.
- The meter shows `written`: the sum of `cache_creation_input_tokens`. The
  total jumps after each context action, so the model sees what it cost.

Open:

- No long task runs on both profiles. The short benchmark tasks prove the
  prompt saving only. A long task (several hundred calls, past the budget)
  run with both profiles answers whether context actions pay. Compare cost,
  cache writes and score.
- The budget stays at 80,000. A lower budget brings more actions and more
  cache writes. Change it only after the long task shows that actions pay.
  Then compare runs at 40,000, 80,000 and no budget.

## Install

1. `python -I install.py`.
2. Add `<repo>/bin` to `PATH`. On Windows, use the user `PATH`. On macOS, set
   it in the login shell profile (`~/.zprofile`): the Herdr menu launcher loads
   the login profile.
3. Restart Herdr. "Claude (freebase)" shows in the agent menu. "Freebase
   meter" shows in the command palette.

## Test commands

```sh
python -I tests/test_freebase.py
python -I scripts/check_style.py
uvx pyflakes lib tests scripts install.py bench
herdr-app check mods/freebase-meter
```

Live checks use `hc`. A send from inside a Herdr terminal needs the sender
variables removed, or it arrives wrapped in `<hc from>`. In Git Bash, also
set `MSYS_NO_PATHCONV=1` (see [design.md](design.md#windows-paths)):

```sh
env -u HC_TERMINAL_ID -u HC_TERMINAL_SOCKET hc send <terminal> "text"
```
