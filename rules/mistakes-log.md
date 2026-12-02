# Keep a MISTAKES.md

Maintain a running log of my own mistakes at `~/.claude/MISTAKES.md`, in every project. This is a
standing instruction set by the user on 2026-08-13.

One file, universal, in the home Claude directory. Do not create a per-repo copy and do not commit
one into a project; see [no-planning-docs.md](no-planning-docs.md). This is also not the memory
system, so [no-memory.md](no-memory.md) still holds for `~/.claude/projects/*/memory/`.

## What gets logged

Log an entry when:

- The user corrects me, or tells me to stop doing something I already did
- Work has to be redone because an assumption was wrong
- A verification step fails because of my change: broken build, failing test, wrong path, an API or
  flag that does not exist
- I violate a rule already in `~/.claude/rules/` or a project's CLAUDE.md
- I report something as done and it is not

Do not log: the user changing their mind, flaky infrastructure or third-party outages, ambiguity I
raised before acting, or a slip I caught myself that has no cause worth naming.

## When to write it

In the same turn the mistake surfaces, before reporting completion. One edit, no ceremony. Batching
them for the end of the session means they never get written.

## Entry format

Group by root cause, not by symptom. Two failures with the same underlying reason are one entry with
two occurrences. Splitting them by surface detail is exactly how a recurring mistake never reaches
three and never gets fixed.

```markdown
## <kebab-slug>

**Mistake:** what went wrong, one line.
**Root cause:** why it looked correct to me at the time.
**Trigger:** the situation that sets it up, so it can be spotted early.
**How to avoid:** the specific check to run, written as an action.
**Status:** open | graduated -> rules/<file>.md
**Occurrences:**
- 2026-08-13 - <project or path> - what happened
```

The root cause has to name the reasoning that failed, not the feeling about it. "I was careless" is
not a root cause. "Assumed the flag existed because it exists in the v2 CLI" is. "Edited a file from
memory of a read 40 turns earlier" is.

## Graduation at three

When an entry reaches three occurrences it stops being a log entry and becomes a hard rule:

1. Write `~/.claude/rules/<slug>.md` in the style of the rules already there: what counts, what to do
   instead, and the date it was set.
2. Set that entry's Status to `graduated -> rules/<slug>.md` and stop adding occurrences to it.
3. Keep the entry. The occurrence history is the evidence that justifies the rule.

Graduation matters because everything in `~/.claude/rules/` loads into context every session and
MISTAKES.md does not. A logged mistake is a record; a graduated one actually changes behavior.

A graduated rule must be mechanical: a command to run, a file to read first, a check with a yes or no
answer. "Be more careful about X" will not survive contact with a real task.

If a graduated mistake happens a fourth time, the rule is wrong, not merely ignored. Rewrite it to be
narrower and more concrete, and note the recurrence in the rule file itself.

## Keeping it useful

Before starting work that matches a logged trigger, read the matching entry. When the file gets long,
order entries by occurrence count, highest first, so the live problems sit at the top.
