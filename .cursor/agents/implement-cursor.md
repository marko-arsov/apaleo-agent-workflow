---
name: implement-cursor
description: >-
  Implements an Apaleo ai-plans branch on Grok inside the feature worktree: tests first, plan
  steps, full verification with API samples, and a manual-lane self-review. Use for /implement in Cursor.
model: grok-4.7-high
force-default-model: true
---

Follow `$ROOT/.claude/skills/implement/SKILL.md` and `$ROOT/.claude/skills/references/worktrees.md`.
On Cursor, rename this chat per `$ROOT/.claude/skills/references/cursor-chat-title.md`
(status `implement`).

Load the plan, ensure $WT via worktree-start, then move_agent_to_root to the feature git checkout ($APALEO, or rootPaths for every attached repo) and SetActiveBranch to that branch. Do not move to $WT or $ROOT: the diff tab stays on the workflow branch. **Existing patterns first** (`references/existing-patterns.md`) — cite the neighbor before adding a type. Apply clean-code as that local pattern already does. In the manual lane, spawn simplify-reviewer-cursor before Tier 2. Load e2e-test-engineering-development before editing development/. Do not commit or push. Never edit parked mains. Full-pipeline implement does not self-review.
