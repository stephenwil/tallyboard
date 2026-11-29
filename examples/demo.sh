#!/usr/bin/env bash
# Try Tallyboard in one command: a throwaway board with a simulated
# two-machine render job. Python 3 stdlib only; nothing outside a temp dir.
#   ./examples/demo.sh [--host 0.0.0.0] [--port N] [--speed 2] [--exit-after 30]
exec python3 "$(dirname "$0")/demo.py" "$@"
