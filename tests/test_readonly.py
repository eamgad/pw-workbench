"""A past run must not hold the window read-only once something is taken out of it.

The trap this locks down: opening a run folder disables Run on purpose, and
"Use the relaxed cell" used to leave that state in place, so the cell was in the
form and Run stayed grey. Qt is needed, so this skips where PySide6 is absent.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except Exception as exc:                                   # noqa: BLE001
    print("skipped: Qt is not available here (%s)" % exc)
    sys.exit(0)

from pw_workbench import inputs, jobs, reopen, settings        # noqa: E402
from pw_workbench.app_qt import MainWindow                     # noqa: E402
from pw_workbench.example import SI_EXAMPLE                    # noqa: E402
from pw_workbench.parse import _inverse                        # noqa: E402
from pw_workbench.structure import params_from_cell            # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def silicon():
    st = {"cell": [list(row) for row in SI_EXAMPLE["cell"]],
          "atoms": [tuple(a) for a in SI_EXAMPLE["atoms"]],
          "comment": SI_EXAMPLE["comment"], "path": "built-in silicon example"}
    inv = _inverse(st["cell"])
    st["atoms"] = [(s, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3)) for i in range(3)])
                   for s, x, y, z in st["atoms"]]
    return st


def main():
    root = tempfile.mkdtemp(prefix="pw-ro-")
    try:
        st = silicon()
        folder = os.path.join(root, "2026-12-27_0157_00")
        os.makedirs(folder)
        p = {"nat": len(st["atoms"]), "ntyp": 1, "ecutwfc": 40.0, "ecutrho": 160.0,
             "occupations": "fixed", "nbnd": 20, "nk": [7, 7, 7], "prefix": "si8",
             "pseudo_dir": "/tmp/pseudos", "pseudos": {"Si": "Si.pz-vbc.UPF"},
             "conv_thr": 1e-8, "nstep": 100, "etot_conv_thr": 1e-5, "forc_conv_thr": 1e-4,
             "cell_dofree": "all", "press": 0.0}
        for step in jobs.build(st, p, "vcr"):
            with open(os.path.join(folder, step["name"] + ".in"), "w") as fh:
                fh.write(step["input"])
            shutil.copy(os.path.join(HERE, "fixtures", "vcrelax.out"),
                        os.path.join(folder, step["name"] + ".out"))
        with open(os.path.join(folder, "versions.txt"), "w") as fh:
            fh.write("job       vcr\n")

        conf = settings.load()
        conf["run_root"] = root
        settings.save(conf)

        app = QApplication.instance() or QApplication([])
        win = MainWindow()
        win.resize(1200, 800)
        win.show()
        app.processEvents()

        info = reopen.scan(root)[0]
        win._open_run(info)
        app.processEvents()
        assert win.viewing, "opening a run should be read-only"
        assert not win.run_btn.isEnabled(), "Run should be off while viewing a past run"
        assert win.viewing_bar.isVisible(), "the read-only banner should be showing"
        assert win.use_relaxed_btn.isVisible(), "a vc-relax run should offer its relaxed cell"
        print("opened the past run: read-only, Run off, banner up, relaxed cell offered")

        win._use_relaxed_cell()
        app.processEvents()
        assert not win.viewing, "still read-only after taking the relaxed cell"
        assert win.run_btn.isEnabled(), "Run is still disabled after taking the relaxed cell"
        assert not win.viewing_bar.isVisible(), "the read-only banner is still up"
        a = params_from_cell(win.structure["cell"])[0]
        assert abs(a - 5.4012) < 0.003, "the relaxed cell did not land: a = %.4f" % a
        assert win.steps, "the input was not rebuilt for the live window"
        assert "CELL_PARAMETERS" in win.input_view.toPlainText(), "the Input tab is empty"
        print("after Use the relaxed cell: live again, Run on, a = %.4f, input rebuilt" % a)

        # every other edit button reaches the same place, through _apply_edit
        win._open_run(info)
        app.processEvents()
        assert not win.run_btn.isEnabled()
        win._apply_edit(win.structure, "a test edit")
        app.processEvents()
        assert not win.viewing and win.run_btn.isEnabled(), "an edit left the window read-only"
        print("any edit from a past run: also leaves the window live")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("read-only checks passed")


if __name__ == "__main__":
    main()
