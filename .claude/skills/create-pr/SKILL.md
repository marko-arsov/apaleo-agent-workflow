---
name: create-pr
description: Mechanical wrapper. Runs the sibling script and presents its outcome clearly. Stops on ASK.
disable-model-invocation: true
---

# Create PR

Read `$ROOT/.claude/skills/references/chat-output.md`. Run the script, present its outcome
according to that reference, and stop.

```bash
"$ROOT/.claude/skills/create-pr/create-pr.sh" "$@"
```

Do **not** read repo files, grep, explore, restate rules, or "verify" another way.

The script opens pull requests (`gh pr create`) and marks each one ready for review (`gh pr ready`), then `gh pr edit` for companion links. An existing open draft is updated and marked ready. A closed pull request stops the script.
Every new body uses the repository template: **What and why**, **How it was tested**, and
**Risks and announcements**. **What and why** is the Linear link plus the first short paragraph of
the product plan's `## Observable outcome` (or `## Outcome`, or a legacy summary). Scope lists and
acceptance criteria stay out of the body. **How it was tested** names up to two unit-test files
from `implementation.md` and says whether end-to-end coverage is in this pull request, in a
companion pull request, or absent. **Risks and announcements** is the plan's `## Production apply`
or `## Rollout` paragraph, or `None`. Never use `git log` as PR copy: stacked-branch history
includes unrelated ancestor work. When `migration.sql` exists, the flattened script follows the
risks section. On a re-run, the three sections are rewritten and a CodeRabbit summary or a
test-judge note after them is kept. When `test-judge.md` exists in the plan directory, that note
is appended. A local restore that failed is not a passed verification.

- **Title:** the imperative summary from the prompt or product heading. Process suffixes such as
  `Prompt and research`, `Prompt & decisions`, and `Decisions and research` are ignored. If both
  headings are only a process label, the Linear issue title in the prompt is used. An apaleo plan
  that states `` `[DB-MIGRATION] <issue> <summary>` `` for this PR uses that full title. A development
  PR that still contains payment E2E uses `Cover … in E2E`.

- **Linear:** issue URL on the first line of **What and why**. Companion pull requests are an `Also:` line under it.
- **End-to-end:** `this PR` when that repo's diff touches `e2e/` (core, identity, and other migrated services). Absent when it does not. A development PR is the end-to-end link only when its diff touches `src/tests` (payment). Agent-skills and angular-api-proxy stay without end-to-end coverage.

No issue, branch, or PR → follow `$ROOT/.claude/skills/references/feature-argument.md` before
running the script. Ask only when that feature is not certain.

Ambiguity (dirty worktree, diverged branch, lock held by another branch) → stop and ask. Do not investigate.

## Automated use (`/implement-pipeline`)

When selected, this stage is **required**. The runner/script creates the pull requests and marks them
ready for review without speak-as-user confirmation. Stop only for real mechanical blockers: missing
branch/push, `gh` failure, ambiguous repos, or a closed pull request. Fix the blocker externally, then rerun.
