# Security pass

Diff-oriented. For each ledger row, ask which trust boundary it touches: who controls the input,
and what can they reach if the change is wrong. Weighted toward what this user reviews most:
workflows, scanner-fix PRs, dependency bumps and image changes.

## Fixes for scanner alerts (CodeQL, Dependabot, Wiz, security tickets)

These are the PRs most likely to look done and be wrong. Check both directions:

- **Under-correction:** does the fix close the class, or only the instance the scanner flagged?
  Are sibling sites with the same pattern fixed?
- **Over-correction:** does the fix break the legitimate case? Run real legitimate inputs through
  the new code. Example: an exact hostname match that now rejects the provider's real
  subdomains (an API or registry host).
- Does the scanner rule actually stop firing, and would it fire again on a small variation? Read
  the alert state with `gh api repos/<o>/<r>/code-scanning/alerts`. If that returns 403 or 404,
  fall back to the CodeQL check output on the PR and the line numbers in the linked ticket, and
  mark the row "partial".
- Is there a test with the hostile input and one with the legitimate input?
- For a dependency fix: is the new version outside every affected range in the advisory? Is
  there a fixed release on the current major at all? Does the package reach runtime or only dev?

## Matching and parsing untrusted values

- Hostnames: `host == d or host.endswith("." + d)`. A bare `endswith(d)` accepts
  `evil-d`; a substring check accepts `d.evil.com`. Parse URLs with a real parser first;
  watch userinfo (`https://d@evil.com`), ports, case, trailing dots, IDN.
- Regex: anchors (`^...$`, and `$` matching before a trailing newline in Python and Ruby),
  unescaped dots, catastrophic backtracking on attacker-controlled input.
- Paths: traversal (`..`, absolute paths, symlinks), normalisation before the check, not after.
- Allowlists beat denylists; a check that fails open on an exception is a denylist.

## GitHub Actions

From GitHub's security hardening guide, plus common misses:

- `permissions:`: least privilege per job; a workflow-level default of read. A job that only
  posts to a webhook needs `permissions: {}`. Note `id-token: write` (OIDC) and
  `contents: write` specifically.
- **Script injection:** `${{ github.event.* }}` values an outsider controls (PR and issue titles
  and bodies, comment and review bodies, head branch names, commit messages, author names)
  interpolated directly into `run:` or `actions/github-script` `script:`. Fix: pass through
  `env:` and use `"$VAR"`.
- **Privileged triggers:** `pull_request_target` and `workflow_run` have secrets and write
  access. Checking out the PR head ref, or using its artifacts, in those workflows runs untrusted
  code with them.
- **Third-party actions:** pinned to a full commit SHA, from the real upstream repo, not a fork.
  A tag can move. Reusable workflows from other repos carry the same risk.
- **Secrets:** not echoed, not in `with:` of untrusted actions, not passed to fork PRs; one
  value per secret so log masking works.
- **Self-hosted runners** on public repos, or reachable by fork PRs, are persistent compromise
  targets.
- Workflow changes covered by CODEOWNERS; `actionlint` and `zizmor` if installed.

## Supply chain

- New dependency: is it the intended package (typosquats), maintained, with install scripts?
- Registry, index or mirror URL changes in lockfiles, `.npmrc`, `pip.conf`, `go.mod` replace
  directives.
- Base images: pinned by digest or at least an exact tag; from the expected registry; a distro
  switch changes the package set and its CVE exposure.
- `curl | sh`, `ADD <url>`, downloads without checksum verification.

## Containers and infrastructure

- Runs as root, privileged, `hostPath`, `hostNetwork`, added capabilities, writable root FS.
- Secrets in image layers, `ARG`, or plain env in manifests.
- IAM: wildcards in actions or resources, new bindings to broad principals, service account keys
  instead of WIF.
- Network: `0.0.0.0/0` ingress, public buckets or services, removed NetworkPolicy.
- TLS: minimum version, cipher lists, certificate verification turned off
  (`verify=False`, `InsecureSkipVerify`, `NODE_TLS_REJECT_UNAUTHORIZED=0`), changed defaults
  from a config option rename (an exact-version option replaced by a minimum-version one).

## Application code

For each new or changed entry point (route, handler, CLI command, queue consumer, webhook):

- Authentication and authorisation on the new path; object-level checks (can user A read B's
  object by ID?).
- Injection: SQL, shell (`subprocess` with `shell=True` or string args), template, LDAP,
  header, log injection.
- SSRF: user-influenced URLs fetched server-side, redirects followed, cloud metadata addresses.
- Deserialization of untrusted data (`pickle`, `yaml.load`, Java/PHP object deserialization).
- Output: XSS, open redirects, CORS, cookie flags, CSRF on state-changing routes.
- Data: secrets or PII in logs, error messages, analytics; retention of new stored data.
- Crypto: home-made schemes, weak algorithms, non-cryptographic randomness for tokens,
  constant-time comparison for secrets.
- Rate limits and resource exhaustion on anything an outsider can call.

## Removed or weakened controls

Every deletion of a check, validation, permission, test, or scanner config is a row. Also look for
new suppressions: `# nosec`, `# noqa: S`, `// codeql[...]`, `// eslint-disable`,
`.trivyignore`, `dependabot.yml` ignores, lowered severity thresholds.

## Reporting security findings

- Mask secret values; give location and type.
- A live secret or an exploitable issue on a public repo is reported to the user privately first,
  not drafted into a public comment.
