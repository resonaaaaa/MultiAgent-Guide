#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -m internal.coordinator \
  --host "${COORDINATOR_HOST:-192.168.56.10}" \
  --port "${COORDINATOR_PORT:-9000}" "$@"
