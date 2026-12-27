"""CIF files: the two shapes they come in, and the ones that must be refused.

The trap is a file that lists only the symmetry-unique sites against one that
already lists every atom. Expanding the second one again would quietly
multiply the cell, so both are checked here, and so is every case where the
honest answer is to refuse rather than invent a cell.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import cif, reduce as reduceops                    # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")


def key(atoms):
    """The atom set, wrapped and rounded, so two files can be compared as structures."""
    return sorted((s, round(x % 1.0, 4), round(y % 1.0, 4), round(z % 1.0, 4))
                  for s, x, y, z in atoms)


def small(cell_block, sites, ops=None, extra=""):
    lines = ["data_test", "_chemical_formula_sum 'Si'"]
    lines += cell_block
    if ops is not None:
        lines += ["loop_", " _symmetry_equiv_pos_site_id", " _symmetry_equiv_pos_as_xyz"]
        lines += ["  %d  '%s'" % (i + 1, op) for i, op in enumerate(ops)]
    lines += ["loop_", " _atom_site_type_symbol", " _atom_site_label",
              " _atom_site_fract_x", " _atom_site_fract_y", " _atom_site_fract_z",
              " _atom_site_occupancy"]
    lines += sites
    lines.append(extra)
    return "\n".join(lines) + "\n"


CUBIC = ["_cell_length_a   5.431", "_cell_length_b   5.431", "_cell_length_c   5.431",
         "_cell_angle_alpha   90", "_cell_angle_beta   90", "_cell_angle_gamma   90"]


def main():
    # --- one unique site with a real space group expands to the eight atoms
    d = cif.read_cif(os.path.join(FIX, "Si_diamond.cif"))
    assert len(d["atoms"]) == 8, "diamond: %d atoms" % len(d["atoms"])
    assert d["cif"]["unique_sites"] == 1 and d["cif"]["operations"] == 192, d["cif"]
    assert d["cif"]["duplicates_merged"] == 184, d["cif"]["duplicates_merged"]
    assert "expanded from 1 unique site with 192 operations" in d["report"], d["report"]
    assert "Fd-3m" in d["report"] and "227" in d["report"], d["report"]
    assert abs(d["volume"] - 160.19) < 0.01, d["volume"]
    print("one unique site + 192 operations: 8 atoms, 184 images merged")

    # --- the same cell already written out in P 1 stays at eight
    p1 = cif.read_cif(os.path.join(FIX, "Si_p1.cif"))
    assert len(p1["atoms"]) == 8, "P1: %d atoms" % len(p1["atoms"])
    assert p1["cif"]["operations"] == 1, p1["cif"]["operations"]
    assert "nothing was expanded" in p1["report"], p1["report"]
    assert key(d["atoms"]) == key(p1["atoms"]), "the two files are not the same crystal"
    print("already expanded in P 1: 8 atoms, nothing doubled, same crystal as the other file")

    # --- a space group with no operations is refused, and named
    noops = small(CUBIC, ["  Si  Si0  0.0  0.0  0.0  1"],
                  extra="_symmetry_space_group_name_H-M   'Fd-3m'")
    try:
        cif.parse_cif(noops, "noops.cif")
    except ValueError as exc:
        assert "Fd-3m" in str(exc), str(exc)
        assert "no symmetry operations" in str(exc), str(exc)
    else:
        raise AssertionError("a file with a space group and no operations was expanded anyway")
    print("space group named, no operations: refused, with the space group in the message")

    # --- P 1 with no operations loop is fine: nothing to expand
    plain = small(CUBIC, ["  Si  Si0  0.0  0.0  0.0  1",
                          "  Si  Si1  0.25  0.25  0.25  1"],
                  extra="_symmetry_space_group_name_H-M   'P 1'")
    got = cif.parse_cif(plain, "plain.cif")
    assert len(got["atoms"]) == 2, len(got["atoms"])
    assert "nothing was expanded" in got["report"], got["report"]
    print("P 1 with no operations loop: read as it stands, 2 atoms")

    # --- occupancy below 1: kept, counted, and said out loud
    part = small(CUBIC, ["  Si  Si0  0.0  0.0  0.0  0.5",
                         "  Si  Si1  0.25  0.25  0.25  0.5",
                         "  Si  Si2  0.5  0.5  0.0  1"],
                 ops=["x,y,z"])
    got = cif.parse_cif(part, "part.cif")
    assert len(got["atoms"]) == 3, "partial sites must not be dropped: %d" % len(got["atoms"])
    assert "2 sites have occupancy below 1" in got["report"], got["report"]
    assert "0.50, 0.50" in got["report"], got["report"]
    print("partial occupancy: 2 sites kept as full atoms, and the report says so")

    # --- uncertainties, 3.3136(4), and labels that are not element symbols
    bp = """data_bp
_cell_length_a   3.3136(4)
_cell_length_b   10.4780(9)
_cell_length_c   4.3763(5)
_cell_angle_alpha   90
_cell_angle_beta    90
_cell_angle_gamma   90
_symmetry_space_group_name_H-M  'P 1'
loop_
 _symmetry_equiv_pos_as_xyz
  'x, y, z'
loop_
 _atom_site_label
 _atom_site_fract_x
 _atom_site_fract_y
 _atom_site_fract_z
  P1  0.000000  0.101680  0.080560
  P2  0.500000  0.398320  0.580560
"""
    got = cif.parse_cif(bp, "bp.cif")
    assert len(got["atoms"]) == 2, len(got["atoms"])
    assert [a[0] for a in got["atoms"]] == ["P", "P"], [a[0] for a in got["atoms"]]
    assert abs(got["cell"][0][0] - 3.3136) < 1e-9, got["cell"][0][0]
    assert abs(got["cell"][1][1] - 10.4780) < 1e-9, got["cell"][1][1]
    print("3.3136(4) reads as 3.3136, and the labels P1 and P2 are phosphorus")

    # --- fractions in the operations, and the wrap into the cell
    op = cif.parse_operation("-y, x-y, z+1/3")
    p = cif._apply(op, (0.9, 0.9, 0.9))
    assert abs(p[0] - 0.1) < 1e-9 and abs(p[1] - 0.0) < 1e-9 and abs(p[2] - (0.9 + 1 / 3) % 1) < 1e-9, p
    inv = cif.parse_operation("-x, -y, -z")
    assert cif._apply(inv, (0.1, 0.2, 0.3)) == [0.9, 0.8, 0.7] or \
        abs(cif._apply(inv, (0.1, 0.2, 0.3))[0] - 0.9) < 1e-9, cif._apply(inv, (0.1, 0.2, 0.3))
    print("operations with fractions and signs: parsed and wrapped into the cell")

    # --- two data blocks, and a file with no cell, are refused
    two = small(CUBIC, ["  Si  Si0  0.0  0.0  0.0  1"]) + \
        small(CUBIC, ["  Si  Si0  0.0  0.0  0.0  1"])
    try:
        cif.parse_cif(two, "two.cif")
    except ValueError as exc:
        assert "data blocks" in str(exc), str(exc)
    else:
        raise AssertionError("two data blocks were read as one structure")
    try:
        cif.parse_cif("data_x\n_cell_volume 160\nloop_\n _atom_site_fract_x\n 0.0\n", "nocell.cif")
    except ValueError as exc:
        assert "no cell" in str(exc), str(exc)
    else:
        raise AssertionError("a CIF with no cell was given one anyway")
    print("two data blocks and a missing cell: both refused with a reason")

    # --- his own cell, written as a CIF, still trips the centring warning
    his = """data_P
_cell_length_a   3.313600
_cell_length_b   10.478000
_cell_length_c   4.376300
_cell_angle_alpha  90
_cell_angle_beta   90
_cell_angle_gamma  90
_symmetry_space_group_name_H-M 'P 1'
loop_
 _atom_site_type_symbol
 _atom_site_label
 _atom_site_fract_x
 _atom_site_fract_y
 _atom_site_fract_z
 P  P1  0.000000  0.101680  0.080560
 P  P2  0.000000  0.398320  0.580560
 P  P3  0.000000  0.601680  0.419440
 P  P4  0.000000  0.898320  0.919440
 P  P5  0.500000  0.101680  0.419440
 P  P6  0.500000  0.398320  0.919440
 P  P7  0.500000  0.601680  0.080560
 P  P8  0.500000  0.898320  0.580560
"""
    got = cif.parse_cif(his, "P.cif")
    assert len(got["atoms"]) == 8, len(got["atoms"])
    found = reduceops.translations(got["cell"], got["atoms"])
    assert len(found) == 2, "the centring check sees %d translations, not 2" % len(found)
    print("his 8-atom P cell from a CIF: 8 atoms, and the centring check still finds 2 translations")

    # --- a plain xyz is not mistaken for a CIF
    assert not cif.looks_like_cif(os.path.join(FIX, "scf_insulator.out"))
    assert cif.looks_like_cif(os.path.join(FIX, "Si_p1.cif"))
    print("CIF detection: by extension and by content")
    print("cif checks passed")


if __name__ == "__main__":
    main()
