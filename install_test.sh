#!/usr/bin/env bash
# Run install.sh against a temporary HOME and workspace.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REAL_HOME="${HOME}"
REAL_RECEIPT="${XDG_DATA_HOME:-$REAL_HOME/.local/share}/plovi/receipt.json"
REAL_COMMIT="${REAL_HOME}/.claude/skills/commit/SKILL.md"

stat_id() {
  stat -f '%m %z %i' "$1"
}

receipt_before=""
commit_before=""
if [[ -e "$REAL_RECEIPT" ]]; then
  receipt_before="$(stat_id "$REAL_RECEIPT")"
fi
if [[ -e "$REAL_COMMIT" || -L "$REAL_COMMIT" ]]; then
  commit_before="$(stat_id "$REAL_COMMIT")"
fi

tmp="$(mktemp -d)"
tmp="$(cd "$tmp" && pwd -P)"
trap 'rm -rf "$tmp"' EXIT

die() {
  echo "FAIL: $*" >&2
  exit 1
}

run_install() {
  local home="$1" ws="$2"
  [[ "$home" == "$tmp/"* ]] || die "refusing install outside temp home: $home"
  [[ "$ws" == "$tmp/"* ]] || die "refusing install outside temp workspace: $ws"
  [[ "$home" != "$REAL_HOME" ]] || die "refusing install against the real home"
  env -u XDG_DATA_HOME HOME="$home" bash "$ws/install.sh" "$ws"
}

new_workspace() {
  local ws="$1"
  mkdir -p "$ws/apaleo" "$ws/development" "$ws/host" "$ws/.cursor/agents"
  cp "$ROOT/install.sh" "$ws/install.sh"
  printf 'Apaleo marker\n' >"$ws/host/resolve-pipeline-root.md"
  printf 'Apaleo marker\n' >"$ws/host/resolve-pipeline-root.sh"
  printf '.claude/skills\n' >"$ws/.cursor/agents/example.md"
}

add_source_skill() {
  local ws="$1" name="$2"
  mkdir -p "$ws/.claude/skills/$name"
  printf 'name: %s\n' "$name" >"$ws/.claude/skills/$name/SKILL.md"
}

tree_digest() {
  python3 - "$1" <<'PY'
import hashlib
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
lines = []
for path in sorted(root.rglob("*")):
    rel = path.relative_to(root).as_posix()
    if path.is_symlink():
        lines.append("link\t%s\t%s" % (rel, os.readlink(path)))
    elif path.is_file():
        lines.append("file\t%s\t%s" % (rel, hashlib.sha256(path.read_bytes()).hexdigest()))
    elif path.is_dir():
        lines.append("dir\t%s" % rel)
sys.stdout.write("\n".join(lines))
PY
}

mkdir -p "$tmp/success-ws" "$tmp/success-home"
success_ws="$(cd "$tmp/success-ws" && pwd -P)"
success_home="$(cd "$tmp/success-home" && pwd -P)"
new_workspace "$success_ws"
add_source_skill "$success_ws" commit
add_source_skill "$success_ws" push
add_source_skill "$success_ws" review

wrapper="$success_home/.claude/skills/commit/SKILL.md"
mkdir -p "$(dirname "$wrapper")/scripts"
cat >"$wrapper" <<'EOF'
---
name: commit
description: "In plovi projects: Commit the current change. Elsewhere: Apaleo-only workflow: commit. (your own commit skill, kept by plovi)."
---

wrapper body
EOF
printf 'dispatch\n' >"$(dirname "$wrapper")/scripts/dispatch.py"
cp "$wrapper" "$tmp/commit-before"
cp "$(dirname "$wrapper")/scripts/dispatch.py" "$tmp/dispatch-before"

push_skill="$success_home/.claude/skills/push/SKILL.md"
mkdir -p "$(dirname "$push_skill")"
cat >"$push_skill" <<'EOF'
---
name: push
description: "Push the branch."
---

Elsewhere: Apaleo-only workflow: push. Listed only in the plovi receipt.
EOF
cp "$push_skill" "$tmp/push-before"
receipt="$success_home/.local/share/plovi/receipt.json"
mkdir -p "$(dirname "$receipt")"
python3 - "$receipt" "$push_skill" <<'PY'
import json
import sys

path, skill = sys.argv[1:]
with open(path, "w", encoding="utf-8") as handle:
    json.dump({"files": {skill: {"sha256": "0"}}}, handle)
    handle.write("\n")
PY
cp "$receipt" "$tmp/receipt-before"

review="$success_home/.claude/skills/review/SKILL.md"
mkdir -p "$(dirname "$review")"
cat >"$review" <<'EOF'
---
name: review
description: "Apaleo-only workflow: review. Resolve the Apaleo workspace and follow its canonical procedure."
---

owned copy
EOF

if ! log="$(run_install "$success_home" "$success_ws" 2>&1)"; then
  printf '%s\n' "$log" >&2
  die "expected install.sh to exit 0"
fi
grep -F -x "skip commit: managed by plovi (it runs the Apaleo router outside plovi projects)" <<<"$log" >/dev/null
grep -F -x "skip push: managed by plovi (it runs the Apaleo router outside plovi projects)" <<<"$log" >/dev/null
cmp -s "$tmp/commit-before" "$wrapper" || die "plovi wrapper changed"
cmp -s "$tmp/dispatch-before" "$(dirname "$wrapper")/scripts/dispatch.py" || die "plovi dispatch.py changed"
cmp -s "$tmp/push-before" "$push_skill" || die "receipt-owned skill changed"
cmp -s "$tmp/receipt-before" "$receipt" || die "plovi receipt changed"
[[ ! -L "$wrapper" && ! -L "$push_skill" ]] || die "plovi skill was replaced with a link"
router="$success_ws/host/routers/review.md"
[[ -L "$review" ]] || die "owned skill was not replaced with a link"
[[ "$(readlink "$review")" == "$router" ]] || die "owned skill link target is $(readlink "$review")"
grep -F -x "This entry point applies only inside the Apaleo workspace. If resolution fails, stop." "$router" >/dev/null
if grep -F "af-*" "$router" >/dev/null; then
  die "generated router still mentions af-*"
fi

before="$(tree_digest "$success_home")"$'\n'"$(tree_digest "$success_ws")"
if ! log="$(run_install "$success_home" "$success_ws" 2>&1)"; then
  printf '%s\n' "$log" >&2
  die "second install.sh run failed"
fi
after="$(tree_digest "$success_home")"$'\n'"$(tree_digest "$success_ws")"
[[ "$before" == "$after" ]] || die "second run changed files"
cmp -s "$tmp/commit-before" "$wrapper" || die "second run changed the plovi wrapper"
cmp -s "$tmp/push-before" "$push_skill" || die "second run changed the receipt-owned skill"

mkdir -p "$tmp/refuse-ws" "$tmp/refuse-home"
refuse_ws="$(cd "$tmp/refuse-ws" && pwd -P)"
refuse_home="$(cd "$tmp/refuse-home" && pwd -P)"
new_workspace "$refuse_ws"
add_source_skill "$refuse_ws" diagnose-ci
unrelated="$refuse_home/.claude/skills/diagnose-ci/SKILL.md"
mkdir -p "$(dirname "$unrelated")"
cat >"$unrelated" <<'EOF'
---
name: diagnose-ci
description: "Checks CI. The words Apaleo-only workflow: diagnose-ci. appear later."
---

unrelated
EOF
cp "$unrelated" "$tmp/unrelated-before"
set +e
log="$(run_install "$refuse_home" "$refuse_ws" 2>&1)"
status=$?
set -e
[[ "$status" -eq 2 ]] || die "expected exit 2, got ${status}: ${log}"
grep -F "refusing to replace unrelated file $unrelated" <<<"$log" >/dev/null || die "missing refusal: ${log}"
cmp -s "$tmp/unrelated-before" "$unrelated" || die "unrelated file changed"
[[ ! -L "$unrelated" ]] || die "unrelated file was replaced with a link"

if [[ -n "$receipt_before" ]]; then
  [[ "$(stat_id "$REAL_RECEIPT")" == "$receipt_before" ]] || die "real plovi receipt changed"
fi
if [[ -n "$commit_before" ]]; then
  [[ "$(stat_id "$REAL_COMMIT")" == "$commit_before" ]] || die "real commit skill changed"
fi

echo "install_test.sh passed"
