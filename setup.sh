#!/bin/sh
# One-time setup: a private Python environment for PW Workbench, so nothing is
# installed into the system Python (Ubuntu 24.04 refuses that, by design).
set -e
here=$(cd "$(dirname "$0")" && pwd)
venv="${PWWB_VENV:-$HOME/.local/share/pw-workbench/venv}"

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "PW Workbench needs Python 3.9 or newer; this python3 is $(python3 -V 2>&1)." >&2
    exit 1
fi

if [ ! -x "$venv/bin/python" ]; then
    echo "Making a private environment in $venv"
    if ! python3 -m venv "$venv"; then
        echo "Could not make it. On Ubuntu:  sudo apt install python3-venv" >&2
        exit 1
    fi
fi

"$venv/bin/python" -m pip install --quiet --upgrade pip >/dev/null 2>&1 || true
echo "Installing Qt (PySide6) and matplotlib into the private environment…"
"$venv/bin/python" -m pip install --quiet PySide6 matplotlib

echo
echo "Done. Start the app with:"
echo "    $here/pw-workbench"
