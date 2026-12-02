# Review dimensions

Questions to answer for each hunk and each consumer on the ledger. Skip what does not apply to the
file type; do not skip a dimension because the change "looks small".

## Correctness

- Does it do what the intent sentence says, for every input the callers actually pass?
- Boundaries: empty, one, many, max; null/None/missing key; zero, negative; unicode; very long
  strings; trailing slash, trailing dot, mixed case, ports in hostnames.
- Exact versus prefix/suffix/substring matching. Tighten a match and you can drop legitimate
  inputs; loosen it and you let in hostile ones. Check both directions with real values.
- Error paths: what happens on exception, timeout, partial failure? Does it fail open or closed?
  Are errors swallowed?
- State: ordering assumptions, retries that double-apply, idempotency, caches that keep stale
  values, race conditions and TOCTOU in concurrent or async code.
- Time: timezones, DST, date without a timezone, clock skew, cron syntax and the timezone the
  scheduler uses.
- Types and units: seconds versus milliseconds, bytes versus megabytes, string versus int from
  env vars and YAML (`on`, `yes`, `0755` are not strings in YAML 1.1).
- Shell: quoting, `set -euo pipefail`, word splitting, a pipeline that hides a failure.

## Design and simplicity

- Does the change belong here, or in a shared library or another layer?
- Is it more general than the problem needs? Speculative options and extension points are a
  cost.
- Does it duplicate something that already exists in the repo?
- Will the next person understand it? If a review question needs an explanation, the fix is a
  code comment or a simpler shape, not an answer in the PR thread.

## Tests

- Does a test fail if the change is reverted? Run it with the change reverted if cheap.
- Do the tests cover the inputs the bug or alert was about, and the legitimate inputs the fix
  must still allow?
- Are assertions specific? A test that only checks "no exception" or uses a mock that returns
  whatever is asked proves little.
- Flaky patterns: sleeps, real network, order dependence, shared state between tests.

## Operations and deploy

- Config: is every new env var, secret or flag set in every environment, with a safe default?
- Rollout: does old code run against the new schema/config, and new code against the old,
  during the deploy window?
- Resource and performance: N+1 queries, unbounded loops or result sets, missing pagination,
  missing timeouts on network calls, memory held across requests.
- Observability: will a failure show up in logs, metrics or alerts? Are probes present and
  meaningful?
- Container and base image changes: libc (glibc versus musl), shell (`bash` versus BusyBox
  `sh`), user and UID, file paths, CA bundle location, timezone data, package names and versions
  all change. Does the process actually start on the new image?
- Dependency bumps: read the changelog between the old and new versions for breaking changes;
  check whether the package is runtime or dev-only; check which alerts the bump closes and which
  it does not.

## Docs and description

- README, runbooks, `--help` text, config examples and code comments updated for the behaviour
  change; docs removed for deleted code.
- PR title and description match the final diff.

## File-type notes

| File type | Also check |
|-----------|------------|
| GitHub Actions workflow | Triggers, `permissions:`, `if:` conditions, `needs:`, concurrency groups, matrix, required checks; see security.md |
| Dockerfile | Base image and pin, user, layer order, `COPY` scope and `.dockerignore`, entrypoint and signals |
| Helm/k8s | Probes, resources, securityContext, selectors and labels, rollout strategy, PodDisruptionBudget |
| Terraform | `plan` output if available, `force_new` replacements, `prevent_destroy`, state moves, provider version bumps |
| SQL migration | Locks on large tables, backfill size, reversibility, default values on new NOT NULL columns |
| Lockfile only | Matches the manifest; no unexpected transitive additions or registry changes |
