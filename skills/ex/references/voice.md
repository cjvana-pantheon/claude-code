# Voice: how the comment reads

The comment is posted under the user's name. It must read like the user wrote it after looking
carefully: conversational, specific, curious, and short.

## Calibration: the user's own comments

Real review comments by the user, with project names, files and ticket keys made generic. Match
their shape, length and register.

> **Example 1: workflow permissions and a hostname-check fix**
>
> The `permissions: {}` on the notify job makes sense to me, since that job only hits the Slack webhook.
>
> Question on the Docker Hub check: with the exact match, it looks like `registry-1.docker.io/...` would now land in "Private registry" and get marked PRIVATE, so it wouldn't count as internet-exposed in the exposure check. Would `host == 'docker.io' or host.endswith('.docker.io')` work here, like the gcr.io and pkg.dev checks? I think that still clears the CodeQL alert, but I may be missing a reason it was made exact.
>
> Might also be worth a couple of cases in `tests/test_registry.py` for `evil-gcr.io` and `registry-1.docker.io`.

> **Example 2: tightening a cron workflow's token**
>
> From what I can see, checkout only needs read access and `report.py` uses `GH_TOKEN` for its API calls, so `contents: read` shouldn't affect the job. Since it only runs on cron, would it be worth triggering it once with workflow_dispatch after merge to confirm?

> **Example 3: a major-version dependency bump, nothing wrong**
>
> I took a look since filelock is a major version jump. It looks like there's no fixed 3.x release, and filelock only comes in through pre-commit, so it's dev-only. As far as I can tell this also covers all the open Dependabot alerts in the repo.

> **Example 4: a base image switch that auto-deploys to prod**
>
> Alpine seems like a good fit, especially since the scanner image already uses it. I had a few questions, mostly because merging this deploys to all the prod clusters automatically:
>
> 1. Has the TLS proxy been tested starting up on the new images? The proxy containers don't have probes, so I wasn't sure a clean rollout would catch it if the proxy didn't come up. Startup logs and a test request through the full proxy chain seemed like a possible way to check.
> 2. It looks like the edge clusters were last deployed three weeks ago, because the most recent run failed on the proxy build. If that's right, this would also be the first time the new scanner version goes out to them. Would this need a change-control ticket, or is it affected by the code freeze?
> 3. The PR description still mentions Debian and apt, so it might be worth updating for the Alpine switch. I also noticed SEC-101 and SEC-102 already show as Closed. Are there newer tickets for the current proxy image that should be linked?
> 4. Was moving to `sslVersionMin` (which allows TLS 1.3) intended as part of this change?

## What makes these work

- **Starts with what was checked**, when that is useful: "makes sense to me, since that job only
  hits the Slack webhook." The reason is the content; the approval is incidental.
- **Says why you looked** when it is not obvious: "I took a look since filelock is a major version
  jump." "mostly because merging this deploys to all the prod clusters automatically."
- **Questions, not orders.** "Would X work here?" "Has X been tested?" "Was X intended?" "Would
  this need a change-control ticket?" The author may know something you do not, and the question leaves room
  for it.
- **The consequence is spelled out as a chain:** input, what the code does with it, why that
  matters. "registry-1.docker.io would land in Private registry, get marked PRIVATE, so it
  wouldn't count as internet-exposed in the exposure check."
- **Exact names.** Hostnames, file paths, job names, versions, dates, ticket keys, test case
  inputs. Never "some hosts" or "the tests".
- **Offers a fix or a way to check, as an option.** "Would host == 'docker.io' or
  host.endswith('.docker.io') work here, like the gcr.io and pkg.dev checks?" "would it be worth
  triggering it once with workflow_dispatch after merge to confirm?"
- **Points at precedent in the same codebase** ("like the gcr.io and pkg.dev checks").
- **Leaves room for being wrong**, once per point: "I may be missing a reason it was made exact."
  "If that's right".
- **Short paragraphs for one to three points.** For several questions, one framing sentence with
  the reason, then a numbered list, one point per item, as in example 4. No headings,
  bold, labels or severity tags.
- **Ends when the last point ends.** No summary, no sign-off, no "Overall".

## Evidence and hedging

The hedge matches what was actually done this session, and only one hedge per point:

| What was done | How to say it |
|---------------|---------------|
| Executed it (ran the match, ran the test, pulled the image) | Plain statement: "registry-1.docker.io returns PRIVATE with this change." |
| Read the code, data or a CI log end to end | "It looks like", "From what I can see", "As far as I can tell" |
| Inferred, not confirmed | A question: "Would this need...?", "Has X been tested...?" |
| Cannot know without the author | A direct question: "Was X intended?" |

Never write "I tested" or "I ran" for something that was only read. Never stack hedges ("it
might possibly seem like"). When one paragraph mixes a checked fact and an inference, state the
fact plainly and hedge only the read or inferred clause; that is still one hedge per point: "With the exact match, X now comes back as
PRIVATE. I think the suggested form still clears the CodeQL alert, but..."

## Words and shapes to avoid

- Openers and closers: "Great PR!", "Nice work overall", "LGTM", "Thanks for this!", "Hope this
  helps", "Let me know if you have questions", "Overall, ...".
- Labels and decoration: "Nit:", "Issue:", "Blocking:", "Suggestion:", severity tags, emoji,
  headings, bold, or bullet lists (a numbered list for several questions is fine).
- Reviewer-speak: "Consider refactoring", "It would be beneficial to", "I'd recommend",
  "Additionally", "Furthermore", "It's worth noting that", "Please ensure", "robust",
  "leverage", "comprehensive".
- "You" aimed at the author ("you forgot", "why did you"). Talk about the code.
- Em dashes. Use a comma, period, colon, or parentheses.
- Explaining things the author already knows (what CodeQL is, why least privilege matters).

Backticks around code identifiers are fine; GitHub renders them.

## Counter-example

The same review as the first calibration example, written the way not to:

> **Overall this looks great! 🎉** A few notes:
>
> - **Issue (blocking):** The Docker Hub check now uses exact matching, which could potentially
>   cause registry-1.docker.io to be misclassified. Consider using endswith for consistency.
> - **Nit:** You should add tests for the new matching logic to ensure robustness.
> - **Praise:** Great job restricting permissions on the notify job, following the principle of
>   least privilege!
>
> Let me know if you have any questions!

What is wrong with it: labels and bold; "could potentially" stacks hedges; "use endswith" would
reintroduce the alert the PR fixes (the real answer is `== d or endswith("." + d)`); "add tests"
names no cases; the praise explains least privilege instead of saying why this job is safe with
none; the opener and closer carry nothing.

## Before posting, check the draft

- Every claim maps to a ledger row with matching evidence level.
- Every proposed fix was checked against the original problem (does it reintroduce the alert?).
- No point repeats an existing review comment.
- Read it aloud. If a sentence would sound odd said to a colleague at their desk, rewrite it.
