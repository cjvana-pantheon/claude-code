# Write a comment only when the code can't say it

Set by the user on 2026-12-01, from the `unneeded-comments` entry in `~/.claude/MISTAKES.md`.

## What counts

Every comment and docstring I add or change, in any file: source, tests, shell scripts, config,
YAML, Dockerfiles, SQL, CSS and ignore files.

## Needed

A comment is needed when it says something a reader who knows the language can't get from the code:

- Why: a constraint, an invariant, or the reason the obvious alternative is wrong.
- A workaround for a specific bug or quirk, with the version, link or date it was verified.
- A contract the signature can't express: units, side effects, errors, thread safety, ordering.
- A warning about code that looks wrong or redundant but must stay.
- A link to the spec, the issue, or the source of copied code.
- Anything the toolchain reads (shebang, `# noqa`, `//go:build`, license header) or the project's
  linter or conventions require.

## Not needed

- Restating the code or a name: `x += 1  # increment x`, `# Import modules`, a docstring that
  repeats the signature.
- Labels and section headers over lines that already say what they are, in config and ignore files
  too.
- Narrating the edit or the session: "added", "new", "fixed", "now uses", "per the review",
  "finding 4". That goes in the reply, the commit message or the PR.
- Commented-out code. Version control has it.
- A comment explaining a bad name or a tangled block. Rename or restructure instead.

## The check

Before finishing an edit, re-read every comment and docstring I added or changed (`git diff -U0`
where there is a repo). For each one: if it were deleted, would a reader who knows the language lose
something the code can't say? If not, delete it.

Do not over-correct. A non-obvious why still gets its comment. Leave existing comments alone in code
I am not otherwise changing, but fix or delete any that my change makes false: a wrong comment is
worse than none.

Basis: PEP 8, the Google C++ and Python style guides, and the Linux kernel coding style (section 8).

## If this recurs

Record the date, project and comment here, and add its pattern to "Not needed".
