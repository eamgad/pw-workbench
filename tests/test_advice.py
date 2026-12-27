"""The three pieces of advice the app gives about cost: cutoffs, centring, threads."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from pw_workbench.app_qt import cutoff_kind, cutoff_ratio       # noqa: E402  (needs Qt)
except Exception as exc:                                            # noqa: BLE001
    print("skipped: Qt is not available here (%s)" % exc)
    sys.exit(0)
from pw_workbench.reduce import translations                        # noqa: E402
from pw_workbench.runner import child_environment                   # noqa: E402

A = 5.43


def si8():
    cell = [[A, 0, 0], [0, A, 0], [0, 0, A]]
    atoms = []
    for t in ((0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)):
        for s in ((0, 0, 0), (.25, .25, .25)):
            atoms.append(("Si", t[0] + s[0], t[1] + s[1], t[2] + s[2]))
    return {"cell": cell, "atoms": atoms}


def main():
    # the ratio comes from the pseudopotential type, and QE checks exactly this
    assert cutoff_ratio(["NC"]) == 4.0
    assert cutoff_ratio(["US"]) == 8.0
    assert cutoff_ratio(["PAW"]) == 12.0
    assert cutoff_ratio([]) == 4.0
    assert cutoff_kind(["NC"]) == "norm-conserving"
    assert cutoff_kind(["US"]) == "ultrasoft"
    assert cutoff_kind(["PAW"]) == "PAW"
    assert cutoff_kind([]) == "unknown"

    # a cell that repeats itself is visible before the run, not only in QE's output
    cell8 = si8()
    assert len(translations(cell8["cell"], cell8["atoms"])) == 4, "the cubic cell repeats four times"
    primitive = {"cell": [[0, A / 2, A / 2], [A / 2, 0, A / 2], [A / 2, A / 2, 0]],
                 "atoms": [("Si", 0, 0, 0), ("Si", .25, .25, .25)]}
    assert len(translations(primitive["cell"], primitive["atoms"])) == 1, "the primitive cell does not"

    # one thread per rank, and the Fortran buffering that keeps the output live
    env = child_environment({})
    assert env["OMP_NUM_THREADS"] == "1", env["OMP_NUM_THREADS"]
    assert env["MKL_NUM_THREADS"] == "1" and env["OPENBLAS_NUM_THREADS"] == "1"
    assert env["FORT_BUFFERED"] == "false" and env["GFORTRAN_UNBUFFERED_ALL"] == "y"
    # and it can be overridden deliberately
    os.environ["PW_WORKBENCH_OMP_THREADS"] = "4"
    try:
        assert child_environment({})["OMP_NUM_THREADS"] == "4"
    finally:
        del os.environ["PW_WORKBENCH_OMP_THREADS"]
    print("advice checks passed: ratio 4/8/12 by type, centring seen on the 8-atom cell "
          "and not on the primitive one, OMP_NUM_THREADS=1 by default")


main()
