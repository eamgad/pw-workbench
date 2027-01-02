"""The window: one form on the left, the run on the right. Qt 6 through PySide6."""
from __future__ import annotations
import os
import platform
import re
import sys
import time

from PySide6.QtCore import Qt, QTimer, qVersion
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeySequence, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLineEdit, QPushButton, QComboBox, QSpinBox, QLabel, QTabWidget,
    QPlainTextEdit, QFileDialog, QMessageBox, QSplitter, QScrollArea, QToolButton,
    QFrame, QSizePolicy, QDialog, QDialogButtonBox, QProgressBar, QCheckBox,
    QColorDialog, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from . import __version__, detect, estimate as est, jobs, kpath, parse, plot_qt, presentation, report, settings, summary
from . import reopen
from . import cif as cifmod
from .viewer import BACKGROUNDS, CrystalView
from .findbar import FindBar
from .example import SI_EXAMPLE, upf_cutoffs, _inverse
from .runner import Run, new_run_dir
from .reduce import primitive_cell
from . import reduce as reduceops
from . import edit as editops
from .structure import (VALENCE, read_xyz, bravais, cell_volume, default_k_grid,
                        params_from_cell, species)

TAB_INPUT, TAB_VIEW, TAB_OUTPUT, TAB_SUMMARY, TAB_PLOT = range(5)

JOB_ORDER = [(key, jobs.JOBS[key]["label"]) for key in jobs.ORDER]

def cutoff_ratio(kinds):
    """ecutrho / ecutwfc for the pseudopotential types in play."""
    if any(k == "PAW" for k in kinds):
        return 12.0
    if any(k == "US" for k in kinds):
        return 8.0
    return 4.0


def cutoff_kind(kinds):
    for kind, name in (("PAW", "PAW"), ("US", "ultrasoft"), ("NC", "norm-conserving")):
        if kind in kinds:
            return name
    return "unknown"


def mono_font(size=9):
    f = QFont("Monospace")
    f.setStyleHint(QFont.Monospace)
    f.setPointSize(size)
    return f


class SupercellDialog(QDialog):
    """How many times to repeat the cell, and what that does to the numbers."""

    def __init__(self, structure, parent=None):
        super().__init__(parent)
        self.structure = structure
        self.setWindowTitle("Make a supercell")
        self.setMinimumWidth(460)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(10)

        title = QLabel("The same crystal, repeated")
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)
        outer.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.spins = []
        for i in range(3):
            spin = QSpinBox()
            spin.setRange(1, 8)
            spin.setValue(2 if i == 0 else 1)
            spin.valueChanged.connect(self._update)
            self.spins.append(spin)
            row.addWidget(spin)
            if i < 2:
                row.addWidget(QLabel("×"))
        row.addStretch(1)
        outer.addLayout(row)

        self.summary = QLabel("")
        self.summary.setFont(mono_font(9))
        outer.addWidget(self.summary)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:#555;")
        outer.addWidget(self.note)

        buttons = QDialogButtonBox()
        make = buttons.addButton("Make the supercell", QDialogButtonBox.AcceptRole)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        make.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self._update()

    def repeats(self):
        return [spin.value() for spin in self.spins]

    def _update(self):
        n = self.repeats()
        new = editops.supercell(self.structure, n)
        grid = default_k_grid(new)
        old_grid = default_k_grid(self.structure)
        before = len(self.structure["atoms"])
        after = len(new["atoms"])
        volume_before = cell_volume(self.structure["cell"])
        volume_after = cell_volume(new["cell"])
        self.summary.setText("atoms    %d  →  %d\nvolume   %.2f  →  %.2f Å³\nk-grid   %s  →  %s"
                             % (before, after, volume_before, volume_after,
                                " ".join(str(v) for v in old_grid),
                                " ".join(str(v) for v in grid)))
        self.note.setText("One substituted atom would be %.1f %% of this cell."
                          % (100.0 / after))


class SubstituteDialog(QDialog):
    """One atom of another element, and what that does to the electron count."""

    def __init__(self, structure, parent=None):
        super().__init__(parent)
        self.structure = structure
        self.setWindowTitle("Substitute an atom")
        self.setMinimumWidth(520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(10)

        title = QLabel("Another element on one site")
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)
        outer.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.atom_combo = QComboBox()
        for i, (sym, x, y, z) in enumerate(structure["atoms"]):
            self.atom_combo.addItem("#%-3d %-2s  (%.3f, %.3f, %.3f)" % (i + 1, sym, x, y, z), i)
        self.atom_combo.currentIndexChanged.connect(self._update)
        form.addRow("atom", self.atom_combo)
        self.element_combo = QComboBox()
        self.element_combo.setEditable(True)
        for sym in sorted(VALENCE):
            self.element_combo.addItem(sym)
        self.element_combo.setCurrentText("P")
        self.element_combo.currentTextChanged.connect(self._update)
        form.addRow("replace with", self.element_combo)
        outer.addLayout(form)

        self.cell_label = QLabel("")
        self.cell_label.setFont(mono_font(9))
        outer.addWidget(self.cell_label)

        self.keep_check = QCheckBox("keep the cell's electron count at the host's (charged cell)")
        self.keep_check.setChecked(True)
        self.keep_check.toggled.connect(self._update)
        outer.addWidget(self.keep_check)

        self.charge_label = QLabel("")
        self.charge_label.setWordWrap(True)
        outer.addWidget(self.charge_label)

        warning = QLabel(editops.FORMATION_WARNING.capitalize() + ".")
        warning.setWordWrap(True)
        warning.setStyleSheet("color:#555;")
        outer.addWidget(warning)

        buttons = QDialogButtonBox()
        swap = buttons.addButton("Substitute", QDialogButtonBox.AcceptRole)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        swap.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self._update()

    def choice(self):
        index = self.atom_combo.currentData()
        return int(index), self.element_combo.currentText().strip()

    def keep_host_electrons(self):
        return self.keep_check.isChecked()

    def _update(self):
        index = self.atom_combo.currentData()
        if index is None:
            return
        before = self.structure["atoms"][index][0]
        after = self.element_combo.currentText().strip()
        grid = default_k_grid(self.structure)
        self.cell_label.setText("%d atoms · k-grid %s · the cell and the site do not move"
                                % (len(self.structure["atoms"]),
                                   " ".join(str(v) for v in grid)))
        if not after:
            self.charge_label.setText("")
            return
        charge, line = editops.charge_for_substitution(before, after, self.keep_check.isChecked())
        self.charge_label.setText(line)


class ReduceDialog(QDialog):
    """What the reduction found, laid out so it can be checked rather than trusted."""

    def __init__(self, before, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Reduce to the primitive cell")
        self.setMinimumWidth(470)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(10)

        title = QLabel("The same crystal, in its primitive cell")
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title.setFont(title_font)
        outer.addWidget(title)

        rows = QFormLayout()
        rows.setLabelAlignment(Qt.AlignRight)
        atoms = QLabel("%d  →  %d" % (result["atoms_before"], result["atoms_after"]))
        volume = QLabel("%.2f  →  %.2f Å³   (÷%d)"
                        % (result["volume_before"], result["volume_after"], result["order"]))
        tolerance = QLabel("%g in fractional coordinates" % result["tolerance"])
        for label in (atoms, volume, tolerance):
            label.setFont(mono_font(9))
        rows.addRow("atoms", atoms)
        rows.addRow("volume", volume)
        rows.addRow("tolerance", tolerance)
        outer.addLayout(rows)

        caption = QLabel("The old cell vectors are whole-number combinations of the new ones, "
                         "old = M · new. The determinant is the number of old cells in one new one:")
        caption.setWordWrap(True)
        outer.addWidget(caption)
        matrix = QLabel("\n".join("   ".join("%3d" % v for v in row) for row in result["matrix"]))
        matrix.setFont(mono_font(10))
        matrix.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(matrix)

        cell = QLabel("the new cell, in Å:\n" + "\n".join(
            "   ".join("%9.6f" % v for v in row) for row in result["structure"]["cell"]))
        cell.setFont(mono_font(9))
        cell.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(cell)

        buttons = QDialogButtonBox()
        use = buttons.addButton("Use the primitive cell", QDialogButtonBox.AcceptRole)
        buttons.addButton("Keep the original cell", QDialogButtonBox.RejectRole)
        use.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)



class RunPicker(QDialog):
    """The run folders under runs/, newest first, with how each one ended."""

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Open a previous run")
        self.resize(760, 460)
        self.root = root
        self.rows = []
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)

        head = QHBoxLayout()
        self.root_label = QLabel("")
        self.root_label.setStyleSheet("color:#555;")
        self.root_label.setWordWrap(True)
        browse = QPushButton("Another folder…")
        browse.clicked.connect(self._choose_root)
        head.addWidget(self.root_label, 1)
        head.addWidget(browse)
        v.addLayout(head)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["When", "Job", "Prefix", "Took", "Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.itemDoubleClicked.connect(lambda _i: self.accept())
        v.addWidget(self.table, 1)

        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setFont(mono_font(9))
        self.detail.setStyleSheet("color:#333;")
        v.addWidget(self.detail)

        buttons = QDialogButtonBox(QDialogButtonBox.Open | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.open_btn = buttons.button(QDialogButtonBox.Open)
        self.open_btn.setEnabled(False)
        v.addWidget(buttons)
        self.reload()

    def reload(self):
        self.rows = reopen.scan(self.root)
        self.root_label.setText("Runs folder:  %s" % self.root)
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for col, text in enumerate((r["when_text"], r["job_label"], r["prefix"],
                                        r["took"], "%s · %s" % (r["status"], r["detail"]))):
                item = QTableWidgetItem(text)
                if col == 4 and r["status"] != "finished":
                    item.setForeground(QColor("#8a4b0f"))
                self.table.setItem(i, col, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        if self.rows:
            self.table.selectRow(0)
        else:
            self.detail.setText("No run folders in %s.\n\nEvery Run writes one here." % self.root)
            self.open_btn.setEnabled(False)

    def _choose_root(self):
        path = QFileDialog.getExistingDirectory(self, "Choose the runs folder", self.root)
        if path:
            self.root = path
            self.reload()

    def _on_select(self):
        row = self.table.currentRow()
        ok = 0 <= row < len(self.rows)
        self.open_btn.setEnabled(ok)
        if not ok:
            self.detail.setText("")
            return
        r = self.rows[row]
        steps = ", ".join("%s (%s)" % (s["name"], s["exe"]) for s in r["steps"]) or "no steps"
        self.detail.setText("%s\n%s\n%s" % (r["path"], steps, r["structure"] or ""))

    def chosen(self):
        row = self.table.currentRow()
        return self.rows[row] if 0 <= row < len(self.rows) else None


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PW Workbench %s" % __version__)
        self._size_to_screen()
        self.settings = settings.load()
        self.env = detect.environment(self.settings)
        self.structure = None
        self.full_structure = None      # what was loaded, so an edit is a view, not a change
        self.reduction = None
        self.edit_note = None
        self.params = {}
        self.steps = []
        self.run = None
        self.run_started = None
        self.log_off = 0
        self.job = "scf"
        self.viewing = False            # a past run is open: read-only
        self.past = None
        self.past_params = None
        self._build()
        self._build_menu()
        # Ctrl+F reaches the panes wherever the focus is, even mid-run
        self.find_shortcut = QShortcut(QKeySequence.Find, self)
        self.find_shortcut.setContext(Qt.WindowShortcut)
        self.find_shortcut.activated.connect(self._find)
        self._refresh_header()
        self.statusBar().showMessage("Ready. Load a structure.")
        self.timer = QTimer(self)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self._poll)

    def _build_menu(self):
        file_menu = self.menuBar().addMenu("&File")
        open_run = file_menu.addAction("Open a previous run…")
        open_run.setShortcut(QKeySequence.Open)
        open_run.triggered.connect(self._open_run_dialog)
        show_root = file_menu.addAction("Open the runs folder")
        show_root.triggered.connect(self._show_runs_folder)
        edit_menu = self.menuBar().addMenu("&Edit")
        find = edit_menu.addAction("&Find in this text…")
        find.setShortcut(QKeySequence.Find)
        find.triggered.connect(self._find)
        help_menu = self.menuBar().addMenu("&Help")
        about = help_menu.addAction("About PW Workbench")
        about.triggered.connect(self.show_about)

    # ---------------- construction ------------------------------------
    def _size_to_screen(self):
        """Open centred, at a size that fits the screen it opens on."""
        screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        if area is None:
            self.resize(1300, 840)
            return
        min_w = min(900, max(640, int(area.width() * 0.80)))
        min_h = min(600, max(480, int(area.height() * 0.80)))
        self.setMinimumSize(min_w, min_h)
        width = min(1300, max(min_w, int(area.width() * 0.92)))
        height = min(860, max(min_h, int(area.height() * 0.90)))
        self.resize(width, height)
        x = area.x() + max(0, (area.width() - width) // 2)
        y = area.y() + max(0, (area.height() - height) // 2)
        self.move(x, y)

    def _build(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._header())

        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(6)

        form = QWidget()
        fv = QVBoxLayout(form)
        fv.setContentsMargins(12, 12, 12, 12)
        fv.setSpacing(10)
        fv.addWidget(self._structure_box())
        fv.addWidget(self._calc_box())
        fv.addWidget(self._programs_box())
        fv.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(form)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        lv.addWidget(scroll, 1)

        footer = QWidget()
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(12, 8, 12, 10)
        fl.setSpacing(8)
        self.estimate_label = QLabel("")
        self.estimate_label.setWordWrap(True)
        self.estimate_label.setStyleSheet("color:#555;")
        fl.addWidget(self.estimate_label)
        fl.addWidget(self._buttons())
        lv.addWidget(footer, 0)

        left.setMinimumWidth(360)
        left.setMaximumWidth(520)
        split.addWidget(left)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        self.viewing_bar = self._viewing_bar()
        rv.addWidget(self.viewing_bar)
        rv.addWidget(self._tabs(), 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([400, 900])
        v.addWidget(split, 1)
        self.setCentralWidget(central)

    def _header(self):
        f = QFrame()
        f.setObjectName("header")
        f.setStyleSheet("#header { background:#f4f3f1; border-bottom:1px solid #d8d6d1; }")
        h = QHBoxLayout(f)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(8)
        v = QVBoxLayout()
        v.setSpacing(2)
        title = QLabel("PW Workbench %s" % __version__)
        tf = QFont()
        tf.setPointSize(13)
        tf.setBold(True)
        title.setFont(tf)
        self.env_label = QLabel("")
        self.env_label.setFont(mono_font(8))
        self.env_label.setWordWrap(True)
        self.env_label.setStyleSheet("color:#444;")
        self.env_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(title)
        v.addWidget(self.env_label)
        h.addLayout(v, 1)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setFixedSize(120, 10)
        self.busy.setToolTip("A run is in progress")
        self.busy.setVisible(False)
        h.addWidget(self.busy, 0, Qt.AlignVCenter)
        slides = QPushButton("Presentation")
        slides.setFlat(True)
        slides.setToolTip("Open the slides for this program")
        slides.clicked.connect(self.show_presentation)
        h.addWidget(slides, 0, Qt.AlignTop)
        about = QPushButton("About")
        about.setFlat(True)
        about.setToolTip("About PW Workbench")
        about.clicked.connect(self.show_about)
        h.addWidget(about, 0, Qt.AlignTop)
        return f

    def _structure_box(self):
        box = QGroupBox("Structure")
        v = QVBoxLayout(box)
        row = QHBoxLayout()
        self.xyz_edit = QLineEdit()
        self.xyz_edit.setPlaceholderText("structure.xyz (ASE extxyz with a Lattice= line)")
        b = QPushButton("Open…")
        b.clicked.connect(self._browse_structure)
        load = QPushButton("Load")
        load.clicked.connect(lambda: self._load_structure(path=self.xyz_edit.text().strip()))
        row.addWidget(self.xyz_edit, 1)
        row.addWidget(b)
        row.addWidget(load)
        v.addLayout(row)
        ex = QPushButton("Use the silicon example")
        ex.setFlat(True)
        ex.clicked.connect(lambda: self._load_structure(example=True))
        v.addWidget(ex)
        self.reduce_btn = QPushButton("Reduce to primitive cell")
        self.reduce_btn.setToolTip("Find the smallest cell that still describes this crystal")
        self.reduce_btn.clicked.connect(self._reduce_to_primitive)
        v.addWidget(self.reduce_btn)
        self.super_btn = QPushButton("Make a supercell…")
        self.super_btn.setToolTip("Repeat this cell n1 × n2 × n3 times, for a dilute substitution")
        self.super_btn.clicked.connect(self._make_supercell)
        v.addWidget(self.super_btn)
        self.dope_btn = QPushButton("Substitute an atom…")
        self.dope_btn.setToolTip("Put another element on one site: the lattice and the site stay put")
        self.dope_btn.clicked.connect(self._substitute)
        v.addWidget(self.dope_btn)
        self.undo_btn = QPushButton("Back to the original cell")
        self.undo_btn.setToolTip("Return to the cell as it was loaded")
        self.undo_btn.clicked.connect(self._undo_reduction)
        self.undo_btn.setVisible(False)
        v.addWidget(self.undo_btn)
        self.structure_label = QLabel("No structure loaded.")
        self.structure_label.setWordWrap(True)
        v.addWidget(self.structure_label)
        self.centring_label = QLabel("")
        self.centring_label.setWordWrap(True)
        self.centring_label.setStyleSheet("color:#8a4b0f;")
        self.centring_label.setVisible(False)
        v.addWidget(self.centring_label)
        return box

    def _calc_box(self):
        box = QGroupBox("Calculation")
        form = QFormLayout(box)
        self.calc_form = form
        form.setLabelAlignment(Qt.AlignLeft)
        self.job_combo = QComboBox()
        for key, label in JOB_ORDER:
            self.job_combo.addItem(label, key)
        self.job_combo.setCurrentIndex(max(0, self.job_combo.findData("scf")))
        self.job_combo.currentIndexChanged.connect(self._on_job_changed)
        form.addRow("Job", self.job_combo)

        self.w = {}
        def entry(key, text=""):
            e = QLineEdit(text)
            self.w[key] = e
            return e

        form.addRow("Prefix", entry("prefix", "pw"))
        form.addRow("Pseudopotentials", entry("pseudo_dir"))
        form.addRow("ecutwfc (Ry)", entry("ecutwfc"))
        form.addRow("ecutrho (Ry)", entry("ecutrho"))
        self.cutoff_note = QLabel("")
        self.cutoff_note.setWordWrap(True)
        self.cutoff_note.setStyleSheet("color:#555;")
        form.addRow("", self.cutoff_note)
        self.w["ecutwfc"].textChanged.connect(lambda _t: self._update_cutoff_note())
        self.w["ecutrho"].textChanged.connect(lambda _t: self._update_cutoff_note())
        kg = QHBoxLayout()
        self.k = []
        for _ in range(3):
            s = QSpinBox(); s.setRange(1, 64); s.setValue(4)
            self.k.append(s); kg.addWidget(s)
        form.addRow("k-grid", kg)
        form.addRow("Bands (nbnd)", entry("nbnd"))
        self.occ_combo = QComboBox()
        self.occ_combo.addItem("fixed (insulator)", "fixed")
        self.occ_combo.addItem("smearing (metal)", "smearing")
        form.addRow("Occupations", self.occ_combo)
        self.np_spin = QSpinBox(); self.np_spin.setRange(1, 256)
        self.np_spin.valueChanged.connect(lambda _v: self._update_cores_note())
        form.addRow("Cores (-np)", self.np_spin)
        self.cores_note = QLabel("")
        self.cores_note.setWordWrap(True)
        self.cores_note.setStyleSheet("color:#555;")
        form.addRow("", self.cores_note)
        self.path_spin = QSpinBox(); self.path_spin.setRange(5, 200); self.path_spin.setSingleStep(5)
        form.addRow("Path points", self.path_spin)
        self.dofree_combo = QComboBox()
        for key, label in (("all", "all (lengths and angles)"),
                           ("ibrav", "ibrav (keep the crystal system)"),
                           ("xyz", "xyz (lengths only)"),
                           ("2D", "2D (in-plane only)")):
            self.dofree_combo.addItem(label, key)
        self.press_edit = QLineEdit("0.0")
        self.press_edit.setToolTip("External pressure in kbar; 0.0 is the equilibrium cell")
        form.addRow("Cell degrees", self.dofree_combo)
        form.addRow("Pressure (kbar)", self.press_edit)
        self._show_cell_controls(self.job == "vcr")
        return box

    @staticmethod
    def _note(label, text, colour="#555"):
        """Set a wrapping note and let the form grow to fit it.

        A label that gets longer after the form was laid out is clipped to its
        old height unless the layout is asked again."""
        label.setText(text)
        label.setStyleSheet("color:%s;" % colour)
        label.updateGeometry()
        parent = label.parentWidget()
        layout = parent.layout() if parent else None
        if layout is not None:
            layout.activate()

    def _update_cutoff_note(self):
        """Show the ratio, and say what QE says when it is too big."""
        try:
            w = float(self.w["ecutwfc"].text())
            r = float(self.w["ecutrho"].text())
        except (KeyError, ValueError):
            self.cutoff_note.setText("")
            return
        if w <= 0:
            self.cutoff_note.setText("")
            return
        if getattr(self, "cutoff_viewing", False):
            self._note(self.cutoff_note,
                       "ecutrho / ecutwfc = %.1f   (as this run had it)" % (r / w))
            return
        ratio = getattr(self, "cutoff_ratio", 4.0)
        kind = getattr(self, "cutoff_kind", "unknown")
        shown = r / w
        text = "ecutrho / ecutwfc = %.1f  ·  %s needs %.0f" % (shown, kind, ratio)
        stated = getattr(self, "cutoff_stated", None)
        if shown > ratio + 0.05:
            text += "  ·  QE: no reason to have ecutrho>%.0f*ecutwfc" % ratio
            self._note(self.cutoff_note, text, "#8a4b0f")
        else:
            if stated:
                text += "  ·  the file suggests %.0f Ry" % stated
            self._note(self.cutoff_note, text)

    def _update_cores_note(self):
        """More ranks than cores is slower, not faster."""
        physical = self.env.get("physical_cores") or self.env.get("cores") or 1
        logical = self.env.get("cores") or physical
        ranks = self.np_spin.value()
        if ranks > physical:
            self._note(self.cores_note,
                       "%d ranks on %d physical core%s (%d logical) — oversubscribed, and that is "
                       "slower. Each rank runs one thread (OMP_NUM_THREADS=1)."
                       % (ranks, physical, "" if physical == 1 else "s", logical), "#8a4b0f")
        else:
            self._note(self.cores_note, "one thread per rank (OMP_NUM_THREADS=1)")

    def _update_centring_warning(self):
        """A cell that repeats by a fraction of itself costs k-points for nothing."""
        st = self.structure
        if not st:
            self.centring_label.setVisible(False)
            return
        found = reduceops.translations(st["cell"], st["atoms"])
        if len(found) <= 1:
            self.centring_label.setVisible(False)
            return
        others = [t for t in found if any(abs(v) > 1e-6 and abs(v - 1.0) > 1e-6 for v in t)]
        if not others:
            self.centring_label.setVisible(False)
            return
        shortest = min(others, key=lambda t: sum(v * v for v in t))
        self._note(self.centring_label,
            "This cell repeats itself: the translation (%s) maps it onto itself, %d times over. "
            "Quantum ESPRESSO will print \"This is a supercell, fractional translations are "
            "disabled\", drop those operations and use fewer symmetry operations, so the k-point "
            "count is roughly %d× larger than it needs to be. Reduce to primitive cell gives %d atoms."
            % (", ".join(("%.3f" % v).rstrip("0").rstrip(".") for v in shortest),
               len(found), len(found), len(st["atoms"]) // len(found)), "#8a4b0f")
        self.centring_label.setVisible(True)

    def _show_cell_controls(self, on):
        """The &CELL controls belong to vc-relax and nothing else."""
        for widget in (self.dofree_combo, self.press_edit):
            widget.setVisible(on)
            label = self.calc_form.labelForField(widget)
            if label is not None:
                label.setVisible(on)

    def _programs_box(self):
        outer = QWidget()
        v = QVBoxLayout(outer)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.prog_toggle = QToolButton()
        self.prog_toggle.setText("Programs and folders")
        self.prog_toggle.setCheckable(True)
        self.prog_toggle.setChecked(False)
        self.prog_toggle.setArrowType(Qt.RightArrow)
        self.prog_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.prog_toggle.setAutoRaise(True)
        self.prog_toggle.toggled.connect(self._toggle_programs)
        v.addWidget(self.prog_toggle)

        self.prog_body = QGroupBox()
        form = QFormLayout(self.prog_body)
        self.prog = {}
        for label, key in (("pw.x", "pw"), ("bands.x", "bands"), ("dos.x", "dos"),
                           ("projwfc.x", "projwfc"), ("mpirun", "mpirun")):
            row = QHBoxLayout()
            e = QLineEdit()
            e.editingFinished.connect(self._apply_programs)
            btn = QPushButton("…")
            btn.setFixedWidth(28)
            btn.clicked.connect(lambda _=False, edit=e: self._browse_binary(edit))
            row.addWidget(e, 1)
            row.addWidget(btn)
            self.prog[key] = e
            form.addRow(label, row)
        for label, key in (("Pseudos", "pseudo_dir"), ("Runs", "run_root")):
            row = QHBoxLayout()
            e = QLineEdit()
            e.editingFinished.connect(self._apply_programs)
            btn = QPushButton("…")
            btn.setFixedWidth(28)
            btn.clicked.connect(lambda _=False, edit=e: self._browse_dir(edit))
            row.addWidget(e, 1)
            row.addWidget(btn)
            self.prog[key] = e
            form.addRow(label, row)
        row = QHBoxLayout()
        e = QLineEdit()
        e.setPlaceholderText("empty on Linux; e.g. wsl.exe -d Ubuntu -- on Windows")
        e.editingFinished.connect(self._apply_programs)
        self.prog["wrapper"] = e
        form.addRow("Launch through", row)
        row.addWidget(e, 1)

        bb = QHBoxLayout()
        folder = QPushButton("Find in a folder…")
        folder.setToolTip("Point at a Quantum ESPRESSO folder and take every program in it, "
                          "including a Windows bin\\ folder")
        folder.clicked.connect(self._find_in_folder)
        bb.addWidget(folder)
        det = QPushButton("Detect again")
        det.setToolTip("Forget these paths and search this machine again")
        det.clicked.connect(self._detect_again)
        ap = QPushButton("Apply")
        ap.clicked.connect(self._apply_programs)
        bb.addWidget(det)
        bb.addWidget(ap)
        if os.name == "nt":
            wsl = QPushButton("Find in WSL")
            wsl.clicked.connect(self._find_wsl)
            bb.addWidget(wsl)
        bb.addStretch(1)
        holder = QWidget()
        holder.setLayout(bb)
        form.addRow(holder)

        note = QLabel("These are the files that run. A path typed here is used as it is, "
                      "whatever PATH says, and the chosen pw.x is shown at the top of the window.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#555;")
        form.addRow(note)

        self.prog_body.setVisible(False)
        v.addWidget(self.prog_body)
        self._fill_programs()
        return outer

    def _buttons(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        self.run_btn = QPushButton("Run")
        self.run_btn.setDefault(True)
        self.run_btn.setMinimumWidth(90)
        self.run_btn.clicked.connect(self._on_primary)
        self.report_btn = QPushButton("Save report…")
        self.report_btn.clicked.connect(self._save_report)
        self.open_run_btn = QPushButton("Open a run…")
        self.open_run_btn.setToolTip("Read a run folder from an earlier session back into this window")
        self.open_run_btn.clicked.connect(self._open_run_dialog)
        h.addWidget(self.run_btn)
        h.addWidget(self.report_btn)
        h.addWidget(self.open_run_btn)
        h.addStretch(1)
        return w

    def _viewing_bar(self):
        """Shown only while a past run is open, so read-only is impossible to miss."""
        bar = QFrame()
        bar.setStyleSheet("QFrame{background:#fdf6e3;border-bottom:1px solid #e0d6b8;}")
        h = QHBoxLayout(bar)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(8)
        self.viewing_label = QLabel("")
        self.viewing_label.setWordWrap(True)
        again = QPushButton("Use these inputs again")
        again.setToolTip("Put this run's cell and settings back in the form. The old folder is not touched.")
        again.clicked.connect(self._use_inputs_again)
        close = QPushButton("Close")
        close.clicked.connect(self._close_run)
        h.addWidget(self.viewing_label, 1)
        h.addWidget(again)
        h.addWidget(close)
        bar.setVisible(False)
        return bar

    def _runs_root(self):
        return (self.settings.get("run_root")
                or os.path.join(os.path.expanduser("~"), "pw-workbench", "runs"))

    def _show_runs_folder(self):
        root = self._runs_root()
        try:
            os.makedirs(root, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "No runs folder", "%s\n\n%s" % (root, exc))
            return
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(root)):
            QMessageBox.information(self, "Runs folder", root)

    def _open_run_dialog(self):
        if self.run and self.run.status == "running":
            QMessageBox.information(self, "A run is going", "Let this run finish or stop it first.")
            return
        dlg = RunPicker(self._runs_root(), self)
        if dlg.exec() == QDialog.Accepted:
            info = dlg.chosen()
            if info:
                self._open_run(info)

    def _open_run(self, info):
        """Fill the panes from the files in that folder. Nothing is written."""
        try:
            st, cards = reopen.structure_from_input(info["steps"][0]["input"],
                                                    info["steps"][0]["in"])
        except Exception as exc:
            st, cards = None, {}
            note = "the cell could not be rebuilt from the input: %s" % exc
        else:
            note = ""
        if st:
            self.structure = st
            self.full_structure = st
            self.reduction = None
            self.edit_note = None
            self.undo_btn.setVisible(False)
            self.view.set_structure(st)
        self.past = info
        self.viewing = True
        self.job = info["job"] or "scf"
        self.job_combo.blockSignals(True)
        self.job_combo.setCurrentIndex(max(0, self.job_combo.findData(self.job)))
        self.job_combo.blockSignals(False)
        self._show_cell_controls(self.job == "vcr")
        self.params = reopen.params_from(info)
        if self.job == "bands":
            self._path_from_input(info, st)
        self.past_params = dict(self.params)
        # the ratio note belongs to this run's own numbers, not to the loaded cell
        w = self.params.get("ecutwfc") or 40.0
        self.cutoff_ratio = (self.params.get("ecutrho") or 4 * w) / w
        self.cutoff_kind = "this run"
        self.cutoff_stated = None
        self.cutoff_viewing = True
        self.run_cell_before = [list(row) for row in st["cell"]] if st else None
        self.steps = [{"name": s["name"], "exe": s["exe"], "input": s["input"]} for s in info["steps"]]
        self.step_combo.blockSignals(True)
        self.step_combo.clear()
        for s in info["steps"]:
            label = "%s  ·  %s" % (s["name"], s["exe"])
            if not s["has_out"]:
                label += "   (no output)"
            self.step_combo.addItem(label)
        self.step_combo.setCurrentIndex(0)
        self.step_combo.blockSignals(False)
        self.run = reopen.PastRun(info)
        self.log_off = 0
        self._fill_form()
        self._on_step_changed(0)
        self.summary_view.setPlainText("\n".join(self._summary_rows()))
        relaxed = self.job == "vcr" and self._relaxed_structure() is not None
        self.use_relaxed_btn.setVisible(relaxed)
        self.save_relaxed_btn.setVisible(relaxed)
        self._plot()
        self.viewing_label.setText(
            "Viewing %s  ·  %s  ·  %s  ·  %s   — read-only, nothing is written to this folder"
            % (info["name"], info["job_label"], info["when_text"],
               "%s: %s" % (info["status"], info["detail"]) if info["detail"] else info["status"]))
        if note:
            self.viewing_label.setText(self.viewing_label.text() + "\n" + note)
        self.viewing_bar.setVisible(True)
        self.run_btn.setEnabled(False)
        self.run_btn.setToolTip("A past run is open. Use \"Use these inputs again\" to load it into the form.")
        self.tabs.setCurrentIndex(TAB_SUMMARY)
        self.statusBar().showMessage("Opened %s · read-only" % info["path"])

    def _path_from_input(self, info, st):
        """A bands run keeps its path in the K_POINTS card: read the labels back.

        The card carries coordinates and weights, not the labels, so the labels
        come from the cell's own lattice family, and only when the vertex count
        matches the card. Otherwise the plot is drawn unlabelled rather than
        with the wrong names on the ticks. The path card is in the bands step,
        not in the SCF step, so every step's input is looked at."""
        kp = {}
        for step in info.get("steps") or []:
            try:
                card = reopen.read_input(step.get("input") or "")
            except Exception:                                  # noqa: BLE001
                continue
            found = card.get("kpoints") or {}
            if found.get("kind") and "auto" not in found["kind"]:
                kp = found
                break
        weights = kp.get("weights") or []
        if weights:
            self.params["path_npts"] = weights[0]
        if not st:
            return
        labels, points = kpath.default_path(st.get("lattice") or "")
        if labels and kp.get("count") == len(labels):
            self.params["path_labels"] = labels
            self.params["path_points"] = points

    def _close_run(self):
        """Back to the live window, with whatever cell was loaded before."""
        self.viewing = False
        self.past = None
        self.past_params = None
        self.cutoff_viewing = False
        self.viewing_bar.setVisible(False)
        self.run_btn.setEnabled(True)
        self.run_btn.setToolTip("")
        self.run = None
        self.summary_view.clear()
        self.output_view.clear()
        self.use_relaxed_btn.setVisible(False)
        self.save_relaxed_btn.setVisible(False)
        self._plot()
        if self.structure:
            self.view.set_structure(self.structure)
            self._fill_form()
            self._rebuild()
        self.statusBar().showMessage("Closed the past run.")

    def _use_inputs_again(self):
        """Put that run's cell and settings in the form; Run then writes a new folder."""
        if not self.past:
            return
        info = self.past
        try:
            st, cards = reopen.structure_from_input(info["steps"][0]["input"],
                                                    info["steps"][0]["in"])
        except Exception as exc:
            QMessageBox.warning(self, "Cannot reuse that run",
                                "The cell in %s could not be rebuilt: %s" % (info["path"], exc))
            return
        self.structure = st
        self.full_structure = st
        self.reduction = None
        self.edit_note = None
        self.undo_btn.setVisible(False)
        self.view.set_structure(st)
        self.job = info["job"] or "scf"
        self.job_combo.setCurrentIndex(max(0, self.job_combo.findData(self.job)))
        self._show_cell_controls(self.job == "vcr")
        p = reopen.params_from(info)
        p["pseudos"] = self._scan_pseudos(p.get("pseudo_dir") or "", self.env.get("wrapper") or "")
        p["_suggested"] = (p.get("ecutwfc"), p.get("ecutrho"))
        self.params = p
        self._close_run()
        try:
            # the ratio note belongs to the pseudopotential type again, not to the old run
            self._suggest_cutoffs(p.get("pseudo_dir") or "", p["pseudos"], self.env.get("wrapper") or "")
        except Exception:
            pass
        self._fill_form()
        self.tabs.setCurrentIndex(TAB_INPUT)
        self.statusBar().showMessage(
            "Inputs from %s are in the form. Run writes them into a new folder; %s is untouched."
            % (info["name"], info["name"]))

    def _tabs(self):
        self.tabs = QTabWidget()
        self.input_view = QPlainTextEdit()
        self.input_view.setReadOnly(True)
        self.input_view.setFont(mono_font(9))
        self.input_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        ip = QWidget()
        iv = QVBoxLayout(ip)
        iv.setContentsMargins(6, 6, 6, 6)
        self.step_combo = QComboBox()
        self.step_combo.currentIndexChanged.connect(self._on_step_changed)
        iv.addWidget(self.step_combo)
        iv.addWidget(self.input_view, 1)
        self.tabs.addTab(ip, "Input")

        # the structure, drawn by hand: drag to rotate, wheel to zoom
        vp = QWidget()
        vv = QVBoxLayout(vp)
        vv.setContentsMargins(6, 6, 6, 6)
        vv.setSpacing(6)
        bar = QHBoxLayout()
        reset = QPushButton("Reset view")
        reset.clicked.connect(lambda: self.view.reset_view())
        save = QPushButton("Save PNG…")
        save.clicked.connect(self._save_view)
        self.bg_combo = QComboBox()
        for name, value in BACKGROUNDS:
            self.bg_combo.addItem(name, value)
        self.bg_combo.addItem("Custom…", None)
        self.bg_combo.setToolTip("The colour behind the crystal. Remembered between sessions.")
        self.bg_combo.currentIndexChanged.connect(self._on_background_changed)
        images = QCheckBox("Periodic images")
        images.setToolTip("Draw the neighbouring cells as well")
        images.toggled.connect(lambda on: self.view.set_images(on))
        hint = QLabel("Drag to rotate · wheel to zoom")
        hint.setStyleSheet("color:#666;")
        bar.addWidget(reset)
        bar.addWidget(save)
        bar.addWidget(QLabel("Background"))
        bar.addWidget(self.bg_combo)
        bar.addWidget(images)
        bar.addStretch(1)
        bar.addWidget(hint)
        vv.addLayout(bar)
        self.view = CrystalView()
        vv.addWidget(self.view, 1)
        self._apply_background(self.settings.get("view_background") or "#ffffff")
        self.tabs.addTab(vp, "View")

        self.output_view = QPlainTextEdit()
        self.output_view.setReadOnly(True)
        self.output_view.setFont(mono_font(9))
        self.output_view.setMaximumBlockCount(20000)
        self.tabs.addTab(self.output_view, "Output")

        summary_page = QWidget()
        sv = QVBoxLayout(summary_page)
        sv.setContentsMargins(6, 6, 6, 6)
        sv.setSpacing(6)
        relaxed_bar = QHBoxLayout()
        self.use_relaxed_btn = QPushButton("Use the relaxed cell")
        self.use_relaxed_btn.setToolTip("Put the cell this vc-relax ended with into Structure")
        self.use_relaxed_btn.clicked.connect(self._use_relaxed_cell)
        self.save_relaxed_btn = QPushButton("Save the relaxed cell…")
        self.save_relaxed_btn.setToolTip("Write the relaxed cell as an xyz file with its Lattice line")
        self.save_relaxed_btn.clicked.connect(self._save_relaxed_cell)
        for button in (self.use_relaxed_btn, self.save_relaxed_btn):
            button.setVisible(False)
            relaxed_bar.addWidget(button)
        relaxed_bar.addStretch(1)
        sv.addLayout(relaxed_bar)
        self.summary_view = QPlainTextEdit()
        self.summary_view.setReadOnly(True)
        self.summary_view.setFont(mono_font(9))
        sv.addWidget(self.summary_view, 1)
        self.tabs.addTab(summary_page, "Summary")

        self.figure = Figure(figsize=(7, 4.6), dpi=100)
        self.figure.patch.set_facecolor("white")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        pp = QWidget()
        pv = QVBoxLayout(pp)
        pv.setContentsMargins(6, 6, 6, 6)
        pv.addWidget(NavigationToolbar2QT(self.canvas, self))
        pv.addWidget(self.canvas, 1)
        self.tabs.addTab(pp, "Plot")
        return self.tabs

    # ---------------- header and programs ------------------------------
    def _qe_line(self):
        env = self.env
        version = env.get("version")
        pw = env["binaries"].get("pw.x")
        if version and pw:
            return "Quantum ESPRESSO %s, at %s" % (version, pw)
        if pw:
            return "Quantum ESPRESSO, at %s (version not read yet)" % pw
        return "no pw.x found yet: set it in Programs and folders"

    def _build_line(self):
        if getattr(sys, "frozen", False):
            return ("This is the packaged Windows build: the program is the exe itself, "
                    "with no Python needed beside it.")
        return ("This is a copy run from source, so its version is whatever the "
                "pw_workbench package in the folder it was started from says.")

    def _portrait(self):
        """96 px wide, height from the image, never upscaled, nothing when absent."""
        here = os.path.dirname(os.path.abspath(__file__))
        for name in ("portrait.jpeg", "portrait.jpg", "portrait.png"):
            path = os.path.join(here, "assets", name)
            if not os.path.isfile(path):
                continue
            pixmap = QPixmap(path)
            if pixmap.isNull():
                continue
            if pixmap.width() > 96:
                pixmap = pixmap.scaledToWidth(96, Qt.SmoothTransformation)
            return pixmap
        return None

    def _copy_link(self, text, button):
        QApplication.clipboard().setText(text)
        button.setText("Copied")
        QTimer.singleShot(1200, lambda: button.setText("Copy"))

    def show_presentation(self):
        """Open the deck that travels with the program, with the desktop's own viewer."""
        path, error = presentation.open_deck()
        if error is None:
            return
        QMessageBox.warning(self, "Presentation",
                            "The slides could not be opened.\n\n%s\n\n%s"
                            % (error, path or ""))

    def show_about(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("About PW Workbench")
        dialog.setMinimumWidth(580)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(14)
        pixmap = self._portrait()
        if pixmap is not None:
            portrait = QLabel()
            portrait.setPixmap(pixmap)
            portrait.setFixedSize(pixmap.size())
            portrait.setToolTip("Prof. Dr Elshafie Gad")
            portrait.setAccessibleName("Prof. Dr Elshafie Gad")
            head.addWidget(portrait, 0, Qt.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        name = QLabel("PW Workbench %s" % __version__)
        name_font = QFont()
        name_font.setPointSize(15)
        name_font.setBold(True)
        name.setFont(name_font)
        build = QLabel(self._build_line())
        build.setWordWrap(True)
        build.setStyleSheet("color:#555;")
        titles.addWidget(name)
        titles.addWidget(build)
        titles.addStretch(1)
        head.addLayout(titles, 1)
        outer.addLayout(head)

        try:
            from PySide6 import __version__ as pyside_version
        except Exception:
            pyside_version = "unknown"
        running = "Python %s, Qt %s (PySide6 %s)" % (platform.python_version(),
                                                     qVersion(), pyside_version)
        if getattr(sys, "frozen", False):
            running = "packaged exe, " + running

        rows = QFormLayout()
        rows.setLabelAlignment(Qt.AlignRight)
        rows.setHorizontalSpacing(12)
        rows.setVerticalSpacing(6)

        def row(label, value):
            cell = QLabel(value)
            cell.setWordWrap(True)
            cell.setTextInteractionFlags(Qt.TextSelectableByMouse)
            rows.addRow(label + ":", cell)

        row("Version", __version__)
        row("Running", running)
        row("Author", "Elshafie A.M. Gad\nProfessor of Petroleum & Petrochemicals, "
                      "Egyptian Petroleum Research Institute, Cairo.")
        row("Licence", "GPL-3.0, a later version of the licence Quantum ESPRESSO "
                       "uses. This program comes with no warranty.")
        row("Quantum ESPRESSO", self._qe_line())
        outer.addLayout(rows)

        outer.addSpacing(4)
        paragraph = QLabel(
            "A window for running Quantum ESPRESSO on a crystal you already have: it writes "
            "the input, runs the pw.x you point it at, streams the output and reads the "
            "numbers back, drawing the bands, DOS and PDOS itself.")
        paragraph.setWordWrap(True)
        outer.addWidget(paragraph)

        links = QGroupBox("Links")
        links_layout = QVBoxLayout(links)
        hint = QLabel("Select the text and copy it, or use Copy. Nothing is opened for you.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#555;")
        links_layout.addWidget(hint)
        for label, url in (("Author's site", "https://eamgad.github.io/"),
                           ("Releases", "https://github.com/eamgad/pw-workbench/releases")):
            line = QHBoxLayout()
            tag = QLabel(label)
            tag.setFixedWidth(100)
            field = QLineEdit(url)
            field.setReadOnly(True)
            field.setCursorPosition(0)
            copy = QPushButton("Copy")
            copy.setFixedWidth(70)
            copy.clicked.connect(lambda _=False, u=url, b=copy: self._copy_link(u, b))
            line.addWidget(tag)
            line.addWidget(field, 1)
            line.addWidget(copy)
            links_layout.addLayout(line)
        outer.addWidget(links)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        outer.addWidget(buttons)
        dialog.exec()

    def _refresh_header(self):
        b = self.env["binaries"]
        pw = b.get("pw.x") or "not found"
        np_ = self.settings.get("np") or min(14, self.env["cores"])
        n = self.env["cores"]
        mem = self.env["memory_bytes"]
        mem_text = ("%.0f GB" % (mem / 2 ** 30)) if mem else "memory unknown"
        bits = ["Quantum ESPRESSO %s" % (self.env.get("version") or "unknown"),
                "pw.x: %s" % pw,
                "%d core%s" % (n, "" if n == 1 else "s"),
                mem_text,
                "mpirun: %s -np %d" % (self.env.get("mpirun") or "not found", np_)]
        if self.env.get("wrapper"):
            bits.insert(0, "through %s" % self.env["wrapper"])
        if self.env.get("wsl"):
            bits.append("WSL")
        self.env_label.setText("   ·   ".join(bits))
        missing = [k for k in ("pw.x",) if not b.get(k)]
        if missing:
            self.env_label.setStyleSheet("color:#a33;")
        else:
            self.env_label.setStyleSheet("color:#444;")

    def _toggle_programs(self, on):
        self.prog_toggle.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.prog_body.setVisible(on)

    def _fill_programs(self):
        b = self.env["binaries"]
        vals = {"pw": self.settings.get("pw") or b.get("pw.x") or "",
                "bands": self.settings.get("bands") or b.get("bands.x") or "",
                "dos": self.settings.get("dos") or b.get("dos.x") or "",
                "projwfc": self.settings.get("projwfc") or b.get("projwfc.x") or "",
                "mpirun": self.settings.get("mpirun") or self.env.get("mpirun") or "",
                "pseudo_dir": self.settings.get("pseudo_dir") or (self.env["pseudo_dirs"] or [""])[0],
                "run_root": self.settings.get("run_root") or "",
                "wrapper": self.settings.get("wrapper") or ""}
        for k, e in self.prog.items():
            e.setText(vals.get(k) or "")

    def _apply_programs(self):
        for k, e in self.prog.items():
            self.settings[k] = e.text().strip()
        settings.save(self.settings)
        self.env = detect.environment(self.settings)
        self._refresh_header()
        if self.structure:
            self._rebuild()

    def _find_in_folder(self):
        directory = QFileDialog.getExistingDirectory(
            self, "Choose the Quantum ESPRESSO folder", "")
        if not directory:
            return
        found = detect.scan_folder(directory)
        if not found.get("pw.x"):
            QMessageBox.warning(self, "No Quantum ESPRESSO there",
                                "No %s in\n%s\nor in its bin folder.\n\n"
                                "Point at the folder that holds %s."
                                % (detect.exe_filename("pw.x"), directory,
                                   detect.exe_filename("pw.x")))
            return
        mapping = {"pw.x": "pw", "bands.x": "bands", "dos.x": "dos",
                   "projwfc.x": "projwfc", "mpirun": "mpirun", "pseudo_dir": "pseudo_dir"}
        for key, value in found.items():
            if key in mapping:
                self.settings[mapping[key]] = value
        settings.save(self.settings)
        self.env = detect.environment(self.settings)
        self._fill_programs()
        self._refresh_header()
        if self.structure:
            self._rebuild()
        self.statusBar().showMessage("Found in %s: %s" % (directory, ", ".join(sorted(found))))

    def _detect_again(self):
        for k in ("pw", "bands", "dos", "projwfc", "mpirun"):
            self.settings[k] = ""
        settings.save(self.settings)
        self.env = detect.environment(self.settings)
        self._fill_programs()
        self._refresh_header()
        found = self.env["binaries"].get("pw.x")
        self.statusBar().showMessage(
            "Searched this machine again: pw.x is %s" % found if found else
            "Searched this machine again: no %s found. Use Find in a folder to point at it."
            % detect.exe_filename("pw.x"))
        if self.structure:
            self._rebuild()

    def _find_wsl(self):
        found = detect.find_wsl_qe()
        if not found:
            QMessageBox.warning(self, "WSL", "No pw.x was found inside WSL.\n\n"
                                "Open a WSL terminal and check that pw.x runs there, "
                                "then press Detect again.")
            return
        for k, v in found.items():
            if k in self.settings:
                self.settings[k] = v
        settings.save(self.settings)
        self.env = detect.environment(self.settings)
        self._fill_programs()
        self._refresh_header()
        self.statusBar().showMessage("Quantum ESPRESSO found in WSL: %s" % found.get("pw", ""))

    def _browse_binary(self, edit):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a program", edit.text() or "")
        if path:
            edit.setText(path)
            self._apply_programs()

    def _browse_dir(self, edit):
        path = QFileDialog.getExistingDirectory(self, "Choose a folder", edit.text() or "")
        if path:
            edit.setText(path)
            self._apply_programs()

    def _browse_structure(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a structure", "",
                                              "structures (*.xyz *.cif);;xyz files (*.xyz);;"
                                              "CIF files (*.cif);;All files (*)")
        if path:
            self.xyz_edit.setText(path)
            self._load_structure(path=path)

    # ---------------- structure and defaults ---------------------------
    def _load_structure(self, path=None, example=False):
        try:
            if example:
                # the example is written in cartesian coordinates like any other
                # structure, so it goes through the same conversion to fractional
                cell = SI_EXAMPLE["cell"]
                inv = _inverse(cell)
                atoms = [(sym, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3))
                                 for i in range(3)])
                         for sym, x, y, z in SI_EXAMPLE["atoms"]]
                st = {"atoms": atoms, "cell": cell, "comment": SI_EXAMPLE["comment"],
                      "path": "built-in silicon example"}
            else:
                if not path:
                    raise ValueError("Choose a structure file first.")
                if cifmod.looks_like_cif(path):
                    # a CIF already holds fractional positions and its own cell
                    st = cifmod.read_cif(path)
                    st["cif_report"] = st.get("report") or ""
                else:
                    st = read_xyz(path)
                    if not st.get("cell"):
                        raise ValueError("this xyz has no cell: add a Lattice= line (ASE "
                                         "extxyz), or use the silicon example")
                    inv = _inverse(st["cell"])
                    st["atoms"] = [(s, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3))
                                         for i in range(3)])
                                   for s, x, y, z in st["atoms"]]
                    st["path"] = path
        except Exception as exc:
            QMessageBox.critical(self, "Cannot read that structure", str(exc))
            return
        st["lattice"] = bravais(st["cell"])
        st["volume"] = cell_volume(st["cell"])
        self.structure = st
        self.full_structure = st
        self.reduction = None
        self.edit_note = None
        self.undo_btn.setVisible(False)
        self._apply_defaults()
        if not example:
            base = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(os.path.basename(path))[0])[:24]
            self.params["prefix"] = base or "pw"
        self._fill_form()
        self._rebuild()
        self.view.set_structure(st)
        self.statusBar().showMessage("Loaded %s: %d atoms, %s"
                                     % (st["path"], len(st["atoms"]), st["lattice"]))

    def _scan_pseudos(self, pdir, wrap=""):
        files = detect.list_pseudos(pdir, wrap)
        return {el: detect.match_pseudo(el, files) for el in species(self.structure["atoms"])}

    def _suggest_cutoffs(self, pdir, pseudos, wrap=""):
        """ecutwfc and ecutrho from what the pseudopotentials themselves say.

        The charge-density cutoff follows the pseudopotential type: a
        norm-conserving set needs 4x the wavefunction cutoff, ultrasoft about
        8x, PAW 8 to 12x. QE says so in its own warning when the ratio is
        larger: "no reason to have ecutrho>4*ecutwfc".
        """
        ecut_w, stated_r, kinds = 40.0, None, []
        for el in species(self.structure["atoms"]):
            f = pseudos.get(el)
            if not f:
                continue
            w, r_, k = upf_cutoffs(os.path.join(pdir, f), wrap)
            kinds.append(k)
            if w:
                ecut_w = max(ecut_w, w)
            if r_:
                stated_r = max(stated_r or 0.0, r_)
        self.cutoff_ratio = cutoff_ratio(kinds)
        self.cutoff_kind = cutoff_kind(kinds)
        self.cutoff_stated = stated_r          # what the file itself suggests, for the note
        # the charge-density cutoff follows the type, which is the rule QE checks
        ecut_r = self.cutoff_ratio * ecut_w
        return round(ecut_w, 1), round(ecut_r, 1)

    def _rescan_pseudos(self):
        """Look at the folder again, every time an input is built.

        The folder can be typed, browsed or filled by Find in a folder long
        after the structure was loaded, so the element-to-file map is not
        something to compute once at load time."""
        if not self.structure:
            return
        pdir = self.w["pseudo_dir"].text().strip()
        wrap = self.env.get("wrapper") or ""
        new = self._scan_pseudos(pdir, wrap)
        old = self.params.get("pseudos") or {}
        self.params["pseudo_dir"] = pdir
        self.params["pseudos"] = new
        if new == old:
            return
        suggested = self.params.get("_suggested")
        w, r_ = self._suggest_cutoffs(pdir, new, wrap)
        try:
            untouched = (float(self.w["ecutwfc"].text()) == (suggested or (None, None))[0]
                         and float(self.w["ecutrho"].text()) == (suggested or (None, None))[1])
        except (TypeError, ValueError):
            untouched = False
        if untouched:
            self.w["ecutwfc"].setText(str(w))
            self.w["ecutrho"].setText(str(r_))
        self.params["_suggested"] = (w, r_)

    def _apply_defaults(self):
        st = self.structure
        pdir = self.settings.get("pseudo_dir") or (self.env["pseudo_dirs"] or [""])[0]
        wrap = self.env.get("wrapper") or ""
        pseudos = self._scan_pseudos(pdir, wrap)
        ecut_w, ecut_r = self._suggest_cutoffs(pdir, pseudos, wrap)
        nelec = sum(VALENCE.get(s, 4) for s, *_ in st["atoms"])
        nk = default_k_grid(st)
        path = kpath.default_path(st["lattice"])
        self.params = {
            "prefix": "pw", "pseudo_dir": pdir, "pseudos": pseudos,
            "ecutwfc": ecut_w, "ecutrho": ecut_r, "_suggested": (ecut_w, ecut_r),
            "occupations": "fixed", "smearing": "gaussian", "degauss": 0.01,
            "nbnd": max(4, nelec // 2 + 4), "conv_thr": 1e-8,
            "etot_conv_thr": 1e-5, "forc_conv_thr": 1e-4, "nstep": 100,
            "nk": list(nk),
            "nk_dense": [min(24, 2 * v) for v in nk],
            "dos_method": "tetrahedra", "dos_emin": -10.0, "dos_emax": 10.0, "dos_de": 0.05,
            "lattice": st["lattice"],
            "path_labels": path[0] if path else [], "path_points": path[1] if path else [],
            "path_npts": 30, "conv_cutoffs": [30, 40, 50, 60, 70],
            "cell_dofree": "all", "press": 0.0,
        }

    def _fill_form(self):
        p = self.params
        self.dofree_combo.setCurrentIndex(max(0, self.dofree_combo.findData(p.get("cell_dofree") or "all")))
        self.press_edit.setText("%g" % float(p.get("press") or 0.0))
        self.w["prefix"].setText(p.get("prefix", "pw"))
        self.w["pseudo_dir"].setText(p.get("pseudo_dir", ""))
        self.w["ecutwfc"].setText(str(p.get("ecutwfc", "")))
        self.w["ecutrho"].setText(str(p.get("ecutrho", "")))
        for i, s in enumerate(self.k):
            s.setValue(int(p.get("nk", [1, 1, 1])[i]))
        self.w["nbnd"].setText(str(p.get("nbnd", "")))
        self.occ_combo.setCurrentIndex(0 if p.get("occupations") == "fixed" else 1)
        self.np_spin.setValue(self.settings.get("np") or min(14, self.env["cores"]))
        self.path_spin.setValue(p.get("path_npts", 30))
        self._update_cutoff_note()
        self._update_cores_note()
        self._update_centring_warning()
        st = self.structure
        if st:
            text = ("%d atoms · %s · %s · %.2f Å³\n%s" % (len(st["atoms"]),
                                                          ", ".join(species(st["atoms"])),
                                                          st["lattice"], st["volume"],
                                                          st.get("path") or ""))
            if st.get("cif_report"):
                text += "\n" + st["cif_report"]
            if self.edit_note:
                text += "\n" + self.edit_note
            self.structure_label.setText(text)

    def _read_form(self):
        p = self.params
        try:
            p["prefix"] = self.w["prefix"].text().strip() or "pw"
            p["pseudo_dir"] = self.w["pseudo_dir"].text().strip()
            p["ecutwfc"] = float(self.w["ecutwfc"].text())
            p["ecutrho"] = float(self.w["ecutrho"].text())
            p["nbnd"] = int(float(self.w["nbnd"].text()))
            p["nk"] = [s.value() for s in self.k]
            p["occupations"] = self.occ_combo.currentData() or "fixed"
            p["path_npts"] = self.path_spin.value()
            p["cell_dofree"] = self.dofree_combo.currentData() or "all"
            p["press"] = float(self.press_edit.text() or 0.0)
        except (TypeError, ValueError):
            pass
        if self.settings.get("np") != self.np_spin.value():
            self.settings["np"] = self.np_spin.value()
            settings.save(self.settings)
        self.env["np"] = self.np_spin.value()

    def _update_estimate(self):
        if not self.structure:
            return
        self._read_form()
        e = est.estimate(self.structure["volume"], self.params.get("ecutwfc", 40),
                         self.params.get("nbnd", 8), 1)
        self.estimate_label.setText("≈ %s plane waves · peak ≈ %s of %s · estimated"
                                    % (format(e["plane_waves"], ","),
                                       est.fmt_bytes(e["peak_bytes"]),
                                       est.fmt_bytes(self.env["memory_bytes"])))

    def _rebuild(self):
        if not self.structure:
            return
        self._read_form()
        self._rescan_pseudos()
        p = dict(self.params)
        p["nat"] = len(self.structure["atoms"])
        p["ntyp"] = len(species(self.structure["atoms"]))
        try:
            self.steps = jobs.build(self.structure, p, self.job)
        except Exception as exc:
            self.steps = []
            self.input_view.setPlainText("cannot write this input:\n\n%s" % exc)
            return
        self.step_combo.blockSignals(True)
        self.step_combo.clear()
        for s in self.steps:
            self.step_combo.addItem("%s  ·  %s" % (s["name"], s["exe"]))
        self.step_combo.setCurrentIndex(0)
        self.step_combo.blockSignals(False)
        if self.steps:
            self.input_view.setPlainText(self.steps[0]["input"])
        self._update_estimate()

    def _on_job_changed(self, index):
        self.job = self.job_combo.itemData(index) or "scf"
        self._show_cell_controls(self.job == "vcr")
        self._rebuild()

    def _on_step_changed(self, index):
        if not (0 <= index < len(self.steps)):
            return
        step = self.steps[index]
        self.input_view.setPlainText(step["input"])
        if self.viewing and self.past and 0 <= index < len(self.past["steps"]):
            self.output_view.setPlainText(reopen.step_output_text(self.past["steps"][index]))

    # ---------------- running ------------------------------------------
    def _run(self):
        if not self.structure:
            QMessageBox.information(self, "PW Workbench", "Load a structure first.")
            return
        if self.run and self.run.status == "running":
            return
        self._apply_programs()
        self._rebuild()
        if not self.steps:
            missing = [el for el, f in (self.params.get("pseudos") or {}).items() if not f]
            if missing:
                pdir = self.params.get("pseudo_dir") or "(empty)"
                QMessageBox.warning(
                    self, "No pseudopotential",
                    "No pseudopotential file for %s in\n%s\n\n"
                    "The app looks for a file whose name starts with the element, "
                    "such as %s.pz-vbc.UPF or %s.pbe-n-kjpaw_psl.1.0.0.UPF, and it "
                    "does not care about the case of .UPF.\n\n"
                    "Put the file there, or point the Pseudos field at the folder that has it."
                    % (", ".join(missing), pdir, missing[0], missing[0]))
            else:
                QMessageBox.warning(self, "Cannot write this input",
                                    self.input_view.toPlainText()[:800])
            return
        self.run_cell_before = [list(row) for row in self.structure["cell"]]
        self.use_relaxed_btn.setVisible(False)
        self.save_relaxed_btn.setVisible(False)
        root = self.settings.get("run_root") or os.path.join(os.path.expanduser("~"),
                                                             "pw-workbench", "runs")
        try:
            os.makedirs(root, exist_ok=True)
            run_dir = new_run_dir(root)
        except OSError as exc:
            QMessageBox.critical(self, "Cannot make a run folder", "%s\n\n%s" % (root, exc))
            return
        env = dict(self.env)
        env["np"] = self.settings.get("np") or min(14, self.env["cores"])
        env["binaries"] = detect.find_binaries(self.settings)
        self._write_versions(run_dir)
        self.run = Run(run_dir, self.steps, env)
        self.log_off = 0
        self.output_view.clear()
        self.summary_view.clear()
        self.run_started = time.monotonic()
        self.run.start()
        self.run_btn.setText("Stop")
        self.run_btn.setToolTip("Stop this run")
        self.busy.setVisible(True)
        self.tabs.setCurrentIndex(TAB_OUTPUT)
        self._update_status("Running")
        self.timer.start()

    def _write_versions(self, run_dir):
        """What ran, with what, on what: the file a report is checked against."""
        lines = ["PW Workbench %s" % __version__,
                 "written   %s" % time.strftime("%Y-%m-%d %H:%M"),
                 "job       %s" % self.job,
                 "structure %s" % (self.structure.get("path") or ""),
                 "python    %s" % sys.version.split()[0],
                 "system    %s" % platform.platform(),
                 "quantum espresso  %s" % (self.env.get("version") or "unknown")]
        for name in ("pw.x", "bands.x", "dos.x", "projwfc.x"):
            lines.append("%-9s %s" % (name, self.env["binaries"].get(name) or "not found"))
        lines.append("%-9s %s" % ("mpirun", self.env.get("mpirun") or "not found"))
        if self.env.get("wrapper"):
            lines.append("%-9s %s" % ("through", self.env["wrapper"]))
        lines.append("%-9s -np %s" % ("cores", self.settings.get("np") or ""))
        lines.append("%-9s OMP_NUM_THREADS=1 (one thread per rank)" % "threads")
        for element, f in (self.params.get("pseudos") or {}).items():
            lines.append("%-9s %s  %s" % ("pseudo", element, f or "not found"))
        try:
            with open(os.path.join(run_dir, "versions.txt"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except OSError:
            pass

    def _on_primary(self):
        if self.viewing:
            return
        if self.run and self.run.status == "running":
            self._stop()
        else:
            self._run()

    @staticmethod
    def _clock(seconds):
        seconds = int(max(0, seconds))
        if seconds < 3600:
            return "%02d:%02d" % (seconds // 60, seconds % 60)
        return "%d:%02d:%02d" % (seconds // 3600, (seconds % 3600) // 60, seconds % 60)

    def _update_status(self, prefix):
        if not self.run_started:
            return
        step = (self.run.current if self.run else "") or ""
        where = self.run.root if self.run else ""
        self.statusBar().showMessage("%s %s · %s elapsed · %s"
                                     % (prefix, step, self._clock(time.monotonic() - self.run_started), where))

    def _stop(self):
        if self.run:
            self.run.stop()
            self.statusBar().showMessage("Stopping…")

    def _poll(self):
        if not self.run:
            self.timer.stop()
            return
        try:
            with open(self.run.log_path, encoding="utf-8", errors="replace") as fh:
                fh.seek(self.log_off)
                chunk = fh.read()
                self.log_off = fh.tell()
        except OSError:
            chunk = ""
        if chunk:
            # append without touching the pane's own cursor: a find bar may be
            # sitting on a match, and neither the caret nor the scroll may move
            at_end = QTextCursor(self.output_view.document())
            at_end.movePosition(QTextCursor.End)
            at_end.insertText(chunk)
            if not self._find_is_searching(self.output_view):
                sb = self.output_view.verticalScrollBar()
                sb.setValue(sb.maximum())
        if self.run.status != "running":
            self.timer.stop()
            self._finish()
            return
        self._update_status("Running")

    def _finish(self):
        self.run_btn.setText("Run")
        self.run_btn.setToolTip("")
        self.busy.setVisible(False)
        self.summary_view.setPlainText("\n".join(self._summary_rows()))
        relaxed = self.job == "vcr" and self._relaxed_structure() is not None
        self.use_relaxed_btn.setVisible(relaxed)
        self.save_relaxed_btn.setVisible(relaxed)
        self._plot()
        took = self._clock(time.monotonic() - self.run_started) if self.run_started else "00:00"
        if self.run.status == "done":
            self.tabs.setCurrentIndex(TAB_PLOT if self.job in ("bands", "dos", "pdos", "conv")
                                      else TAB_SUMMARY)
            self.statusBar().showMessage("Finished in %s · %s" % (took, self.run.root))
        elif self.run.status == "stopped":
            self.tabs.setCurrentIndex(TAB_OUTPUT)
            self.statusBar().showMessage("Stopped after %s by you · %s" % (took, self.run.root))
        else:
            self.tabs.setCurrentIndex(TAB_OUTPUT)
            self.statusBar().showMessage("Failed after %s · see the Output tab · %s" % (took, self.run.root))

    def _summary_rows(self):
        run = self.run
        if not run:
            return []
        header = [("run folder", run.root), ("status", run.status)]
        steps = []
        for name, info in run.results.items():
            try:
                steps.append((name, open(info["out"], encoding="utf-8", errors="replace").read()))
            except OSError:
                steps.append((name, ""))
        return summary.rows(steps, job=self.job,
                            conv_cutoffs=self.params.get("conv_cutoffs"),
                            natoms=len(self.structure["atoms"]) if self.structure else None,
                            header=header,
                            cell_before=getattr(self, "run_cell_before", None))

    # ---------------- find ---------------------------------------------
    def _find_bars(self):
        if not hasattr(self, "_bars"):
            self._bars = {}
        return self._bars

    def _find_bar(self, editor):
        bars = self._find_bars()
        if editor not in bars:
            bars[editor] = FindBar(editor)
        return bars[editor]

    def _find_is_searching(self, editor):
        bar = self._find_bars().get(editor)
        return bool(bar and bar.is_searching())

    def _find_target(self):
        """The text pane with the focus, or the current tab's text pane."""
        focused = QApplication.focusWidget()
        for editor in (self.input_view, self.output_view, self.summary_view):
            if focused is editor or (focused is not None and editor.isAncestorOf(focused)):
                return editor
        index = self.tabs.currentIndex()
        if index == TAB_INPUT:
            return self.input_view
        if index == TAB_OUTPUT:
            return self.output_view
        if index == TAB_SUMMARY:
            return self.summary_view
        return None

    def _find(self):
        editor = self._find_target()
        if editor is None:
            return
        bar = self._find_bar(editor)
        if bar.isVisible():
            bar.refocus()
            return
        for other in self._find_bars().values():
            if other is not bar and other.isVisible():
                other.close_find()
        bar.open_find()

    # ---------------- the cell a vc-relax ended with --------------------
    def _relaxed_structure(self):
        """The cell the last vc-relax run ended with, as a structure, or None."""
        if not self.run or self.job != "vcr":
            return None
        text = ""
        for _name, info in (self.run.results or {}).items():
            try:
                with open(info["out"], encoding="utf-8", errors="replace") as fh:
                    text += fh.read()
            except OSError:
                pass
        final = parse.parse_final_cell(text)
        if not final or not final.get("atoms"):
            return None
        st = {"cell": final["cell"], "atoms": final["atoms"],
              "path": (self.structure or {}).get("path") or "",
              "comment": "the cell this vc-relax ended with"}
        st["lattice"] = bravais(st["cell"])
        st["volume"] = cell_volume(st["cell"])
        return st

    def _use_relaxed_cell(self):
        st = self._relaxed_structure()
        if not st:
            self.statusBar().showMessage("No relaxed cell to use: this run printed no final coordinates.")
            return
        self._apply_edit(st, "relaxed cell from the vc-relax run · %d atoms" % len(st["atoms"]))
        from .structure import params_from_cell as _params
        a, b, c, al, be, ga = _params(st["cell"])
        self.statusBar().showMessage(
            "Structure now holds the relaxed cell: a b c = %.4f %.4f %.4f Å, angles %.2f %.2f %.2f, "
            "k-grid %s. Your file is untouched."
            % (a, b, c, al, be, ga, " ".join(str(v) for v in self.params["nk"])))

    def _save_relaxed_cell(self):
        st = self._relaxed_structure()
        if not st:
            self.statusBar().showMessage("No relaxed cell to save: this run printed no final coordinates.")
            return
        default = os.path.join(self.run.root if self.run else ".",
                               "%s_relaxed.xyz" % (self.params.get("prefix") or "pw"))
        path, _ = QFileDialog.getSaveFileName(self, "Save the relaxed cell", default,
                                              "structures (*.xyz *.cif);;xyz files (*.xyz);;"
                                              "CIF files (*.cif);;All files (*)")
        if not path:
            return
        cell = st["cell"]
        lines = ["%d" % len(st["atoms"]),
                 'Lattice="%s" Properties=species:S:1:pos:R:3 relaxed by PW Workbench vc-relax'
                 % " ".join("%.9f" % v for row in cell for v in row)]
        for sym, x, y, z in st["atoms"]:
            cart = [x * cell[0][i] + y * cell[1][i] + z * cell[2][i] for i in range(3)]
            lines.append("%-2s %.9f %.9f %.9f" % (sym, cart[0], cart[1], cart[2]))
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except OSError as exc:
            QMessageBox.critical(self, "Cannot write that file", str(exc))
            return
        self.statusBar().showMessage("Saved the relaxed cell to %s" % path)

    # ---------------- the primitive cell --------------------------------
    def _apply_edit(self, new_structure, note, tot_charge=0, tot_charge_note=""):
        """Show an edited cell as a view of the loaded one, keeping the original."""
        # an edit is work on the live form: a past run must not hold the window
        # read-only after the user has just taken something out of it
        if self.viewing:
            self._close_run()
        prefix = self.params.get("prefix")
        new = dict(new_structure)
        new["path"] = self.structure.get("path") or ""
        new["comment"] = self.structure.get("comment") or ""
        new["lattice"] = bravais(new["cell"])
        new["volume"] = cell_volume(new["cell"])
        self.structure = new
        self.edit_note = note
        self._apply_defaults()
        if prefix:
            self.params["prefix"] = prefix
        if tot_charge:
            self.params["tot_charge"] = int(tot_charge)
            self.params["tot_charge_note"] = tot_charge_note
        self._fill_form()
        self._rebuild()
        self.view.set_structure(new)
        self.undo_btn.setVisible(True)

    def _make_supercell(self):
        if not self.structure:
            self.statusBar().showMessage("Load a structure first.")
            return
        dialog = SupercellDialog(self.structure, self)
        if dialog.exec() != QDialog.Accepted:
            return
        repeats = dialog.repeats()
        before = len(self.structure["atoms"])
        new = editops.supercell(self.structure, repeats)
        self._apply_edit(new, "%d×%d×%d supercell: %d → %d atoms"
                         % (repeats[0], repeats[1], repeats[2], before, len(new["atoms"])))
        self.statusBar().showMessage(
            "Supercell %d×%d×%d: %d → %d atoms, volume %.2f → %.2f Å³, k-grid now %s. "
            "The file is untouched."
            % (repeats[0], repeats[1], repeats[2], before, len(new["atoms"]),
               self.full_structure["volume"], self.structure["volume"],
               " ".join(str(v) for v in self.params["nk"])))

    def _substitute(self):
        if not self.structure:
            self.statusBar().showMessage("Load a structure first.")
            return
        dialog = SubstituteDialog(self.structure, self)
        if dialog.exec() != QDialog.Accepted:
            return
        index, element = dialog.choice()
        new, before = editops.substitute(self.structure, index, element)
        charge, line = editops.charge_for_substitution(before, element,
                                                       dialog.keep_host_electrons())
        self._apply_edit(new, "%s substituted for %s at atom %d · %d atoms"
                         % (element, before, index + 1, len(new["atoms"])),
                         tot_charge=charge, tot_charge_note=line if charge else "")
        self.statusBar().showMessage(
            "%s for %s at atom %d · %d atoms · k-grid %s · %s"
            % (element, before, index + 1, len(new["atoms"]),
               " ".join(str(v) for v in self.params["nk"]), line))

    def _reduce_to_primitive(self):
        if not self.structure:
            self.statusBar().showMessage("Load a structure first.")
            return
        result, why = primitive_cell(self.structure)
        if not result:
            self.statusBar().showMessage(why)
            QMessageBox.information(self, "No reduction found", why)
            return
        dialog = ReduceDialog(self.structure, result, self)
        if dialog.exec() != QDialog.Accepted:
            self.statusBar().showMessage("Kept the cell as it was.")
            return
        self.reduction = result
        self._apply_edit(result["structure"],
                         "primitive cell: reduced from %d atoms (÷%d), same crystal"
                         % (result["atoms_before"], result["order"]))
        self.statusBar().showMessage(
            "Primitive cell: %d atoms → %d, volume %.2f → %.2f Å³ (÷%d). The file is untouched."
            % (result["atoms_before"], result["atoms_after"], result["volume_before"],
               result["volume_after"], result["order"]))

    def _undo_reduction(self):
        if not self.full_structure:
            return
        self.structure = self.full_structure
        self.reduction = None
        self.edit_note = None
        self.undo_btn.setVisible(False)
        self._apply_defaults()
        self._fill_form()
        self._rebuild()
        self.view.set_structure(self.structure)
        self.statusBar().showMessage("Back to the cell as it was loaded: %d atoms."
                                     % len(self.structure["atoms"]))

    # ---------------- the View tab's background ------------------------
    def _current_background(self):
        return QColor(self.settings.get("view_background") or "#ffffff")

    def _on_background_changed(self, _index):
        value = self.bg_combo.currentData()
        if value is None:                      # Custom…: ask for a colour
            colour = QColorDialog.getColor(self._current_background(), self,
                                           "View background")
            if not colour.isValid():
                self._select_background(self._current_background())
                return
            value = colour.name()
        self._apply_background(value, remember=True)

    def _apply_background(self, value, remember=False):
        self.view.set_background(QColor(value))
        self.settings["view_background"] = value
        if remember:
            settings.save(self.settings)
        self._select_background(QColor(value))

    def _select_background(self, colour):
        """Keep the control showing the colour that is actually behind the cell."""
        for i in range(self.bg_combo.count()):
            data = self.bg_combo.itemData(i)
            if data and QColor(data) == colour:
                break
        else:
            i = self.bg_combo.count() - 1      # Custom…
        self.bg_combo.blockSignals(True)
        self.bg_combo.setCurrentIndex(i)
        self.bg_combo.blockSignals(False)

    def _save_view(self):
        if not self.structure:
            QMessageBox.information(self, "PW Workbench", "Load a structure first.")
            return
        default = os.path.join(os.path.expanduser("~"),
                               "%s_view.png" % (self.params.get("prefix") or "structure"))
        path, _ = QFileDialog.getSaveFileName(self, "Save the view", default, "PNG image (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if self.view.render_image().save(path, "PNG"):
            self.statusBar().showMessage("Saved the view: %s" % path)
        else:
            QMessageBox.warning(self, "Could not save", "The image could not be written to\n%s" % path)

    def _save_report(self):
        if not self.run:
            QMessageBox.information(self, "PW Workbench", "Nothing has run yet.")
            return
        p = self.params
        header = [("Job type", self.job),
                  ("Structure", self.structure.get("path", "")),
                  ("Lattice", self.structure.get("lattice", "")),
                  ("Prefix", p.get("prefix", "")),
                  ("Cutoffs", "%.1f / %.1f Ry" % (p.get("ecutwfc", 0), p.get("ecutrho", 0))),
                  ("k-grid", " ".join(str(x) for x in p.get("nk", []))),
                  ("Pseudopotentials", ", ".join("%s %s" % (k, v) for k, v in (p.get("pseudos") or {}).items())),
                  ("Quantum ESPRESSO", "%s  %s" % (self.env.get("version") or "unknown",
                                                   self.env["binaries"].get("pw.x") or "")),
                  ("Cores", str(self.settings.get("np"))),
                  ("Written", time.strftime("%Y-%m-%d %H:%M"))]
        outs = []
        for s in self.run.steps:
            f = os.path.join(self.run.root, s["name"] + ".out")
            if os.path.exists(f):
                outs.append((s["name"] + ".out", open(f, encoding="utf-8", errors="replace").read()))
        default = os.path.join(self.run.root, "%s_report.txt" % (p.get("prefix") or "pw"))
        path, _ = QFileDialog.getSaveFileName(self, "Save report", default, "text (*.txt)")
        if not path:
            return
        report.write(path, header, self._summary_rows(), outs)
        self.statusBar().showMessage("Report written: %s" % path)

    # ---------------- plots --------------------------------------------
    def _fermi(self):
        if not self.run:
            return 0.0
        for s in self.run.steps:
            f = os.path.join(self.run.root, s["name"] + ".out")
            if not os.path.exists(f):
                continue
            r = parse.parse_out(open(f, encoding="utf-8", errors="replace").read())
            if "fermi_ev" in r:
                return r["fermi_ev"]
            if "homo_ev" in r:
                return r["homo_ev"]
        return 0.0

    def _plot(self):
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        if not self.run:
            plot_qt._empty(ax, "nothing has run yet")
        elif self.job == "bands":
            f = os.path.join(self.run.root, "%s.bands.gnu" % self.params.get("prefix", "pw"))
            bands = parse.parse_bands(f)
            n = self.params.get("path_npts", 30)
            labs = self.params.get("path_labels", [])
            if bands:
                idx, acc = [], 0
                for i in range(len(labs)):
                    idx.append(acc)
                    acc += n if i < len(labs) - 1 else 1
                plot_qt.draw_bands(ax, bands, self._fermi(), labs, idx)
            else:
                # bands.x wrote no .gnu file: use the eigenvalues pw.x printed
                text = ""
                for s in self.run.steps:
                    p = os.path.join(self.run.root, s["name"] + ".out")
                    try:
                        with open(p, encoding="utf-8", errors="replace") as fh:
                            text += fh.read()
                    except OSError:
                        pass
                bands = parse.bands_from_eigenvalues(parse.parse_eigenvalues(text))
                if bands:
                    idx = [i * n for i in range(len(labs))] if labs else []
                    plot_qt.draw_bands(ax, bands, self._fermi(), labs, idx)
                    ax.set_title("from the eigenvalues in the run's output: bands.x wrote "
                                 "no .gnu file", fontsize=8)
                else:
                    plot_qt._empty(ax, "no band data in this run")
        elif self.job == "conv":
            energies = []
            for s in self.run.steps:
                f = os.path.join(self.run.root, s["name"] + ".out")
                if os.path.exists(f):
                    r = parse.parse_out(open(f, encoding="utf-8", errors="replace").read())
                    energies.append(r.get("energy_ry", 0.0))
            plot_qt.draw_conv(ax, self.params.get("conv_cutoffs") or [], energies)
        elif self.job in ("dos", "pdos"):
            base = self.params.get("prefix", "pw")
            if self.job == "pdos":
                xs, tot, proj = parse.parse_pdos_tot(
                    os.path.join(self.run.root, "%s.pdos.pdos_tot" % base))
                plot_qt.draw_dos(ax, xs, tot, self._fermi(), proj, "total PDOS")
            else:
                xs, ys = parse.parse_dos(os.path.join(self.run.root, "%s.dos" % base))
                plot_qt.draw_dos(ax, xs, ys, self._fermi())
        else:
            plot_qt._empty(ax, "no plot for this job type")
        self.figure.tight_layout()
        self.canvas.draw_idle()


def run():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("PW Workbench")
    if app.style().objectName().lower() not in ("windows", "windowsvista", "macos"):
        app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    return app.exec()
