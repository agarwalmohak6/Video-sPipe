#!/usr/bin/env bash
# For an existing unbranded review or preview. New V4 assemblies include both marks.
set -euo pipefail
exec python3 "$(dirname "$0")/branding.py" "$@"
