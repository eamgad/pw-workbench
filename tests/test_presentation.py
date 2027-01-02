"""The Presentation button, and the deck it opens.

The deck is a data file in pw_workbench/assets, so the one-file exe carries it
and the button works on a machine that has never seen the repository. The button
opens a copy staged outside the program, because a PyInstaller one-file build
deletes the folder it unpacked into as soon as the window closes.

Qt is needed for the second half, so it skips where PySide6 is absent.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pw_workbench import presentation                          # noqa: E402

SLIDES = 10


def check_the_deck_is_in_the_package():
    src = presentation.source_path()
    assert src, "the deck is not in pw_workbench/assets"
    assert os.path.getsize(src) > 20000, "the deck is only %d bytes" % os.path.getsize(src)
    with zipfile.ZipFile(src) as deck:
        assert "ppt/presentation.xml" in deck.namelist(), "that file is not a .pptx"
        manifest = deck.read("ppt/presentation.xml").decode("utf-8", "replace")
        notes = [n for n in deck.namelist() if n.startswith("ppt/notesSlides/notesSlide")]
    count = manifest.count("<p:sldId ")
    assert count == SLIDES, "the deck has %d slides, not %d" % (count, SLIDES)
    assert notes, "the deck carries no speaker notes"
    print("deck: %s, %d slides, %d notes pages" % (os.path.basename(src), count, len(notes)))
    return src


def check_staging(src):
    folder = tempfile.mkdtemp(prefix="pw-deck-")
    try:
        staged = presentation.stage(folder)
        assert os.path.dirname(staged) == folder, "staged outside the folder it was given"
        assert open(staged, "rb").read() == open(src, "rb").read(), "the copy is not the deck"
        print("staged: %s, byte for byte the deck in the package" % os.path.basename(staged))

        # a stale copy from an older build must not be what opens
        with open(staged, "wb") as fh:
            fh.write(b"an older deck")
        again = presentation.stage(folder)
        assert open(again, "rb").read() == open(src, "rb").read(), "the stale copy was kept"
        print("a stale copy is replaced on the next click")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check_the_desktop_gets_it(src):
    """open_deck hands the staged file to the platform's own opener."""
    folder = tempfile.mkdtemp(prefix="pw-deck-")
    fake = tempfile.mkdtemp(prefix="pw-opener-")
    log = os.path.join(fake, "opened.txt")
    try:
        name = "xdg-open" if not sys.platform.startswith(("win", "darwin")) else "open"
        opener = os.path.join(fake, name)
        with open(opener, "w") as fh:
            fh.write('#!/bin/sh\nprintf "%s\\n" "$1" > "%s"\n' % ("%s", log))
        os.chmod(opener, 0o755)
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = fake + os.pathsep + old_path
        try:
            path, error = presentation.open_deck(folder)
        finally:
            os.environ["PATH"] = old_path
        assert error is None, "open_deck reported %r" % error
        assert path and os.path.isfile(path), "no staged file was left to open"
        for _ in range(50):
            if os.path.exists(log):
                break
            time.sleep(0.05)
        assert os.path.exists(log), "the desktop opener was never called"
        handed = open(log).read().strip()
        assert handed == path, "the opener got %r, not the staged deck" % handed
        assert open(handed, "rb").read() == open(src, "rb").read(), "the opener got another file"
        print("the desktop opener was handed the staged deck: %s" % os.path.basename(handed))

        # nothing to open with must come back as an error, not an exception
        empty = tempfile.mkdtemp(prefix="pw-noopener-")
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = empty
        try:
            path, error = presentation.open_deck(folder)
        finally:
            os.environ["PATH"] = old_path
            shutil.rmtree(empty, ignore_errors=True)
        if sys.platform.startswith(("win", "darwin")):
            print("no-opener case: skipped on this platform, the shell always has one")
        else:
            assert error, "a machine with no opener reported success"
            print("with no opener on the machine the button says so instead of failing silently")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        shutil.rmtree(fake, ignore_errors=True)


def check_the_button():
    try:
        from PySide6.QtWidgets import QApplication, QPushButton
    except Exception as exc:                                   # noqa: BLE001
        print("skipped the window checks: Qt is not available here (%s)" % exc)
        return
    from pw_workbench import app_qt

    app = QApplication.instance() or QApplication([])
    win = app_qt.MainWindow()
    win.resize(win.minimumWidth(), win.minimumHeight())
    win.show()
    app.processEvents()

    buttons = {b.text(): b for b in win.findChildren(QPushButton)}
    assert "Presentation" in buttons, "there is no Presentation button in the window"
    assert "About" in buttons, "the About button has gone"
    slides, about = buttons["Presentation"], buttons["About"]
    assert slides.geometry().right() <= about.geometry().left(), \
        "the Presentation button is not beside About"

    header = slides.parentWidget()
    width = header.width()
    for button in (slides, about):
        assert button.isVisible(), "the %r button is hidden" % button.text()
        assert button.geometry().right() <= width, \
            "%r runs off the header at the minimum width (%d px)" % (button.text(), width)
    assert slides.geometry().top() >= 0 and slides.geometry().bottom() <= header.height(), \
        "the Presentation button is clipped vertically"
    print("at the minimum width (%d px) Presentation sits beside About, both inside the header"
          % width)

    opened = {}
    real = app_qt.presentation.open_deck
    app_qt.presentation.open_deck = lambda folder=None: (opened.setdefault("called", True),
                                                         None)
    try:
        slides.click()
        app.processEvents()
    finally:
        app_qt.presentation.open_deck = real
    assert opened.get("called"), "clicking Presentation did not open the deck"
    print("clicking it opens the deck")
    win.close()


def main():
    src = check_the_deck_is_in_the_package()
    check_staging(src)
    check_the_desktop_gets_it(src)
    check_the_button()
    print("presentation checks passed")


if __name__ == "__main__":
    main()
