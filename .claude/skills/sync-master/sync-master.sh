#!/usr/bin/env bash
# Old name, kept as an alias. Use sync-with-base.sh.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../sync-with-base/sync-with-base.sh" "$@"
