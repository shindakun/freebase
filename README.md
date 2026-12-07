# Freebase

Freebase is a minimal agent profile for Claude Code in Herdr. The model makes
the decisions. The harness gives it a short prompt, one tool, a meter, and
control of its own context. It runs on a Claude subscription. It needs no API
key.

- **Short prompt.** About 200 words. It describes the setup. It sets no rules.
- **One tool.** Bash. Long jobs and helper agents run as Herdr terminals
  through `hc`.
- **Meter.** After each tool call the model sees one line: turn, context
  against the window, tokens, cost at API rates, context actions, elapsed time.
- **Context actions.** The model manages its own context with three commands:
  drop single items with `freebase-context drop`, compact with
  `freebase-reset --compact`, or start fresh from its notes with
  `freebase-reset`.

On five benchmark tasks, Freebase matched the default profile's scores with 4
to 10 times fewer input tokens. See
[docs/runs/summary.md](docs/runs/summary.md).

## Requirements

- Windows 11 with Git for Windows (Git Bash), macOS, or Linux
- Claude Code 2.1.337 or later, signed in
- Herdr with herdr-core (`hc`) 0.1.23 or later
- Python 3.10 or later as `python` or `python3` on `PATH`

## Use

Run `python -I install.py` (`python3` on macOS and Linux), put `bin/` on
`PATH`, then:

```sh
freebase                    # interactive session in this folder
freebase --model opus       # claude arguments pass through
hc run --bg --name w1 -- freebase "task"   # a helper agent in its own terminal
```

In Herdr, the agent menu has "Claude (freebase)". The command palette entry
"Freebase meter" shows the context, tokens, cost and context actions of every
Freebase agent. Install details: [docs/build.md](docs/build.md).

State lives in `~/.freebase`: meter files, live snapshots, handoff notes, the
handoff archive, logs.

## Development

```sh
python -I tests/test_freebase.py      # unit tests, offline
python -I scripts/check_style.py      # line length, final newline
uvx pyflakes lib tests scripts install.py bench
python -I bench/run.py bugfix         # one side-by-side benchmark run
```

CI runs the unit tests on Windows, macOS and Linux, and the style check and pyflakes
on Linux.

## Documents

- [docs/design.md](docs/design.md): design and verified behavior
- [docs/build.md](docs/build.md): build steps, install, status
- [docs/runs/summary.md](docs/runs/summary.md): benchmark results
