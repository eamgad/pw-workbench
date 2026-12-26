"""The find bar: counting, stepping, wrapping, and closing.

Needs Qt, so it skips where PySide6 is not installed (the parser job in CI).
The streaming behaviour is the same code path: the bar re-searches when the
document changes, which is what this test does by appending text.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    from pw_workbench.findbar import FindBar
except Exception as exc:                                    # noqa: BLE001
    print("skipped: PySide6 is not available here (%s)" % exc)
    sys.exit(0)

TEXT = ("     convergence has been achieved in   9 iterations\n"
        "     total energy = -22.80493136 Ry\n"
        "     convergence has been achieved in  10 iterations\n"
        "     JOB DONE.\n"
        "     convergence has been achieved in  11 iterations\n")


def main():
    app = QApplication.instance() or QApplication([])      # noqa: F841
    editor = QPlainTextEdit()
    editor.setPlainText(TEXT)
    editor.show()
    bar = FindBar(editor)

    bar.open_find()
    assert bar.isVisible()
    bar.field.setText("convergence")
    bar._on_typed("convergence")
    assert len(bar.matches) == 3, len(bar.matches)
    assert bar.counter.text() == "1 of 3", bar.counter.text()

    bar.next_match()
    assert bar.counter.text() == "2 of 3", bar.counter.text()
    bar.previous_match()
    assert bar.counter.text() == "1 of 3", bar.counter.text()
    bar.previous_match()                                   # wraps backwards
    assert bar.counter.text() == "3 of 3", bar.counter.text()
    bar.next_match()                                       # and forwards
    assert bar.counter.text() == "1 of 3", bar.counter.text()

    # the current match is a stronger colour than the rest
    colours = [s.format.background().color().name() for s in editor.extraSelections()]
    assert len(colours) == 3, colours
    assert colours.count(colours[0]) == 1 and len(set(colours)) == 2, colours

    # a word that is not there
    bar.field.setText("zebra")
    bar._on_typed("zebra")
    assert bar.matches == [] and bar.counter.text() == "no matches", bar.counter.text()
    assert editor.extraSelections() == []

    # text arriving, as a run streams in: the match we are on must not move
    bar.field.setText("convergence")
    bar._on_typed("convergence")
    bar.next_match()
    held = bar.matches[bar.index].selectionStart()
    editor.appendPlainText("     convergence has been achieved in  12 iterations")
    bar._on_contents_changed()
    assert bar.counter.text() == "2 of 4", bar.counter.text()
    assert bar.matches[bar.index].selectionStart() == held, (bar.matches[bar.index].selectionStart(), held)

    # case is not in the way
    bar.field.setText("JOB done")
    bar._on_typed("JOB done")
    assert bar.counter.text() == "1 of 1", bar.counter.text()

    # Esc closes it, clears the marks, and puts the caret back
    editor.setFocus()
    bar.open_find()
    bar.close_find()
    assert not bar.isVisible()
    assert editor.extraSelections() == []
    assert bar.field.text() == ""

    print("find bar ok: counting, stepping, wrapping, no-match, streaming, close")


main()
