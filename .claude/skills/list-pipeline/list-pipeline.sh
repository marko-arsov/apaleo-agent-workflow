#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../pipeline/root.sh"
ROOT="$(resolve_root)"
cat <<'EOF'
Apaleo implementation pipeline
==============================

Plan
----
  /specify                 Opus planning: questions + assumptions → examples, decisions, traps, steps

Simple manual lane
------------------
  /specify HC-3333
  /implement HC-3333        tests first + plan steps + verify + self-review in one session; no runner or publish
                            isolated bugfix: reproduce, red regression check, fix, green — still this lane

Selected execution lane
-----------------------
  /implement-tests         test-only TDD red phase; required when tests change
  /implement               product code + internal verify/fix loop; always required
  /review <branch> [bugs|polish] [focus]  bug/security/perf hunt, then simplify-reviewer removals and rule polish; reports, then applies what you pick
  /commit-and-push         optional deterministic publish
  /create-pr                optional pull request, marked ready for review; requires commit-and-push
  /implement-pipeline      detached fresh stages + autonomous recovery + progress/verification

Progress and continuation
-------------------------
  /implement-pipeline HC-3333 --status
  /implement-pipeline HC-3333 --watch
  /implement-pipeline HC-3333 --answer '<answer>'   resume the exact paused stage session

  The shell-only watcher reports about every 90 seconds and uses no model tokens.

Manual after the pull request
---------------------
  /pr-oneliner [id|branch|PR]          short PR line, then each link
  /address-pr-comments                 human review comments
  /address-pr-comments --bugbot        Cursor Bugbot loop; always restore draft
  /address-pr-comments --draft-bugbot-replies
  /diagnose-ci                         flaky rerun or sync-and-push is automatic; a code fix waits
  /test-on-staging [ids|PRs…]          Jenkins + staging + focused smoke → safe for prod / quick fix / revert

Support rotation
----------------
  /support-rotation <thread|HC-id>     verify the cloud Outcome, reproduce, then next steps: ask, escalate, reply, issue

Utilities
---------
  /commit  /push  /checkout-branch  /sync-with-base  /migration-script  /open-rider
  /worktree-start  /worktree-list  /worktree-remove
  /e2e-stack-status  /e2e-stack-release  /e2e-test-overview
  /peer-pr-review  /peer-rfc-review  /wizard  /update-agent-skills
  /update-models  /update-workflow  /publish-workflow  /add-rule  /prune-context  /pipeline-workflow  /list-pipeline

Manual recovery
---------------
  /test-and-fix            reusable procedure after PR-comment/manual changes; not a pipeline stage

Default AI routes
-----------------
  /update-models   confirmed machine/project model and effort defaults; watch records cited evidence
  /specify         plans on Opus; pipeline lane evaluates stage routes offline; approved routes remain frozen

Audit
-----
  python3 "$ROOT/.claude/skills/pipeline/workflow_audit.py" --root "$ROOT"

Docs: $ROOT/.claude/skills/WORKFLOW.md
EOF
echo "ROOT=$ROOT"
