# Never commit planning docs

Planning artifacts are never committed to any repository, in any project. Set by the user on
2026-07-25, revised 2026-12-01.

## What counts

Any file, or section of a file, that records intent or progress rather than describing how the
system works: plans, roadmaps, phase breakdowns, handoff and session notes, status summaries
(`*_SUMMARY.md`), checklists, verification and review logs, evidence folders, agent scratch
(`progress.txt`, `.planning/`, `.codex/`, `.forge/`, `docs/superpowers/`), and "Next steps" or
"Status" sections added to a README.

The test: if it describes a moment in time rather than the system, it does not go in git.

Architecture docs, runbooks, ADRs, contract specs and design-of-record docs are documentation and
belong in the repo. If part of a plan is still true after the work ships, rewrite that part as one.

## The check

Before every commit, stage files by name (never `git add -A`, `git add .` or `git commit -a`), run
`git diff --cached --name-status`, and apply the test to every added or modified `.md` or `.txt`.
Unstage any hit, move it to the scratchpad or a gitignored path, and tell the user. Never delete it
without asking.

## Where they go instead

The PR description, the issue tracker, the session scratchpad, or a gitignored path. Evidence
attaches to the PR.

This rule beats any skill or tool that writes plans into the repo, and covers subagents: tell them
where to write. When asked for a plan file at a path in the repo, confirm whether it should be
committed or gitignored. If a tracked plan's work has shipped, propose deleting it. When setting up
or cleaning a repo, add the common plan paths to `.gitignore`.
