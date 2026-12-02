# claude-statusline

A status line for Claude Code. It shows three lines under the prompt:

~~~
 ϟ Opus 5.5 ╱ xhigh · Fable advisor ╱ ~/work-dashboard ╱ main +1 ~2 ╱
ctx ━━━━━━━━━━ 14% 137k/1M · $2.82 · +565 −9 · up 8m · cache 49m
budget ━━━━━━━━━━ 3% ≈$33/$1,000 · $26/day · lasts 37d · aim ≤$33/day · synced 5m ago
~~~

1. **Session.** The model and effort sit on a yellow badge, followed by the advisor
   model, the working directory and the git branch with its counts (↑ahead ↓behind +staged
   ~modified ?untracked !conflicts). Worktree, PR, agent and vim mode are added when present.
2. **Context and cost.** This line has a context-window gauge (it turns terracotta at 70%), the
   session's cost and lines changed, and the session's run time. It also shows how long until the
   prompt cache goes cold, and the plan limits when Claude Code sends them.
3. **Monthly budget.** This line shows spend against the seat's monthly cap, the average per day,
   how long the rest of the cap lasts at that pace, and the per-day spend that stays under it.

Colors:

| Color | Hex | Used for |
| --- | --- | --- |
| Yellow | #FFCA28 | the model badge only, with black type |
| Ink | #1A1A1A | text, and the effort segment |
| Sand | #EBE6DC | the directory segment |
| Stone | #D4D0C8 | the branch segment |
| Concrete | #8E9094 | labels |
| Terracotta | #C95A3D | warnings |

## Install

~~~sh
./install.sh                 # copy to ~/.claude/statusline.py and set statusLine in settings.json
./install.sh --link          # symlink instead, so edits in this repo go live
./install.sh --auto-sync     # also refresh the server-side spend every 15 minutes (below)
./install.sh --remove-auto-sync
~~~

This needs `python3` (standard library only) and `jq` for the installer. The installer writes:

~~~json
"statusLine": { "type": "command", "command": "/path/to/python3 -I ~/.claude/statusline.py", "refreshInterval": 30 }
~~~

The slanted separators, bolt and branch icons are powerline and Nerd Font glyphs. They are used
automatically in Ghostty, iTerm2, WezTerm and kitty, and plain blocks are used elsewhere. Set
`STATUSLINE_NERD_FONT=1` or `STATUSLINE_NERD_FONT=0` to force either style.

## How the budget line works

- **Cap and starting figure:** Claude Code does not send Enterprise spend on the status line's
  stdin. The script reads the copy Claude Code keeps in `~/.claude.json`
  (`cachedUsageUtilization`), which Claude Code refreshes when you open `/usage`. That gives the
  cap and the server-side spend at that moment.
- **Between syncs:** each session's own cost (`cost.total_cost_usd`, list price) is added on top.
  Each claude process keeps one small state file per session in
  `~/.claude/statusline-state/sessions/` (named `<session>.<pid>.json`). Only that process's
  status line runs write it, under a lock, with a write to a temp file followed by a rename. A
  process's cost only grows, so a lower value is a late, superseded run and is ignored. A resumed
  session runs in a new process and gets its own file, whether its cost restarts or is restored.
- **The ≈ sign:** it marks an estimate. Between syncs the estimate only covers Claude Code on this
  machine, so claude.ai and other devices are added when you next open `/usage`. The sync age is
  shown when it is more than 6 hours old, and it turns terracotta after a day.
- **Billing cycle:** the cycle is assumed to be the calendar month, resetting on the 1st at 00:00
  UTC. After the month turns, the line asks you to open `/usage` again.
- **Verdict:** for the first 3 days of the month there is too little data for a verdict, so the
  line shows the target ("aim ≤$X/day"). After that it shows "on pace", or "slow to ≤$X/day" in
  terracotta when the current average would hit the cap before the month ends.
- **Cleanup:** state files older than 40 days are deleted.

### Keeping the server figure fresh

Opening `/usage` in any session refreshes the figure. So does a headless run,
`claude -p /usage --safe-mode`. That run makes no model request and costs nothing. Claude Code
skips the refresh if the last one was under about a minute ago.

`./install.sh --auto-sync` installs a launchd agent (`local.claude-statusline.usage-sync`) that
does this every 15 minutes, with a 120-second time limit. It runs in `--safe-mode`, so no
plugins, hooks or MCP servers start. To remove it, run `./install.sh --remove-auto-sync`. Errors
go to `~/.claude/statusline-state/usage-sync.log`.

## Advisor

The advisor model comes from the `--settings '{"advisorModel": ...}'` flag on the `claude` process
that runs the status line, which is how a shell alias sets it. When that flag is absent, it comes
from `advisorModel` in `~/.claude/settings.json`.

## Tests

~~~sh
python3 -m unittest discover -s tests -v
~~~

The tests run against a temporary `HOME`. They cover rendering at several widths, hostile and
missing input fields, every state transition in the budget ledger, concurrent writers and
readers, and a `git` that hangs and ignores SIGTERM.
