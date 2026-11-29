#!/bin/bash
# Double-click: downloads the reference reels in reference/<project>/links.txt and analyses their style.
# No links yet? It asks you for one.
cd "$(dirname "$0")"
if [ ! -x ./.venv/bin/python ]; then echo "ReelLab is not installed yet - double-click INSTALL.command first."; read -n 1 -s -r -p "Press any key to close"; exit 1; fi
./.venv/bin/python fetch_refs.py "$@"
echo; read -n 1 -s -r -p "Press any key to close"
