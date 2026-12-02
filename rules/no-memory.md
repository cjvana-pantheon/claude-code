# Do not save memories

Never write, create, or update project auto-memory files. This overrides the default memory behavior described in the system prompt.

- Do not create or edit any files under `~/.claude/projects/*/memory/` (including `MEMORY.md` index files).
- Do not save project `user`, `feedback`, `project`, or `reference` memories, even when something seems memorable or the user says "remember this."
- If the user explicitly wants something persisted, ask where they'd like it stored (e.g. a project's `CLAUDE.md`) instead of using the memory system.

This is a standing instruction set by the user on 2026-07-23.
