"""Reducing a cell to its primitive cell: the four cases that matter.

Pure Python, no Qt: this one runs in CI as well.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench.reduce import TOLERANCE, primitive_cell, translations   # noqa: E402
from pw_workbench.structure import bravais                                # noqa: E402

A = 5.43


def si_conventional():
    """Diamond silicon in the 8-atom cubic cell, the one he loaded."""
    cell = [[A, 0, 0], [0, A, 0], [0, 0, A]]
    atoms = []
    for t in ((0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)):
        for s in ((0, 0, 0), (.25, .25, .25)):
            atoms.append(("Si", t[0] + s[0], t[1] + s[1], t[2] + s[2]))
    return {"cell": cell, "atoms": atoms, "path": "Si conventional"}


def si_primitive():
    half = A / 2
    return {"cell": [[0, half, half], [half, 0, half], [half, half, 0]],
            "atoms": [("Si", 0, 0, 0), ("Si", .25, .25, .25)], "path": "Si primitive"}


def supercell(structure, n):
    cell = [[v * n for v in row] for row in structure["cell"]]
    atoms = []
    for i in range(n):
        for j in range(n):
            for k in range(n):
                for sym, x, y, z in structure["atoms"]:
                    atoms.append((sym, (x + i) / n, (y + j) / n, (z + k) / n))
    return {"cell": cell, "atoms": atoms, "path": "supercell %dx%dx%d" % (n, n, n)}


def zno_wurtzite():
    a, c = 3.25, 5.207
    u = 0.375
    cell = [[a, 0, 0], [-a / 2, a * math.sqrt(3) / 2, 0], [0, 0, c]]
    return {"cell": cell,
            "atoms": [("Zn", 1 / 3.0, 2 / 3.0, 0.0), ("Zn", 2 / 3.0, 1 / 3.0, .5),
                      ("O", 1 / 3.0, 2 / 3.0, u), ("O", 2 / 3.0, 1 / 3.0, .5 + u)],
            "path": "ZnO wurtzite"}


def distorted():
    structure = si_conventional()
    atoms = list(structure["atoms"])
    sym, x, y, z = atoms[3]
    atoms[3] = (sym, x + 0.07, y, z)
    return {"cell": structure["cell"], "atoms": atoms, "path": "distorted"}


def check(name, structure, expect_atoms):
    result, why = primitive_cell(structure)
    if expect_atoms is None:
        assert result is None, "%s: expected no reduction, got %s" % (name, result and result["matrix"])
        assert "no reduction found" in why, why
        print("%-26s refused: %s" % (name, why.split(":")[0]))
        return
    assert result is not None, "%s: refused: %s" % (name, why)
    assert result["atoms_after"] == expect_atoms, (name, result["atoms_after"], expect_atoms)
    ratio = result["volume_before"] / result["volume_after"]
    det = (result["matrix"][0][0] * (result["matrix"][1][1] * result["matrix"][2][2]
                                     - result["matrix"][1][2] * result["matrix"][2][1])
           - result["matrix"][0][1] * (result["matrix"][1][0] * result["matrix"][2][2]
                                       - result["matrix"][1][2] * result["matrix"][2][0])
           + result["matrix"][0][2] * (result["matrix"][1][0] * result["matrix"][2][1]
                                       - result["matrix"][1][1] * result["matrix"][2][0]))
    assert abs(abs(det) - ratio) < 1e-6, (name, det, ratio)
    assert abs(ratio - round(ratio)) < 1e-6, (name, ratio)
    # the cell handed back must itself be primitive
    assert len(translations(result["structure"]["cell"], result["structure"]["atoms"])) == 1
    # and it must still be recognisable, so the k-path can be chosen from it
    family = bravais(result["structure"]["cell"])
    assert family != "unknown", "%s: the reduced cell is not recognised: %s" % (name, result["structure"]["cell"])
    if name.startswith("Si"):
        assert family == "cubic-F", (name, family)
    print("%-26s %2d -> %2d atoms | volume ÷%-2d | det M %d"
          % (name, result["atoms_before"], result["atoms_after"], round(ratio), det))
    return result


def main():
    print("tolerance: %g in fractional coordinates" % TOLERANCE)
    check("Si conventional (8)", si_conventional(), 2)
    check("Si 2x2x2 supercell (16)", supercell(si_primitive(), 2), 2)
    check("Si 3x3x3 supercell (54)", supercell(si_primitive(), 3), 2)
    check("ZnO wurtzite (4)", zno_wurtzite(), None)
    check("distorted cell (8)", distorted(), None)

    # the conventional cell and the primitive cell must reduce to the same thing
    one = primitive_cell(si_conventional())[0]["structure"]
    two = primitive_cell(si_primitive())[0] if primitive_cell(si_primitive())[0] else None
    assert two is None, "the primitive cell must not reduce further"
    assert abs(abs(one["cell"][0][0] * (one["cell"][1][1] * one["cell"][2][2]
                                        - one["cell"][1][2] * one["cell"][2][1])
                    - one["cell"][0][1] * (one["cell"][1][0] * one["cell"][2][2]
                                           - one["cell"][1][2] * one["cell"][2][0])
                    + one["cell"][0][2] * (one["cell"][1][0] * one["cell"][2][1]
                                           - one["cell"][1][1] * one["cell"][2][0]))
               - A ** 3 / 4) < 1e-6, "the primitive volume is not a quarter of the cubic one"

    # the tolerance is what decides the near-degenerate case: one atom moved by
    # half the tolerance must still reduce, and a tolerance tighter than the
    # move must refuse rather than invent the symmetry
    nudged = si_conventional()
    atoms = list(nudged["atoms"])
    sym, x, y, z = atoms[5]
    atoms[5] = (sym, x + TOLERANCE / 2, y, z)
    nudged["atoms"] = atoms
    loose, _ = primitive_cell(nudged, tol=TOLERANCE)
    assert loose is not None and loose["atoms_after"] == 2, "a move under the tolerance must still reduce"
    tight, why = primitive_cell(nudged, tol=TOLERANCE / 10)
    assert tight is None, "a move over the tolerance must be refused, not rounded away"
    print("tolerance decides: a %g move reduces at %g and is refused at %g"
          % (TOLERANCE / 2, TOLERANCE, TOLERANCE / 10))
    print("reduce checks passed")


main()
