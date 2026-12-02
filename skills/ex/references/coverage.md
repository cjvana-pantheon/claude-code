# Coverage: what "exhaustive" covers

Build `$SCRATCH/ledger.md` with one row per item below. Columns:
`item | where it is consumed | what was checked | status (cleared / finding / could not verify) | evidence`.

## 1. Every changed hunk

List every file and hunk from the diff, including the ones that look trivial: lockfiles,
generated files, deleted files, renames, mode changes (`old mode 100644 / new mode 100755`),
binary files, whitespace-only hunks in YAML or Makefiles (indentation is syntax there).

Read each changed file in full at the head SHA. A hunk in the middle of a function is reviewed in
the context of the whole function and its file.

Generated and vendored files: confirm they match their source (regenerate if cheap) rather than
reading line by line.

## 2. Every touched thing, and its consumers

For each hunk, list what it touches and find where each one is used across the repo, at head.
Search with `rg` in the worktree; for a cross-repo name, search the org with
`gh search code --owner <org> '<name>'`.

| Touched thing | Find its consumers by |
|---------------|-----------------------|
| Function, method, class, type | Callers and subclasses; changed signature, return value, raised errors, side effects |
| Constant, enum value, regex, allowlist | Every comparison and every place that builds or parses the same value |
| Config key, env var, CLI flag, feature flag | Every reader, defaults, Helm values, k8s manifests, `.env` examples, docs |
| Workflow job, step output, artifact, cache key | `needs:`, `steps.<id>.outputs`, downstream `workflow_run`, branch protection required checks |
| Docker image, base image, tag | Every Dockerfile `FROM`, Helm chart, manifest, CI job that builds or pulls it |
| Dependency | Every import of it; runtime or dev-only; which lockfiles change; transitive additions |
| DB schema, migration | Every query on the table or column, ORM models, backfills, readers on the old version during rollout |
| API route, message schema, file format | Every client, producer and consumer, including other repos and stored data |
| Deleted code | Every remaining reference (`rg` the name); docs and tests that mention it |
| Error handling, retries, timeouts | Who relied on the old failure mode |

A changed contract with an unchanged consumer is the most common real bug in a review. Each
consumer gets a row.

## 3. Sibling sites

Find code that does the same thing as the changed code but was not changed:

- The same pattern elsewhere (the PR tightens one URL check; do the neighbouring checks for other
  hosts use the new style, or the old?).
- The same value hard-coded in another place (a version, a hostname, a port, a TLS setting).
- The same fix needed in another service or environment (all clusters, all regions, all
  Dockerfiles in the repo).

Inconsistency between the changed site and its siblings is a finding or a question either way.

## 4. Intent versus diff

- Every change not explained by the one-sentence intent from step 2 is a row, for example a
  config option renamed to one with a different default, or a timeout changed in a dependency
  bump PR.
- The PR description, title and linked tickets still match the final diff (the description names
  the old base image or package manager after a switch; it claims something about the inputs
  that the code or real data contradicts).
- Linked tickets: status (already Closed?), and whether a newer ticket should be linked.
- The commits: a fixup that reverts an earlier commit, a debugging change left in.

## 5. Outside the diff: what the merge sets in motion

Read the repo's CI/CD config and the deploy path. Each item below is a row, even when the
answer is "nothing".

- **What merging triggers.** Auto-deploy on push to main? Which environments and clusters? A
  release, tag, image publish, package publish?
- **What else ships with it.** Find the last successful deploy per environment
  (`gh run list --workflow <deploy> --branch main --status success --limit 5`) and diff what has
  merged since. If an earlier deploy failed for one environment, this merge may be the first to
  ship several changes there.
- **Change control.** Does the target need a change-control ticket, or is there a code freeze?
- **How it will be verified after merge.** A change to a cron-only or tag-only workflow does not
  run on the PR. Name how to exercise it (`workflow_dispatch` once after merge).
- **Rollback.** Can it be reverted cleanly? Migrations, published packages and deleted data
  cannot.
- **Runtime safety nets.** Probes, health checks, alerts. A container with no probes will roll out
  "cleanly" even if its process never starts.

## 6. Tests

For each behaviour change, which test fails if the change is reverted? If none, that is a row.
Name the missing cases specifically (the hostile input and the legitimate input that the change
must still accept), and the file they belong in.

## Closing the ledger

No row is left without a status. If a check passed but part of it could not be read (the code is
right, the alert state is not visible), mark it cleared and add "partial:" with what is missing. "Could not verify" rows say what would settle them (access,
a log, the author's answer). These often become the questions in the comment.
