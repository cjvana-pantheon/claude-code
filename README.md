# claude-code

A Claude Code skill, four rules and a status line I use.

| Path | What it is |
|------|------------|
| `skills/ex/` | `/ex`: an exhaustive PR review. Builds a private ledger covering every changed hunk and everything it touches, verifies each finding, then drafts a short comment in your voice and waits for approval before posting. |
| `rules/mistakes-log.md` | Keep a running `~/.claude/MISTAKES.md` of your own mistakes, grouped by root cause; an entry that reaches three occurrences becomes a rule. |
| `rules/unneeded-comments.md` | Write a code comment only when the code can't say it. |
| `rules/no-planning-docs.md` | Never commit plans, handoff notes, status summaries or agent scratch to a repo. |
| `rules/no-memory.md` | Turn off Claude Code's auto-memory writes. |
| `statusline/` | A three-line status line: model and git state, context and session cost, and monthly spend against an Enterprise seat cap. See its README. |

## Install

```bash
cp -R skills/ex ~/.claude/skills/
mkdir -p ~/.claude/rules && cp rules/*.md ~/.claude/rules/
```

Files in `~/.claude/rules/` load into every session. `skills/ex/references/voice.md` is calibrated
on my own review comments; replace the examples with yours.
