# Freebase design

Freebase is a minimal agent profile for Claude Code. It runs in Herdr panes on
the existing Claude subscription. The model makes the decisions. The harness
gives it a short prompt, one tool, a meter, and control over its own context.

## Principles

1. The prompt describes the setup. It gives no rules, workflows or reminders.
2. The model gets one tool: `bash`. It builds what else it needs from that tool.
3. The model sets the run time of each command. Long jobs run as Herdr terminals.
4. After each tool call, the model sees a meter: turn, context size, tokens,
   resets and elapsed time.
5. The model decides what stays in its context. It chooses when to reset and
   what to carry forward.
6. The human side shows the same meter in Herdr.

These principles help frontier models. Weaker models do better with
prescriptive harnesses. Run Freebase and its helper agents on Opus. The
launcher does not enforce the model.

## Scope

Freebase is a launcher, a prompt, a status line command, a hook, a reset
command, an installer and a Herdr mod. It has no agent loop. Claude Code is the
loop. Herdr-core supplies process control. Herdr-app supplies the view.

Out of scope: a custom loop against the Messages API. That loop needs an API key
and per-token billing. Freebase uses the subscription.

## Components

| Component | Path | Role |
| --- | --- | --- |
| Prompt | `prompt/freebase.md` | The system prompt, about 200 words. |
| Launcher | `lib/launch.py`, `bin/freebase`, `bin/freebase.cmd` | Starts Claude Code with the profile. |
| Status line | `lib/status.py` | Saves the current call's usage. Shows a short meter in the pane. |
| Meter hook | `lib/meter.py` | Computes the meter. Feeds the model and the mod. |
| Reset command | `lib/reset.py`, `bin/freebase-reset` | Starts the reset helper. |
| Reset helper | `lib/helper.py` | Clears the context and reseeds it from notes. |
| State | `lib/state.py` | Paths and atomic writes for files under `~/.freebase`. |
| Meter mod | `mods/freebase-meter/` | Herdr-app view of every Freebase agent. |
| Program entry | `herdr/programs.json` | Snippet that adds Freebase to the agent menu. |

All code is Python 3.10 or later, standard library only. Every script runs with
`python -I`. Isolated mode keeps a project file such as `json.py` in the working
folder from replacing a standard module. Each script puts its own folder on
`sys.path` because isolated mode leaves it off.

## Launch profile

`lib/launch.py` runs:

```sh
claude \
  --system-prompt-file "$FREEBASE_HOME/prompt/freebase.md" \
  --tools Bash \
  --strict-mcp-config \
  --settings '<settings JSON>' \
  "$@"
```

`bin/freebase` (Git Bash) and `bin/freebase.cmd` (Windows) call it. The
launcher stays as the parent of `claude` and ignores Ctrl+C. Herdr shows the
pane as Claude: an agent's own status report sets the pane's program, not
the foreground process.

- `--system-prompt-file` replaces the default system prompt.
- `--tools Bash` removes every other built-in tool. `--tools` takes a list of
  values. A bare argument after it becomes a tool name, not a prompt. Another
  flag or `--` must follow it.
- `--strict-mcp-config` with no `--mcp-config` loads no MCP servers. On the
  development machine, the user's MCP tool schemas took 260k tokens of context.
- `--settings` adds the Freebase settings on top of user settings.
- User and project `CLAUDE.md` files load as usual.

The launcher builds the settings JSON with absolute paths and passes it inline.
No settings file needs install-time edits.

```json
{
  "statusLine": { "type": "command", "command": "\"<python>\" -I \"<FREEBASE_HOME>/lib/status.py\"" },
  "permissions": { "allow": ["Bash"] },
  "autoCompactEnabled": false,
  "hooks": {
    "PostToolUse": [
      { "hooks": [{ "type": "command", "command": "\"<python>\" -I \"<FREEBASE_HOME>/lib/meter.py\"" }] }
    ]
  }
}
```

- `statusLine` feeds the meter. See [Meter](#meter).
- `permissions.allow` runs Bash with no approval prompt in every permission
  mode, including manual mode.
- `autoCompactEnabled: false` turns off automatic compaction. The model manages
  its context. With compaction on, Claude Code also caps usable context at the
  auto-compact window (400k), below the model window (1M).

The launcher sets these variables for the session:

| Variable | Value |
| --- | --- |
| `FREEBASE_HOME` | The repository root. |
| `FREEBASE_STATE` | `~/.freebase`. |
| `FREEBASE_HANDOFF` | `~/.freebase/handoff/$HC_TERMINAL_ID.md`. |

`HC_TERMINAL_ID` comes from herdr-core. Each terminal has one. With no
terminal ID, the launcher removes `FREEBASE_HANDOFF`, so a `freebase` started
inside another one does not inherit its notes file. The launcher puts `bin/`
first on `PATH`, so the Bash tool finds `freebase-reset`.

At start, the launcher writes a new meter file for the terminal and removes its
old live snapshot and handoff. Herdr-core reuses terminal IDs after a terminal
is removed.

Herdr-core reports the session as `app: claude-code`, with its status
(`working`, `blocked`, `idle`, `done`) and turn count.

The first launch in a folder shows the Claude Code folder trust dialog. Herdr
shows the agent as `blocked` with the message `trust this folder`. A person
answers it once per folder.

### Windows paths

Herdr-core, Python and Claude Code are native Windows programs. The Bash tool
is Git Bash. Git Bash rewrites arguments that look like POSIX paths, so
`/clear` becomes `C:/Program Files/Git/clear`. Scripts that call native
programs from Git Bash set `MSYS_NO_PATHCONV=1` and pass paths in mixed form
(`C:/Users/...`, from `cygpath -m`). Python code calls `hc` through
`subprocess` with no shell, so no rewrite occurs.

## Herdr program entry

`~/.config/herdr-app/programs.json` gets one entry under `programs`:

```json
{
  "programs": {
    "claude-freebase": {
      "name": "Claude (freebase)",
      "icon": "icons/claude.svg",
      "run": ["freebase"]
    }
  }
}
```

The launcher is a program on `PATH`, not an alias. The Herdr launcher does not
expand aliases. On Windows, `bin/freebase.cmd` calls the same command line.

## Prompt

[`prompt/freebase.md`](../prompt/freebase.md), about 200 words. It states:

- the harness runs the tool calls and decides nothing else;
- the one tool is Bash, with a timeout per call;
- long and parallel work runs as Herdr terminals through `hc`, and a helper
  agent is `freebase` in one;
- the meter line follows each tool call;
- the reset: write notes to `$FREEBASE_HANDOFF`, run `freebase-reset`, end the
  reply;
- a reply with no tool call ends the task.

The prompt is part of the design. A change to its text is a design change.

## Meter

### Source

Two commands feed the meter.

1. `lib/status.py` is the Claude Code status line command. Claude Code runs it
   after each change to the conversation. Its input has `context_window`: the
   window size of the running model and the usage of the current API call. It
   saves these as a live snapshot in `~/.freebase/live/<key>.json`.
2. `lib/meter.py` is the `PostToolUse` hook. It reads the session transcript
   JSONL from its last offset and adds each new API call to the totals.

Claude Code writes the transcript in batches. The entry of the current API call
reaches disk after the `PostToolUse` hook returns, so the transcript always ends
one call early. A wait in the hook does not help: the write comes after the
hook. The status line runs about 0.45 seconds before the hook, with the current
call's usage. The hook adds the live snapshot to the transcript totals. It
skips the snapshot when the scanned transcript holds the hook's `tool_use_id`,
so no call counts twice. It also skips a snapshot from another session or one
older than 120 seconds.

| Field | Computation |
| --- | --- |
| Turn | Distinct assistant `message.id` values in this terminal's sessions, plus the current call. |
| Context | `input_tokens + cache_read_input_tokens + cache_creation_input_tokens` of the current call. |
| Window | `context_window_size` from the status line. Fallback: `context_windows[model]` in `~/.freebase/config.json`. |
| Tokens in | Sum of input, cache read and cache creation tokens over all calls. |
| Cached | Sum of `cache_read_input_tokens` over all calls. |
| Tokens out | Sum of `output_tokens` over all calls. The current call adds its output so far. |
| Resets | Count of resets in this terminal. |
| Elapsed | Now minus the launch time. |

The transcript writes one assistant entry per content block. Entries of one
API call share a `message.id` and repeat the same `usage`. The hook counts each
`message.id` once.

Totals and launch time live in `~/.freebase/meter/<key>.json`. A reset starts
a new Claude session in the same terminal. The totals carry across it. `<key>`
is `HC_TERMINAL_ID`, or `s-<session id>` outside Herdr.

The hook never blocks a tool call. On any error it prints nothing, exits 0 and
writes the error to `~/.freebase/logs/meter.log`.

Cost is not shown. Subscription use has no per-call price. Tokens and time are
the measures.

### Model side

The hook prints:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "additionalContext": "[meter] turn 14 | context 61,204 / 1,000,000 | in 702,118 (cached 655,930) out 9,412 | resets 1 | 12.4 min"
  }
}
```

The format is fixed.

### Human side

The status line shows a short meter at the bottom of the pane:
`freebase | context 61k/1.0M | turn 14 | resets 1 | 12 min`.

The hook writes the meter state file. The `freebase-meter` mod watches
`~/.freebase/meter/` with `watchFolder`. It joins each file to `agents()` by
terminal ID. For each Freebase agent it shows:

- the space and tab,
- a context bar against the window,
- tokens in, cached share and tokens out,
- turns, resets and elapsed time.

`mod.json` sets `"place": "none"`: install does not change the layout. A
command palette entry toggles the mod as an overlay. A layout can dock it as a
block. A row goes away when its terminal ends. A click on a row focuses the
agent's pane, or opens a peek for an agent with no pane.

## Context reset

The model owns its context. Claude Code does not reload an edited transcript
during a session. Freebase gives the model a reset instead: the model writes the
context it wants to keep, and the harness rebuilds the conversation from it.

### Sequence

1. The model writes its notes to `$FREEBASE_HANDOFF`.
2. The model runs `freebase-reset` and ends its reply.
3. `freebase-reset` checks that the notes file is not empty. It starts a helper
   terminal:
   `hc run --bg --no-parent --rm --name fbreset-<terminal> -- python -I lib/helper.py <terminal> <handoff>`.
   It returns at once. The model's turn ends.
4. The helper runs `hc wait <terminal> --timeout 600`. It continues when the
   agent status is `done` or `idle`.
5. The helper copies the notes to
   `~/.freebase/handoff/archive/<terminal>-<N>.md` and increments the reset
   count in the meter state.
6. The helper runs `hc send <terminal> "/clear"`. The call returns after about
   5 seconds, when the screen settles. Claude Code starts a new session in the
   same pane.
7. The helper runs `hc send <terminal> "<seed>"` at once. The seed is:
   `Context reset N. Your notes are in $FREEBASE_HANDOFF. Continue the task.`
   No `hc wait` comes between steps 6 and 7. `/clear` starts no turn, so a
   wait there blocks until its timeout.

The helper removes `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET` from the
environment of each `hc send`. With them set, herdr-core treats the send as a
message from another terminal and wraps it: `<hc from="t17">/clear</hc>`.
Claude Code reads the wrapped text as a chat message, not a command. Without
them, the text arrives as typed input.

The pane, terminal ID, labels and Herdr status stay the same. Only the Claude
session ID changes.

### Failure handling

- `freebase-reset` refuses outside a Herdr terminal and with an empty notes
  file. It exits non-zero and the model sees the reason.
- If the agent is not `done` or `idle` after 10 minutes, the helper exits. It
  sends nothing.
- If the notes file is empty when the helper runs, the helper does not clear.
  It sends `Reset refused: <handoff> is empty.` to the terminal.
- The helper writes every `hc` call and its result to
  `~/.freebase/logs/reset.log`.
- The archive keeps every handoff. A bad handoff can be read back.

## Long jobs and helpers

The Claude Code Bash tool takes a timeout of up to 10 minutes. Longer jobs run
as Herdr terminals through `hc run --bg`. Each one shows in the Herdr sidebar
under its parent. A person can open, read or keep it. A helper agent is
`hc run --bg --name NAME -- freebase "TASK"`, with its own meter row.

## Repository layout

```
freebase/
  .github/workflows/ci.yml
  bin/
    freebase
    freebase.cmd
    freebase-reset
    freebase-reset.cmd
  bench/
    run.py
    tasks/<task>/
  docs/
    build.md
    design.md
    runs/
  herdr/
    programs.json
  install.py
  lib/
    helper.py
    launch.py
    meter.py
    reset.py
    state.py
    status.py
  mods/
    freebase-meter/
      main.js
      mod.json
  prompt/
    freebase.md
  scripts/
    check_style.py
  tests/
    test_freebase.py
```

## Verified behavior

Tested 2026-12-06 with Claude Code 2.1.337 and herdr-core 0.1.23 on Windows 11.
The first twelve rows used throwaway prototypes. The rest used the built
components.

| Behavior | Result |
| --- | --- |
| Project and user `CLAUDE.md` load with the full launch profile. | Pass. Tools off, codeword answered from context. |
| `--tools Bash` leaves Bash as the only tool. | Pass. |
| `PostToolUse` `additionalContext` reaches the model, headless and interactive. | Pass. The line follows each tool result. |
| `HC_TERMINAL_ID` reaches the Bash tool. | Pass. |
| Herdr-core reports status for the profile. | Pass. `claude-code`, `blocked`, `done`, `idle`, turn count. |
| Transcript usage matches `/context`. | Pass. 4,823 tokens in the transcript, 5k in `/context`. |
| `/clear` through `hc send` with the sender variables removed. | Pass. New session ID, same terminal. |
| `/clear` through `hc send` from inside a terminal. | Fail. Wrapped in `<hc from>`. Design removes the variables. |
| Agent runs `freebase-reset`, helper clears and seeds. | Pass. The new session read the notes and reported the value. |
| Seed sent at once after `/clear`. | Pass. Arrives in the new session. |
| `autoCompactEnabled: false` in `--settings`. | Pass. Auto-compact window gone, full 1M window. |
| `permissions.allow: ["Bash"]` in manual permission mode. | Pass. No prompt. |
| Transcript holds the current call when the `PostToolUse` hook runs. | Fail. It reaches disk after the hook returns. A 3-second wait in the hook timed out on every call. |
| Status line runs before the `PostToolUse` hook with the current call's usage. | Pass. About 0.45 seconds before, on every call. |
| Built meter: turn and context match each call. | Pass. Turn 1 then turn 2, context against the 1,000,000 window. |
| Built launcher through `bin/freebase.cmd` in a Herdr terminal. | Pass. Status `claude-code`. Foreground process `python.exe`. |
| Built reset, triggered by the model. | Pass. Notes read back, turn count carried over, `resets 1`, archive written. |
| Meter mod in a live Herdr window. | Pass. Row values match the meter file. |
| `freebase` started inside a Freebase session with no terminal ID. | Fail, then fixed. It inherited the parent's `FREEBASE_HANDOFF`. The launcher now removes it. |
| Side-by-side runs, five tasks, Opus. | Same scores. Freebase: 4.2 to 10.2 times fewer input tokens. See [runs/summary.md](runs/summary.md). |

## Acceptance checks

| Check | Status |
| --- | --- |
| Launch from the Herdr agent menu. The pane shows as a Claude agent with live status. | Not run. Needs `bin/` on `PATH` and a Herdr restart. |
| One meter line follows each tool call. The context figure matches `/context`. | Pass. |
| The mod row matches the meter line. | Pass. |
| A reset carries over the turn count and elapsed time. The archive holds the notes. | Pass. |
| A helper started with `hc run --bg -- freebase` shows under its parent with its own meter row. | Not run. |
| The same task in a default Claude pane, compared on turns, tokens and time. | Pass. Five tasks. |

Build steps and status: [build.md](build.md).
