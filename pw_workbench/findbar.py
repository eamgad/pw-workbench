"""A find bar that sits on top of a text pane, the way a browser's does.

Ctrl+F opens it for the pane that has focus, typing searches as you type, Enter
and Shift+Enter step through the matches, Esc closes it and puts the caret back
where it was. Matches are marked in the text itself, the current one in a
stronger colour, and the view scrolls to it.

It is written to survive a run that is still writing: the bar never takes the
keyboard away from itself when new text arrives, and the match it is on stays
the match it is on.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QTextEdit, QToolButton,
                               QWidget)

MATCH = QColor("#ffe58a")
CURRENT = QColor("#ffb340")


class _Field(QLineEdit):
    """The search field, which has to tell Enter from Shift+Enter."""

    next_wanted = Signal()
    previous_wanted = Signal()
    escape_wanted = Signal()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.ShiftModifier:
                self.previous_wanted.emit()
            else:
                self.next_wanted.emit()
            event.accept()
            return
        if key == Qt.Key_Escape:
            self.escape_wanted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class FindBar(QWidget):
    """One bar, attached to one text pane, hidden until Ctrl+F."""

    def __init__(self, editor, parent=None):
        super().__init__(parent or editor)
        self.editor = editor
        self.matches = []
        self.index = 0
        self.saved_cursor = None
        self.setObjectName("findbar")
        self.setStyleSheet(
            "#findbar { background:#f4f4f1; border:1px solid #b9b9b2; border-radius:4px; }"
            "QLabel { color:#444; }"
            "QLineEdit { background:#ffffff; border:1px solid #b9b9b2; border-radius:3px;"
            " padding:2px 4px; }"
            "QToolButton { border:none; padding:1px 5px; color:#333; }"
            "QToolButton:hover { background:#dcdcd6; border-radius:3px; }")

        row = QHBoxLayout(self)
        row.setContentsMargins(6, 3, 4, 3)
        row.setSpacing(4)
        self.field = _Field()
        self.field.setPlaceholderText("Find in this text")
        self.field.setMinimumWidth(170)
        self.field.setMaximumWidth(240)
        self.field.textEdited.connect(self._on_typed)
        self.field.next_wanted.connect(self.next_match)
        self.field.previous_wanted.connect(self.previous_match)
        self.field.escape_wanted.connect(self.close_find)
        self.counter = QLabel("")
        self.counter.setMinimumWidth(74)
        self.counter.setAlignment(Qt.AlignCenter)
        self.previous_btn = QToolButton()
        self.previous_btn.setText("\u2039")
        self.previous_btn.setToolTip("Previous match (Shift+Enter)")
        self.previous_btn.clicked.connect(self.previous_match)
        self.next_btn = QToolButton()
        self.next_btn.setText("\u203a")
        self.next_btn.setToolTip("Next match (Enter)")
        self.next_btn.clicked.connect(self.next_match)
        self.close_btn = QToolButton()
        self.close_btn.setText("\u00d7")
        self.close_btn.setToolTip("Close (Esc)")
        self.close_btn.clicked.connect(self.close_find)
        for widget in (self.field, self.counter, self.previous_btn, self.next_btn, self.close_btn):
            row.addWidget(widget)

        self.hide()
        self.editor.installEventFilter(self)
        self.editor.document().contentsChange.connect(self._on_contents_changed)

    # ---------- opening and closing ------------------------------------
    def open_find(self):
        if not self.isVisible():
            self.saved_cursor = QTextCursor(self.editor.textCursor())
        self._place()
        self.show()
        self.raise_()
        self.field.setFocus(Qt.ShortcutFocusReason)
        self.field.selectAll()
        self._search(keep_index=False)
        if self.field.text():
            self._apply()

    def refocus(self):
        self.field.setFocus(Qt.ShortcutFocusReason)
        self.field.selectAll()

    def close_find(self):
        if not self.isVisible():
            return
        self.hide()
        self.editor.setExtraSelections([])
        self.matches = []
        self.index = 0
        self.counter.setText("")
        self.field.clear()
        if self.saved_cursor is not None:
            self.editor.setTextCursor(self.saved_cursor)
        self.editor.setFocus(Qt.OtherFocusReason)

    def is_searching(self):
        return self.isVisible() and bool(self.field.text()) and bool(self.matches)

    # ---------- searching ----------------------------------------------
    def _on_typed(self, _text):
        self._search(keep_index=False)
        self._apply()

    def _on_contents_changed(self, *_args):
        """New text arrived. Keep the match we are on; do not take the focus."""
        if not self.isVisible() or not self.field.text():
            return
        self._search(keep_index=True)
        self._apply()

    def _search(self, keep_index):
        text = self.field.text()
        previous = self.index
        self.matches = []
        if text:
            doc = self.editor.document()
            cursor = doc.find(text, 0, QTextDocument.FindFlags())
            while not cursor.isNull() and len(self.matches) < 20000:
                self.matches.append(cursor)
                cursor = doc.find(text, cursor, QTextDocument.FindFlags())
        if not self.matches:
            self.index = 0
        elif keep_index:
            self.index = min(previous, len(self.matches) - 1)
        else:
            # start from the caret: the first match at or after where it was
            start = self.saved_cursor.position() if self.saved_cursor is not None else 0
            self.index = 0
            for i, match in enumerate(self.matches):
                if match.selectionStart() >= start:
                    self.index = i
                    break
        self._update_counter()

    def _update_counter(self):
        if not self.field.text():
            self.counter.setText("")
        elif not self.matches:
            self.counter.setText("no matches")
        else:
            self.counter.setText("%d of %d" % (self.index + 1, len(self.matches)))

    def _apply(self):
        if not self.matches:
            self.editor.setExtraSelections([])
            return
        selections = []
        for i, match in enumerate(self.matches):
            fmt = QTextCharFormat()
            fmt.setBackground(CURRENT if i == self.index else MATCH)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = match
            selection.format = fmt
            selections.append(selection)
        self.editor.setExtraSelections(selections)
        # put the caret on the current match: that is what scrolls it into view
        self.editor.setTextCursor(self.matches[self.index])

    def next_match(self):
        if not self.matches:
            return
        self.index = (self.index + 1) % len(self.matches)
        self._update_counter()
        self._apply()

    def previous_match(self):
        if not self.matches:
            return
        self.index = (self.index - 1) % len(self.matches)
        self._update_counter()
        self._apply()

    # ---------- where it sits ------------------------------------------
    def _place(self):
        self.adjustSize()
        width = max(self.sizeHint().width(), 330)
        self.resize(width, self.sizeHint().height())
        margin = 14
        x = max(4, self.editor.viewport().width() - self.width() - margin)
        self.move(x, 6)

    def eventFilter(self, obj, event):
        if obj is self.editor and event.type() == QEvent.Resize and self.isVisible():
            self._place()
        return super().eventFilter(obj, event)
