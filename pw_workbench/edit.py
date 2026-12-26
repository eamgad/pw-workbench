"""Building a bigger cell, and swapping one atom's element.

Two plain operations on a structure dict, no symmetry and no side effects: the
loaded structure is never modified, a new dict is returned, so the caller can
keep the original and offer the way back.

The electron count is here too, because that is what makes a substitution more
than a colour change: replacing silicon with phosphorus puts one more valence
electron in the cell, and Quantum ESPRESSO has to be told what to do about it.
"""
from __future__ import annotations

from .structure import VALENCE


def supercell(structure, repeats):
    """The same crystal, repeated n1 x n2 x n3 times in the three cell directions."""
    n1, n2, n3 = (max(1, int(v)) for v in repeats)
    cell = [[v * n for v, n in zip(row, (n1, n2, n3))] for row in structure["cell"]]
    atoms = []
    for i in range(n1):
        for j in range(n2):
            for k in range(n3):
                for sym, x, y, z in structure["atoms"]:
                    atoms.append((sym, (x + i) / n1, (y + j) / n2, (z + k) / n3))
    new = dict(structure)
    new["cell"] = [[round(v, 10) for v in row] for row in cell]
    new["atoms"] = [(sym, round(x, 10), round(y, 10), round(z, 10)) for sym, x, y, z in atoms]
    return new


def substitute(structure, index, element):
    """One atom of another element, in the same site: the lattice does not move."""
    atoms = list(structure["atoms"])
    if not 0 <= index < len(atoms):
        raise IndexError("no atom %d in a cell of %d" % (index, len(atoms)))
    before = atoms[index][0]
    atoms[index] = (element, *atoms[index][1:])
    new = dict(structure)
    new["atoms"] = atoms
    return new, before


def valence_electrons(atoms):
    """Valence electrons in the cell, from the same table the cutoffs use."""
    return sum(VALENCE.get(sym, 4) for sym, *_ in atoms)


FORMATION_WARNING = ("the number this run produces is the total energy of this cell; a formation "
                     "energy needs the host cell and the pure element calculated the same way, and "
                     "a charged cell needs a correction on top - this app does not do that")


def charge_for_substitution(before_symbol, after_symbol, keep_host_electrons=True):
    """What tot_charge has to be, and why, in one line.

    Quantum ESPRESSO reads tot_charge as the net charge of the cell: electrons =
    (valence electrons of the atoms) - tot_charge. A substitution changes the
    valence count, so there are two honest choices:

      keep the host's electron count  tot_charge = new - old, the cell is charged,
                                      and QE adds the compensating background
      leave the cell neutral          tot_charge = 0, the extra electron stays
    """
    old = VALENCE.get(before_symbol, 4)
    new = VALENCE.get(after_symbol, 4)
    delta = new - old
    if not delta:
        return 0, ("%s and %s both have %d valence electrons, so the cell stays neutral "
                   "and no charge is needed" % (before_symbol, after_symbol, old))
    if keep_host_electrons:
        return delta, (
            "tot_charge = %+d: %s has %d valence electrons where %s had %d, so keeping the "
            "cell's electron count at the host's leaves it charged; Quantum ESPRESSO adds "
            "the compensating background" % (delta, after_symbol, new, before_symbol, old))
    return 0, ("tot_charge = 0: the cell keeps the extra electron%s in it and stays neutral"
               % ("" if abs(delta) == 1 else "s"))
