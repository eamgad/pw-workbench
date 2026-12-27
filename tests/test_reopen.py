"""Opening a run folder again: what it holds, and that opening it writes nothing.

The window calls these functions; the checks here are the ones that matter
without a display -- the cell rebuilt from the input, the status of a run that
never finished, and the promise that a past folder is only ever read.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import inputs, jobs, reopen                      # noqa: E402
from pw_workbench.parse import _inverse                            # noqa: E402
from pw_workbench.structure import cell_volume, params_from_cell      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
from pw_workbench.example import SI_EXAMPLE                          # noqa: E402


def silicon():
    """The built-in example, as the window holds it: fractional positions, angstrom cell."""
    st = {"cell": [list(row) for row in SI_EXAMPLE["cell"]],
          "atoms": [tuple(a) for a in SI_EXAMPLE["atoms"]],
          "comment": SI_EXAMPLE["comment"], "path": "built-in silicon example"}
    inv = _inverse(st["cell"])
    st["atoms"] = [(s, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3)) for i in range(3)])
                   for s, x, y, z in st["atoms"]]
    return st


def params(st, **over):
    p = {"nat": len(st["atoms"]), "ntyp": 1, "ecutwfc": 40.0, "ecutrho": 160.0,
         "occupations": "fixed", "nbnd": 20, "nk": [7, 7, 7], "prefix": "si8",
         "pseudo_dir": "/tmp/pseudos", "pseudos": {"Si": "Si.pz-vbc.UPF"},
         "conv_thr": 1e-8, "nstep": 100, "etot_conv_thr": 1e-5, "forc_conv_thr": 1e-4,
         "cell_dofree": "all", "press": 0.0, "conv_cutoffs": [30, 40, 50, 60, 70],
         "path_labels": ["L", "G", "X"], "path_npts": 20,
         "path_points": [(0.5, 0.5, 0.5), (0.0, 0.0, 0.0), (0.5, 0.0, 0.5)]}
    p.update(over)
    return p


def make_run(root, name, st, job, p, fixture=None, steps_to_write=None, versions=""):
    folder = os.path.join(root, name)
    os.makedirs(folder)
    steps = jobs.build(st, p, job)
    for i, step in enumerate(steps):
        with open(os.path.join(folder, step["name"] + ".in"), "w") as fh:
            fh.write(step["input"])
        if fixture and (steps_to_write is None or i < steps_to_write):
            shutil.copy(os.path.join(FIX, fixture), os.path.join(folder, step["name"] + ".out"))
    if versions:
        with open(os.path.join(folder, "versions.txt"), "w") as fh:
            fh.write(versions)
    return folder, steps


def main():
    root = tempfile.mkdtemp(prefix="pw-runs-")
    try:
        st = silicon()

        # --- the cell comes back out of the input file, exactly
        text = inputs.scf(st, params(st), "scf")
        back, cards = reopen.structure_from_input(text, "01_scf.in")
        assert len(back["atoms"]) == len(st["atoms"]), "atom count changed"
        for a, b in zip(st["atoms"], back["atoms"]):
            assert a[0] == b[0], "element changed: %s -> %s" % (a[0], b[0])
            assert max(abs(a[i] - b[i]) for i in (1, 2, 3)) < 1e-7, "positions changed"
        for i in range(3):
            for j in range(3):
                assert abs(st["cell"][i][j] - back["cell"][i][j]) < 1e-7, "cell changed"
        assert abs(back["volume"] - cell_volume(st["cell"])) < 1e-6, "volume"
        assert "rebuilt from the input" in back["path"], "the label must say it is rebuilt"
        assert cards["kpoints"]["grid"] == [7, 7, 7], "k-grid: %r" % (cards["kpoints"],)
        print("input round trip: 8 atoms, cell and positions unchanged, k-grid 7 7 7")

        # --- an input written with celldm() instead of CELL_PARAMETERS
        hexin = """
&CONTROL
  calculation = 'scf', prefix = 'zno'
/
&SYSTEM
  ibrav = 4, celldm(1) = 6.1266, celldm(3) = 1.6330, nat = 2, ntyp = 2
/
ATOMIC_POSITIONS crystal
  Zn 0.333333 0.666667 0.0
  O  0.333333 0.666667 0.3819
K_POINTS automatic
  4 4 2 0 0 0
"""
        hx, hc = reopen.structure_from_input(hexin, "zno.in")
        a, b, c, al, be, ga = params_from_cell(hx["cell"])
        assert abs(a - 3.242) < 0.01 and abs(b - 3.242) < 0.01, "hexagonal a: %.4f %.4f" % (a, b)
        assert abs(c - 5.294) < 0.01, "c/a ratio not applied: c = %.4f" % c
        assert abs(ga - 120.0) < 0.5, "gamma: %.2f" % ga
        assert hx["lattice"] == "hexagonal", hx["lattice"]
        assert len(hx["atoms"]) == 2, "atoms from crystal positions"
        print("celldm + ibrav 4: a = %.3f, c = %.3f, gamma = %.1f, hexagonal" % (a, c, ga))

        # --- an input that names no cell must say so, not invent one
        try:
            reopen.structure_from_input("&SYSTEM\n ibrav = 0\n/\n", "bad.in")
        except ValueError as exc:
            assert "CELL_PARAMETERS" in str(exc), str(exc)
        else:
            raise AssertionError("an input with no cell was rebuilt anyway")
        print("no cell in the input: refused with a reason")

        # --- three run folders: finished, vc-relax, and one that stopped
        make_run(root, "2026-12-24_0902_17", st, "bands", params(st), "scf_insulator.out",
                 steps_to_write=1, versions="job       bands\nstructure /tmp/si8.xyz\n")
        make_run(root, "2026-12-25_1544_08", st, "vcr", params(st), "vcrelax.out",
                 versions="job       vcr\n")
        p_run, _ = make_run(root, "2026-12-26_2210_33", st, "scf", params(st, prefix="P"),
                            "scf_insulator.out", versions="job       scf\n")

        runs = reopen.scan(root)
        assert [r["name"] for r in runs] == ["2026-12-26_2210_33", "2026-12-25_1544_08",
                                            "2026-12-24_0902_17"], "not newest first: %r" % (
            [r["name"] for r in runs],)
        newest = runs[0]
        assert newest["job"] == "scf" and newest["job_label"] == "SCF", newest["job"]
        assert newest["prefix"] == "P", newest["prefix"]
        assert newest["status"] == "finished", newest["status"]
        assert "converged in" in newest["detail"], newest["detail"]
        assert newest["when_text"] == "2026-12-26 22:10", newest["when_text"]
        assert runs[1]["job"] == "vcr", runs[1]["job"]
        assert runs[2]["status"] == "unfinished", runs[2]["status"]
        assert "02_bands.out" in runs[2]["detail"], runs[2]["detail"]
        print("scan: newest first, job/prefix/status per folder, 3 runs")

        # --- a step with no output says which step, not an empty pane
        stopped = runs[2]["steps"]
        assert stopped[0]["has_out"] and not stopped[1]["has_out"], "which step has output"
        note = reopen.step_output_text(stopped[1])
        assert "no output for 02_bands" in note, note[:80]
        assert "02_bands.out was never written" in note, note[:120]
        assert "JOB DONE" in reopen.step_output_text(stopped[0]), "the finished step's own output"
        print("missing output: names the step, says the file was never written")

        # --- a truncated output is flagged rather than read as an answer
        cut = os.path.join(root, "2026-12-23_1010_00")
        os.makedirs(cut)
        with open(os.path.join(cut, "01_scf.in"), "w") as fh:
            fh.write(inputs.scf(st, params(st), "scf"))
        full = open(os.path.join(FIX, "scf_insulator.out"), encoding="utf-8").read()
        with open(os.path.join(cut, "01_scf.out"), "w") as fh:
            fh.write(full.split("JOB DONE")[0])
        d = reopen.describe(cut)
        assert d["status"] == "unfinished", d["status"]
        assert "JOB DONE" in d["detail"], d["detail"]
        assert "without JOB DONE" in reopen.step_output_text(d["steps"][0])
        print("truncated output: status unfinished, the pane says it ends without JOB DONE")

        # --- the parameters a run used come back for reuse
        p_again = reopen.params_from(newest)
        assert p_again["prefix"] == "P", p_again["prefix"]
        assert p_again["ecutwfc"] == 40.0 and p_again["ecutrho"] == 160.0, p_again
        assert p_again["nk"] == [7, 7, 7], p_again["nk"]
        assert p_again["conv_thr"] == 1e-8, "conv_thr missing: the input would not rebuild"
        rebuilt = inputs.scf(back, dict(p_again, nat=8, ntyp=1,
                                        pseudos={"Si": "Si.pz-vbc.UPF"}), "scf")
        assert "conv_thr" in rebuilt and "K_POINTS automatic" in rebuilt
        print("params for reuse: prefix, cutoffs, k-grid, conv_thr, and it writes an input again")

        # --- opening a folder writes nothing into it
        before = {}
        for dirpath, _dirs, files in os.walk(p_run):
            for f in files:
                full_path = os.path.join(dirpath, f)
                before[full_path] = (os.path.getsize(full_path),
                                     os.path.getmtime(full_path))
        info = reopen.describe(p_run)
        reopen.structure_from_input(info["steps"][0]["input"], info["steps"][0]["in"])
        reopen.step_output_text(info["steps"][0])
        reopen.params_from(info)
        reopen.PastRun(info)
        after = {}
        for dirpath, _dirs, files in os.walk(p_run):
            for f in files:
                full_path = os.path.join(dirpath, f)
                after[full_path] = (os.path.getsize(full_path), os.path.getmtime(full_path))
        assert before == after, "opening the folder changed it: %r" % (
            set(before) ^ set(after) or "contents differ",)
        print("read-only: %d files in the folder, none created, changed or touched" % len(before))

        # --- a folder that is not a run at all does not stop the list
        os.makedirs(os.path.join(root, "not-a-run"))
        with open(os.path.join(root, "not-a-run", "notes.txt"), "w") as fh:
            fh.write("scratch\n")
        names = [r["name"] for r in reopen.scan(root)]
        assert "not-a-run" in names, names
        bad = [r for r in reopen.scan(root) if r["name"] == "not-a-run"][0]
        assert bad["status"] == "no input files", bad["status"]
        assert len(reopen.scan(os.path.join(root, "does-not-exist"))) == 0
        print("a folder with no inputs: listed as 'no input files', and a missing root gives []")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("reopen checks passed")


if __name__ == "__main__":
    main()
