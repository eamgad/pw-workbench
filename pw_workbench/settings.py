"""What the app remembers: where the programs are, and how it runs them.

Written to ~/.config/pw-workbench/settings.json. The paths are explicit and
visible on purpose: PATH order is not something a user should have to audit to
find out which pw.x ran.
"""
from __future__ import annotations
import json, os

def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "pw-workbench")

def path():
    return os.path.join(config_dir(), "settings.json")

DEFAULTS = {
    "pw": "", "bands": "", "dos": "", "projwfc": "", "mpirun": "",
    "wrapper": "",                  # e.g. "wsl.exe -d Ubuntu --" on Windows
    "np": 0,                       # 0 = min(14, cores)
    "pseudo_dir": "",
    "run_root": os.path.join(os.path.expanduser("~"), "pw-workbench", "runs"),
    "view_background": "#ffffff",   # the colour behind the crystal in the View tab
}

def load():
    s = dict(DEFAULTS)
    try:
        with open(path(), encoding="utf-8") as fh:
            s.update({k: v for k, v in json.load(fh).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return s

def save(s):
    os.makedirs(config_dir(), exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({k: s.get(k, "") for k in DEFAULTS}, fh, indent=2)
    os.replace(tmp, path())
