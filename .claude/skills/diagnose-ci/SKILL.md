---
name: diagnose-ci
description: >-
  Manually diagnoses failing CI for an existing Apaleo pull request. A flaky Jenkins
  rerun, or a sync with origin/master and push when CI must run on current
  master, happens in the same turn. A product or test fix still waits for
  confirmation. Not an implementation-pipeline stage.
disable-model-invocation: true
model: grok-4.7-high
effort: high
argument-hint: "[branch-name | PR url]"
---

# Diagnose CI

This is a manual after-PR flow. It is never selected by `/implement-pipeline`.

## First turn: diagnose, then act when the remedy is mechanical

1. Resolve the target branch and feature worktrees; parked mains stay on `master`. With no branch
   or PR, follow `references/feature-argument.md` and use this conversation's one feature.
2. Read open PRs and `gh pr checks` for apaleo, development, identity, agent-skills, and angular-api-proxy worktrees that exist.
3. If all checks are green, write `ci-report-<n>.md`, report green, and stop without edits.
4. For a red Jenkins check, fetch only that branch job's latest completed build metadata and console
   via the read-only procedure in `references/jenkins-fetch.md`.
5. Classify the failure and choose one recommendation: `rerun`, `sync-and-push`, or `wait`.
6. Write `ai-plans/<branch>/ci-report-<n>.md` with the evidence and the recommendation.
7. Carry out `rerun` or `sync-and-push` in this same turn. Do not ask first. Stop and ask only for `wait`.

Do not implement a product or test fix on the diagnosis turn. `rerun` and `sync-and-push` are the
only actions that run without confirmation.

## Which recommendation

Compare the worktree with `origin/master` after the Jenkins fetch. `sync-with-base.sh` fetches;
a diagnosis that has not fetched yet runs `git -C <worktree> fetch origin master` before choosing.
Do not merge in that fetch.

**`rerun`** when all of these hold:

- The class is infrastructure, flaky, or shared environment.
- The remedy is another build of this same commit. No product edit and no test edit.
- The failing file, and the code it exercises, are unchanged versus `origin/master`, or the failure
  is a timeout, an agent/environment error, or one unrelated check.
- Commits on `origin/master` that this branch does not contain do not touch those files.
- The red check is this branch's Jenkins job. Never trigger Identity GitHub Actions.

**`sync-and-push`** when all of these hold:

- The remedy is to merge `origin/master` and push so the next CI run includes commits this branch
  does not have.
- Those commits touch the failing test or the code under test, and the change belongs on master
  rather than as an edit on this branch.
- The class is not a product or test fix, and it is not ambiguous. Auth, money, migrations,
  tenancy, and public contracts still `wait` when the merge is not obviously safe.

Being behind `origin/master` is not by itself a reason to merge. A flake in files master has not
changed is `rerun`.

**`wait`** for a product or test fix, an ambiguous failure, a missing companion change that is not
this sync, a formatting-bot update, or a second automatic attempt for the same head SHA and the
same failing test. A later `/diagnose-ci` that finds `Automatic rerun: <sha>` or
`Automatic sync-and-push: <sha>` in an earlier `ci-report-*.md` for that same test reports that
and waits. An explicit user request to rerun or sync is not this guard; follow that request.

## Automatic rerun

Run only the branch job whose GitHub target URL this diagnosis already fetched. Confirm the script
prints a display name containing the branch.

```bash
"$ROOT/.claude/skills/diagnose-ci/rerun-jenkins.sh" "<branch>" "<job-or-build-url>"
```

Record `Automatic rerun: <full-sha> <test-or-stage> build #<n> <url>` in the same CI report.
`status: already-running` means do not POST again; record the build that is already queued or
running. Exit 2 is an `ASK:` — stop, leave the report, and do not invent another Jenkins call.

## Automatic sync and push

`/sync-with-base`'s own "stop on exit 0" rule does not apply here. Run both scripts with the same
branch or PR argument:

```bash
"$ROOT/.claude/skills/sync-with-base/sync-with-base.sh" "<branch-or-pr>"
"$ROOT/.claude/skills/commit-and-push/commit-and-push.sh" "<branch-or-pr>"
```

A clean sync and a push that moves the branch start CI. Do not also run `rerun-jenkins.sh`.
Record `Automatic sync-and-push: <sha-before> -> <sha-after>` in the CI report.

If sync exits 0 up to date and the push reports nothing to push, HEAD did not change, so CI will
not start. Run the automatic rerun once for that same failure.

If either script exits 10, or sync exits 2, stop. Leave a conflicted merge in place and follow
`/sync-with-base`'s conflict path. Do not push a conflicted tree. Ask when the conflict is unsafe.

## Jenkins limits

Reading the failure uses only the GETs in `references/jenkins-fetch.md`. Confirm the returned job
URL and display name contain the target branch before reading the console.

The only POST is `rerun-jenkins.sh`, and only from Automatic rerun above. Never cancel, delete,
reconfigure, inspect unrelated jobs, or print credentials. Never trigger an Identity build. If
authentication is missing, ask the user to fix `JENKINS_URL`, `JENKINS_USER`, and `JENKINS_TOKEN`,
or paste the failed-stage log.

Save large consoles to `$LOG_DIR/logs/jenkins-<job>.log` and summarize with:

```bash
python3 "$ROOT/.claude/skills/pipeline/summarize_output.py" \
  --mode jenkins "$LOG_DIR/logs/jenkins-<job>.log"
```

## Classification

| Class | Recommendation |
|---|---|
| Product/test failure | `wait` — propose the smallest in-scope fix and focused verification |
| Formatting/expected CI bot update | `wait` — explain; usually no code change |
| Infrastructure/flaky/shared environment | `rerun`, or `sync-and-push` when current master changes the failing files |
| Missing companion branch/swagger/migration dependency | `wait`, unless the missing change is `origin/master` and the sync rule above matches |
| Ambiguous | `wait` — ask numbered questions |

Never weaken, skip, delete, or quarantine a test.

## After the user approves a code fix

Implement only the approved fix, run the narrowest useful local validation, update the same CI
report and `progress.md`, then follow `/commit-and-push`. Do not create a second PR or trigger
Jenkins by hand. A rerun or sync this skill already performed does not go through this section.

## Output

Automatic rerun:

```text
Resolved: <branch>
PRs: <urls>
Checks: <summary>
Jenkins: build #<n> <result> <url>
Report: ai-plans/<branch>/ci-report-<n>.md
Classification: <class>
Action: reran Jenkins — build #<n> <url> | already running
No code changes made.
```

Automatic sync and push:

```text
Resolved: <branch>
PRs: <urls>
Checks: <summary>
Jenkins: build #<n> <result> <url>
Report: ai-plans/<branch>/ci-report-<n>.md
Classification: <class>
Action: synced origin/master and pushed <sha-before>..<sha-after>
Next: CI runs on that push
```

Still waiting:

```text
Resolved: <branch>
PRs: <urls>
Checks: <summary>
Jenkins: build #<n> <result> <url> | skipped | unreachable
Report: ai-plans/<branch>/ci-report-<n>.md
Classification: <class>
Proposal: <bullets>
Awaiting confirmation to implement. No code changes made.
```

Confirmed-fix turn:

```text
Implemented: <bullets>
Checks run: <command → result>
Report: <path> updated
Commit/push: <result>
Next: wait for CI or run /diagnose-ci again if red
```
