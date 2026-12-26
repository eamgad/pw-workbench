"""vc-relax: the input it writes, and what it reports when the run comes back.

Pure Python: no Qt, so CI runs it.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import jobs, parse, summary                      # noqa: E402
from pw_workbench.inputs import vc_relax                            # noqa: E402
from pw_workbench.structure import cell_volume, params_from_cell     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
A = 5.43


def si8():
    cell = [[A, 0, 0], [0, A, 0], [0, 0, A]]
    atoms = []
    for t in ((0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)):
        for s in ((0, 0, 0), (.25, .25, .25)):
            atoms.append(("Si", t[0] + s[0], t[1] + s[1], t[2] + s[2]))
    return {"cell": cell, "atoms": atoms, "path": "Si conventional"}


PARAMS = {"prefix": "si8", "pseudo_dir": "/tmp", "nat": 8, "ntyp": 1,
          "ecutwfc": 40.0, "ecutrho": 320.0, "occupations": "fixed", "nbnd": 20,
          "conv_thr": 1e-8, "etot_conv_thr": 1e-5, "forc_conv_thr": 1e-4, "nstep": 100,
          "nk": [7, 7, 7], "pseudos": {"Si": "Si.pz-vbc.UPF"},
          "cell_dofree": "all", "press": 0.0}


def main():
    st = si8()
    text = vc_relax(st, PARAMS)
    for must in ("calculation  = 'vc-relax'",
                 "&IONS", "ion_dynamics = 'bfgs'", "&CELL",
                 "cell_dynamics = 'bfgs'", "press         = 0.0000",
                 "cell_dofree   = 'all'",
                 "nat          = 8", "CELL_PARAMETERS angstrom",
                 "ATOMIC_POSITIONS crystal", "K_POINTS automatic"):
        assert must in text, must
    assert text.index("&IONS") < text.index("&CELL") < text.index("ATOMIC_SPECIES")

    # the alternatives he can pick, and a pressure other than zero
    other = dict(PARAMS, cell_dofree="xyz", press=12.5)
    assert "cell_dofree   = 'xyz'" in vc_relax(st, other)
    assert "press         = 12.5000" in vc_relax(st, other)

    # one step, run by pw.x
    steps = jobs.build(st, PARAMS, "vcr")
    assert len(steps) == 1 and steps[0]["exe"] == "pw.x", steps
    assert steps[0]["name"] == "01_vcr", steps[0]["name"]
    assert "'vc-relax'" in steps[0]["input"]

    # the order he reads in the list, and the default he gets
    assert jobs.ORDER == ["relax", "vcr", "scf", "dos", "bands", "pdos", "conv"], jobs.ORDER
    assert sorted(jobs.ORDER) == sorted(jobs.JOBS), "every job appears exactly once"

    # the existing job types are untouched
    assert jobs.JOBS["scf"]["steps"] == ["scf"]
    assert len(jobs.build(st, PARAMS, "scf")) == 1
    assert jobs.build(st, PARAMS, "scf")[0]["name"] == "01_scf"

    # what a finished vc-relax looks like when it comes back
    out = open(os.path.join(HERE, "fixtures", "vcrelax.out"), encoding="utf-8").read()
    final = parse.parse_final_cell(out)
    assert final is not None
    a, b, c, al, be, ga = params_from_cell(final["cell"])
    assert abs(a - 5.4012) < 1e-4 and abs(b - a) < 1e-6 and abs(c - a) < 1e-6, (a, b, c)
    assert abs(al - 90) < 1e-6 and abs(be - 90) < 1e-6 and abs(ga - 90) < 1e-6
    assert len(final["atoms"]) == 8, len(final["atoms"])
    assert abs(final["volume_ang3"] - 157.55) < 0.01
    stress = parse.parse_stress(out)
    assert abs(stress["pressure_kbar"] + 0.31) < 1e-9, stress["pressure_kbar"]
    assert len(stress["kbar"]) == 3 and len(stress["kbar"][0]) == 3

    rows = "\n".join(summary.vc_relax_rows(out, st["cell"]))
    for must in ("relaxed a, b, c     5.4012", "relaxed angles      90.00",
                 "volume              160.10 → 157.57", "(-1.58 %)",
                 "pressure            -0.31 kbar", "stress x", "cell relaxed        yes, 2 BFGS steps"):
        assert must in rows, (must, rows)

    # a run that did not converge the cell says so instead of showing the last cell as the answer
    broken = out.replace("     bfgs converged in   3 scf cycles and   2 bfgs steps\n", "")
    rows2 = "\n".join(summary.vc_relax_rows(broken, st["cell"]))
    assert "cell relaxed        NO" in rows2, rows2
    assert "not the answer" in rows2

    # a run with no final coordinates at all
    rows3 = "\n".join(summary.vc_relax_rows(out.split("Begin final coordinates")[0], st["cell"]))
    assert "none: this run printed no final coordinates" in rows3, rows3
    print("vc-relax checks passed: input cards, one step, relaxed cell 5.4012 Å, "
          "volume 160.10 -> 157.57 Å³ (-1.58 %), pressure -0.31 kbar, "
          "and a plain NO when the cell did not converge")


main()
