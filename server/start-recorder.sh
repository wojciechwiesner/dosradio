#!/usr/bin/env bash
# Start the standalone Lyria recorder (parallel sessions) with secrets from .env. Used by PM2 on borg.tools.
set -euo pipefail
cd "$(dirname "$0")"
set -a
. ./.env
set +a
exec .venv/bin/python -m app.recorder_main
