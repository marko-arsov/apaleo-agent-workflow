#!/usr/bin/env bash
# Start one new build of a feature branch's Jenkins job.
# Exit 0 when a build started or one is already running. Exit 2 to ask.
set -euo pipefail

normalize_job_url() {
  local url="${1%%\?*}"
  url="${url%/}"
  url="${url%/display/redirect}"
  url="${url%/}"
  if [[ "${url##*/}" =~ ^[0-9]+$ ]]; then
    url="${url%/*}"
  fi
  printf '%s\n' "$url"
}

if [[ "${1:-}" == "--normalize" ]]; then
  [[ $# -eq 2 ]] || { echo "ASK: usage: rerun-jenkins.sh --normalize <url>" >&2; exit 2; }
  normalize_job_url "$2"
  exit 0
fi

[[ $# -eq 2 ]] || { echo "ASK: usage: rerun-jenkins.sh <branch> <job-or-build-url>" >&2; exit 2; }
BRANCH="$1"
JOB="$(normalize_job_url "$2")"

load_jenkins_env() {
  set -a
  if [[ -f "$HOME/.config/jenkins.env" ]]; then
    # shellcheck disable=SC1091
    source "$HOME/.config/jenkins.env"
  fi
  set +a
  if [[ -n "${JENKINS_URL:-}" && -n "${JENKINS_USER:-}" && -n "${JENKINS_TOKEN:-}" ]]; then
    return 0
  fi
  if [[ ! -f "$HOME/.zshrc" ]]; then
    return 0
  fi
  eval "$(zsh -c 'set -a; [[ -f "$HOME/.config/jenkins.env" ]] && source "$HOME/.config/jenkins.env"; source "$HOME/.zshrc" >/dev/null 2>&1; printf "export JENKINS_URL=%q\nexport JENKINS_USER=%q\nexport JENKINS_TOKEN=%q\n" "${JENKINS_URL:-}" "${JENKINS_USER:-}" "${JENKINS_TOKEN:-}"')"
}

load_jenkins_env
if [[ -z "${JENKINS_URL:-}" || -z "${JENKINS_USER:-}" || -z "${JENKINS_TOKEN:-}" ]]; then
  echo "ASK: set JENKINS_URL, JENKINS_USER, and JENKINS_TOKEN"
  exit 2
fi

python3 - "$JENKINS_URL" "$JOB" "$BRANCH" <<'PY'
import sys
from urllib.parse import unquote, urlparse

def ask(message):
    print(message, file=sys.stderr)
    raise SystemExit(2)

base, job, branch = sys.argv[1:]
base_host = urlparse(base).netloc
job_host = urlparse(job).netloc
decoded = unquote(unquote(urlparse(job).path))
if not base_host or job_host != base_host:
    ask("ASK: Jenkins job URL is not on JENKINS_URL")
if "/job/" not in urlparse(job).path or branch not in decoded:
    ask("ASK: Jenkins job URL does not contain the branch")
PY

auth=(-u "$JENKINS_USER:$JENKINS_TOKEN" -k)
meta="$(mktemp)"
trap 'rm -f "$meta"' EXIT
curl -sS "${auth[@]}" -G "$JOB/api/json" \
  --data-urlencode "tree=fullDisplayName,buildable,inQueue,lastBuild[number,building,result,url]" \
  -o "$meta"

python3 - "$meta" "$BRANCH" <<'PY'
import json, sys
path, branch = sys.argv[1:]

def ask(message):
    print(message, file=sys.stderr)
    raise SystemExit(2)

try:
    data = json.load(open(path))
except json.JSONDecodeError:
    ask("ASK: Jenkins job metadata was not JSON")
name = data.get("fullDisplayName") or ""
if branch not in name:
    ask(f"ASK: Jenkins job {name!r} is not {branch}")
if not data.get("buildable", False):
    ask("ASK: Jenkins job is not buildable")
print(f"display={name}")
PY
read_state() {
  python3 - "$meta" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
last = data.get("lastBuild") or {}
url = last.get("url") or "-"
print(f"{int(bool(data.get('inQueue')))} {int(bool(last.get('building')))} {last.get('number') or 0} {url}")
PY
}
# shellcheck disable=SC2046
set -- $(read_state)
in_queue="$1"
building="$2"
previous="$3"
previous_url="$4"

if [[ "$in_queue" == "1" || "$building" == "1" ]]; then
  echo "status: already-running"
  echo "build: $previous"
  echo "url: $previous_url"
  exit 0
fi

cookie="$(mktemp)"
crumb_json="$(mktemp)"
trap 'rm -f "$meta" "$cookie" "$crumb_json"' EXIT
curl -sS "${auth[@]}" -c "$cookie" "${JENKINS_URL%/}/crumbIssuer/api/json" -o "$crumb_json" || true
post=(curl -sS -o /dev/null -w "%{http_code}" "${auth[@]}" -X POST)
if python3 - "$crumb_json" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1]))
except json.JSONDecodeError:
    sys.exit(1)
sys.exit(0 if data.get("crumb") and data.get("crumbRequestField") else 1)
PY
then
  field="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["crumbRequestField"])' "$crumb_json")"
  crumb="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["crumb"])' "$crumb_json")"
  post+=(-H "$field: $crumb" -b "$cookie")
fi
code="$("${post[@]}" "$JOB/build")"
if [[ "$code" != "200" && "$code" != "201" && "$code" != "302" ]]; then
  echo "ASK: Jenkins build POST returned HTTP $code"
  exit 2
fi

attempt=0
while [[ "$attempt" -lt 4 ]]; do
  sleep 2
  curl -sS "${auth[@]}" -G "$JOB/api/json" \
    --data-urlencode "tree=inQueue,lastBuild[number,building,result,url]" \
    -o "$meta"
  # shellcheck disable=SC2046
  set -- $(read_state)
  if [[ "$1" == "1" || "$3" -gt "$previous" ]]; then
    break
  fi
  attempt=$((attempt + 1))
done
echo "status: started"
echo "build: $3"
echo "url: $4"
echo "queued: $1"
echo "building: $2"
echo "previous: $previous"
