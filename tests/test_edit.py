"""Supercell, substitution, and the electron count that comes with it.

Pure Python: no Qt, so CI runs it.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench.edit import (FORMATION_WARNING, charge_for_substitution,   # noqa: E402
                               substitute, supercell, valence_electrons)
from pw_workbench.inputs import scf                                          # noqa: E402
from pw_workbench.structure import VALENCE, default_k_grid, species          # noqa: E402

A = 5.43


def si8():
    cell = [[A, 0, 0], [0, A, 0], [0, 0, A]]
    atoms = []
    for t in ((0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)):
        for s in ((0, 0, 0), (.25, .25, .25)):
            atoms.append(("Si", t[0] + s[0], t[1] + s[1], t[2] + s[2]))
    return {"cell": cell, "atoms": atoms, "path": "Si conventional"}


def main():
    st = si8()
    assert len(st["atoms"]) == 8

    # a 2x2x2 supercell of the 8-atom cell: 64 atoms, eight times the volume
    big = supercell(st, (2, 2, 2))
    assert len(big["atoms"]) == 64, len(big["atoms"])
    assert abs(big["cell"][0][0] - 2 * A) < 1e-9, big["cell"]
    volume = lambda s: abs(s["cell"][0][0] * (s["cell"][1][1] * s["cell"][2][2]))
    assert abs(volume(big) / volume(st) - 8) < 1e-9
    # the original is untouched: this is a view, not an edit
    assert len(st["atoms"]) == 8 and abs(volume(st) - A ** 3) < 1e-9
    # every atom of the big cell is in it, once
    assert all(0.0 <= v < 1.0 for _, *xyz in big["atoms"] for v in xyz)

    # the k-grid follows the cell: dense for the cubic cell, coarse for 64 atoms
    assert default_k_grid(st) == [7, 7, 7], default_k_grid(st)
    assert default_k_grid(big) == [2, 2, 2], default_k_grid(big)

    # one substitution, in the same site
    doped, before = substitute(big, 0, "P")
    assert before == "Si"
    assert doped["atoms"][0][0] == "P"
    assert doped["atoms"][0][1:] == big["atoms"][0][1:], "the site must not move"
    assert doped["cell"] == big["cell"], "the lattice must not move"
    counts = {}
    for sym, *_ in doped["atoms"]:
        counts[sym] = counts.get(sym, 0) + 1
    assert counts == {"P": 1, "Si": 63}, counts
    assert len(doped["atoms"]) == 64
    assert big["atoms"][0][0] == "Si", "the cell we came from is untouched"

    # the electron count, and what tot_charge has to be
    assert VALENCE["P"] == 5 and VALENCE["Si"] == 4
    assert valence_electrons(doped["atoms"]) == valence_electrons(big["atoms"]) + 1
    charge, line = charge_for_substitution("Si", "P")
    assert charge == 1, charge
    assert "tot_charge = +1" in line and "compensating background" in line, line
    neutral, line2 = charge_for_substitution("Si", "P", keep_host_electrons=False)
    assert neutral == 0 and "tot_charge = 0" in line2, line2
    assert charge_for_substitution("Si", "Ge")[0] == 0, "same valence means no charge"
    assert charge_for_substitution("Si", "B")[0] == -1, "B has one valence electron fewer"
    assert "formation energy" in FORMATION_WARNING

    # what actually reaches the input file
    params = {"prefix": "si", "pseudo_dir": "/tmp", "nat": 64, "ntyp": 2,
              "ecutwfc": 40.0, "ecutrho": 320.0, "occupations": "fixed",
              "nbnd": 132, "conv_thr": 1e-8, "etot_conv_thr": 1e-5,
              "forc_conv_thr": 1e-4, "nstep": 100,
              "pseudos": {"Si": "Si.pz-vbc.UPF", "P": "P.pz-vbc.UPF"},
              "nk": default_k_grid(doped), "tot_charge": charge, "tot_charge_note": line}
    text = scf(doped, params)
    assert "tot_charge   = +1" in text, text[:400]
    assert "K_POINTS automatic\n  2 2 2 0 0 0" in text, "the k-grid must follow the cell"
    assert text.splitlines()[0].startswith("! tot_charge = +1"), text.splitlines()[0]
    assert "nat          = 64" in text
    assert "P" in species(doped["atoms"]) and "Si" in species(doped["atoms"])

    # and without a substitution there is no tot_charge card at all
    plain = dict(params)
    plain.pop("tot_charge"); plain.pop("tot_charge_note")
    assert "tot_charge" not in scf(st, plain)
    print("edit checks passed: 8 -> 64 atoms, k-grid 7 7 7 -> 2 2 2, "
          "P for Si gives tot_charge +1 and the note reaches the input")


main()
