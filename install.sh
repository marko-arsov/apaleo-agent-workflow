#!/usr/bin/env bash
# Link this checkout into an Apaleo workspace and register the host commands.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: install.sh <workspace>

Link this checkout into a workspace parent that already contains apaleo/ and
development/. Registers the Cursor and Claude Code commands. Safe to re-run.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi
if [[ $# -ne 1 ]]; then
  usage >&2
  exit 2
fi

WORKFLOW_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
WORKSPACE="$(cd "$1" && pwd -P)"

if [[ ! -d "$WORKSPACE/apaleo" || ! -d "$WORKSPACE/development" ]]; then
  echo "workspace must contain apaleo/ and development/: $WORKSPACE" >&2
  exit 2
fi

LINKED=()

plovi_managed() {
  local dest="$1"
  local dir receipt
  dir="$(dirname "$dest")"
  if [[ -f "$dir/scripts/dispatch.py" ]]; then
    return 0
  fi
  if [[ -f "$dest" ]] && grep -q -F -e "In plovi projects:" -e "kept by plovi" "$dest"; then
    return 0
  fi
  receipt="${XDG_DATA_HOME:-$HOME/.local/share}/plovi/receipt.json"
  if [[ -f "$receipt" ]] && python3 -c '
import json
import sys

receipt, dest = sys.argv[1:]
with open(receipt, encoding="utf-8") as handle:
    files = json.load(handle).get("files", {})
raise SystemExit(0 if isinstance(files, dict) and dest in files else 1)
' "$receipt" "$dest"; then
    return 0
  fi
  return 1
}

skill_description_owned() {
  local dest="$1" name="$2"
  local prefix="description: \"Apaleo-only workflow: ${name}."
  awk -v prefix="$prefix" '
    $0 == "---" { fences += 1; next }
    fences == 1 && index($0, prefix) == 1 { found = 1 }
    END { exit found ? 0 : 1 }
  ' "$dest"
}

replace_owned() {
  local src="$1" dest="$2" marker="$3" skill_name="${4:-}"
  local owned=0
  mkdir -p "$(dirname "$dest")"
  if [[ -L "$dest" ]]; then
    if [[ "$(readlink "$dest")" == "$src" ]]; then
      LINKED+=("$dest")
      return 0
    fi
    echo "refusing to replace link $dest -> $(readlink "$dest")" >&2
    exit 2
  fi
  if [[ -e "$dest" ]]; then
    if [[ -n "$skill_name" ]]; then
      if skill_description_owned "$dest" "$skill_name"; then
        owned=1
      fi
    elif grep -q -F -- "$marker" "$dest"; then
      owned=1
    fi
    if [[ "$owned" -eq 0 ]]; then
      echo "refusing to replace unrelated file $dest" >&2
      exit 2
    fi
    rm "$dest"
  fi
  ln -s "$src" "$dest"
  LINKED+=("$dest")
}

ensure_router() {
  local name="$1" router="$2"
  [[ -f "$router" ]] && return 0
  mkdir -p "$(dirname "$router")"
  cat >"$router" <<EOF
---
name: ${name}
description: "Apaleo-only workflow: ${name}. Resolve the Apaleo workspace and follow its canonical procedure."
---

# ${name} (Apaleo)

Read \`~/.claude/skills/references/resolve-pipeline-root.md\` and resolve the current workspace.
This entry point applies only inside the Apaleo workspace. If resolution fails, stop.

Read \`\$ROOT/AGENTS.md\`, then fully follow \`\$ROOT/.claude/skills/${name}/SKILL.md\`.
The canonical Apaleo procedure owns all behaviour, arguments, and checks.
EOF
}

if [[ "$WORKFLOW_HOME" != "$WORKSPACE" ]]; then
  echo "Run install.sh from the workspace checkout: $WORKFLOW_HOME" >&2
  echo "Clone or check out this repository as the workspace parent, then run ./install.sh ." >&2
  exit 2
fi

while IFS= read -r skill_file; do
  name="$(basename "$(dirname "$skill_file")")"
  [[ "$name" == "add-convention" ]] && continue
  router="$WORKFLOW_HOME/host/routers/${name}.md"
  dest="$HOME/.claude/skills/${name}/SKILL.md"
  ensure_router "$name" "$router"
  if plovi_managed "$dest"; then
    echo "skip ${name}: managed by plovi (it runs the Apaleo router outside plovi projects)"
    continue
  fi
  replace_owned "$router" "$dest" "Apaleo-only workflow" "$name"
done < <(find "$WORKFLOW_HOME/.claude/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | sort)

replace_owned \
  "$WORKFLOW_HOME/host/resolve-pipeline-root.md" \
  "$HOME/.claude/skills/references/resolve-pipeline-root.md" \
  "Apaleo"
replace_owned \
  "$WORKFLOW_HOME/host/resolve-pipeline-root.sh" \
  "$HOME/.claude/skills/references/resolve-pipeline-root.sh" \
  "Apaleo"

mkdir -p "$HOME/.cursor/agents"
for agent in "$WORKFLOW_HOME"/.cursor/agents/*.md; do
  replace_owned "$agent" "$HOME/.cursor/agents/$(basename "$agent")" ".claude/skills"
done

MANIFEST="$WORKSPACE/.workflow-install.json"
python3 - "$MANIFEST" "$WORKFLOW_HOME" "$WORKSPACE" "${LINKED[@]}" <<'PY'
import json
import sys
from pathlib import Path

manifest, home, workspace, *links = sys.argv[1:]
Path(manifest).write_text(
    json.dumps(
        {
            "workflow_home": home,
            "workspace": workspace,
            "links": links,
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
PY

echo "Installed $WORKFLOW_HOME into $WORKSPACE"
