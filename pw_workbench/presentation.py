"""The deck that ships with the program, and the one way to open it.

The .pptx is a data file in `pw_workbench/assets`, so it is inside the one-file
exe as well as in a copy run from source. The exe is the reason this module is
not a one-line call to the desktop: a PyInstaller one-file build unpacks its data
into a temporary folder and deletes that folder when the program exits, so a
viewer started on the file in there can lose it halfway through opening it. The
deck is therefore copied to a folder that outlives the window first, and the copy
is what gets opened.

Nothing here imports Qt, so it can be tested without a display.
"""
from __future__ import annotations
import os
import shutil
import subprocess
import sys

# The version in the name is the version of the deck, not of the program: the
# slides say 0.3.7 on the cover, and a later build carries the same file until
# the deck itself is replaced.
DECK_NAME = "PW-Workbench-0.3.7.pptx"


def source_path():
    """The deck as it sits beside the code: in the checkout, or unpacked from the exe."""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "assets", DECK_NAME)
    return path if os.path.isfile(path) else None


def staged_dir():
    """Where the copy lives: the user's own data folder, or the system temporary one."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "pw-workbench")


def stage(folder=None):
    """Copy the deck out of the program and return the copy's path.

    It is copied again on every call, which costs 69 kB and removes the whole
    class of "the staged copy is the previous deck" bugs.
    """
    src = source_path()
    if src is None:
        raise FileNotFoundError("the slides are not in this copy of the program (%s)"
                                % DECK_NAME)
    dest_dir = folder or staged_dir()
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, DECK_NAME)
    part = dest + ".part"
    shutil.copyfile(src, part)
    os.replace(part, dest)
    return dest


def launcher(path):
    """The command that hands a file to whatever the desktop opens it with."""
    if sys.platform.startswith("win"):
        return None                     # os.startfile is the shell's own "open"
    if sys.platform == "darwin":
        return ["open", path]
    return ["xdg-open", path]


def open_deck(folder=None):
    """Stage the deck and open it. Returns (path, error), error None when it went out."""
    try:
        path = stage(folder)
    except OSError as exc:
        return None, str(exc)
    command = launcher(path)
    try:
        if command is None:
            os.startfile(path)          # noqa: S606 - the shell's own association
        else:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return path, "no program on this machine would open a .pptx (%s)" % exc
    return path, None
