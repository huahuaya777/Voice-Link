#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ "${1:-}" == --gui ]]; then
    shift
    exec /usr/bin/python3 ubuntu_gui.py "$@"
fi
exec python3 voicelink-ubuntu.py "$@"
