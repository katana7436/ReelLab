#!/bin/bash
# ReelLab for phone: keep this window open, then open the ReelLab app on your phone (same Wi-Fi).
# The first time, macOS may ask whether Python may accept incoming connections: allow it.
cd "$(dirname "$0")"
if [ ! -x ./.venv/bin/python ]; then echo "ReelLab is not installed yet - double-click INSTALL.command first."; read -n 1 -s -r -p "Press any key to close"; exit 1; fi
./.venv/bin/python companion.py "$@"
