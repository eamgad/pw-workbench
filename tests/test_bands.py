"""Bands: the card bands.x is given, the k-path card, and a plot when bands.x fails.

The defect this locks down: no_overlap = .false. sends bands.x down the
overlap-matching branch in PP/src/bands.f90, which dies in routine "overlap"
("mask has killed me") at a degeneracy, writing no filband.gnu. The input now
asks for plain energy ordering, which is also QE's own default, and the Plot
falls back to the eigenvalues pw.x already printed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import inputs, kpath, parse                     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")

# a bands step exactly as pw.x prints it with verbosity='high'
BANDS_OUT = """\
     End of band structure calculation

          k = 0.0000 0.0000 0.0000 (  123 PWs)   bands (ev):

    -5.6818   5.9211   5.9211   5.9211   8.7772   8.7772   8.7772   8.7772

     occupation numbers
     1.0000   1.0000   1.0000   1.0000   0.0000   0.0000   0.0000   0.0000

          k = 0.0500 0.0000 0.0500 (  124 PWs)   bands (ev):

    -5.6731   5.9412   5.9412   6.0021   8.9114   8.9114   8.9114   9.1002

          k = 0.5000 0.0000 0.5000 (  125 PWs)   bands (ev):

    -3.1200   6.5500   6.5500   6.5500   7.1200   9.3000   9.3000   9.3000

     highest occupied, lowest unoccupied level (ev):     6.5500    7.1200
"""


def silicon():
    return {"cell": [[0.0, 2.715, 2.715], [2.715, 0.0, 2.715], [2.715, 2.715, 0.0]],
            "atoms": [("Si", 0.0, 0.0, 0.0), ("Si", 0.25, 0.25, 0.25)]}


def params(**over):
    p = {"nat": 2, "ntyp": 1, "ecutwfc": 40.0, "ecutrho": 160.0, "nbnd": 8,
         "occupations": "fixed", "nk": [7, 7, 7], "prefix": "si", "pseudo_dir": "/tmp/pseudos",
         "pseudos": {"Si": "Si.pz-vbc.UPF"}, "conv_thr": 1e-8, "nstep": 100,
         "etot_conv_thr": 1e-5, "forc_conv_thr": 1e-4, "path_npts": 30}
    p.update(over)
    return p


def main():
    # --- bands.x gets plain energy ordering, which cannot die on a crossing
    card = inputs.bands_post(params())
    assert "no_overlap = .true." in card, card
    assert "no_overlap = .false." not in card, "the fragile overlap branch is still asked for"
    assert "lsym" in card and ".false." in card, card
    print("bands.x input: no_overlap = .true. (QE's own default), lsym = .false.")

    # --- the k-path card: 10 vertices for fcc, and 271 points over 9 segments
    labels, points = kpath.default_path("cubic-F")
    assert len(labels) == 10 and len(points) == 10, (labels, points)
    text = inputs.bands(silicon(), params(path_labels=labels, path_points=points))
    card = text[text.index("K_POINTS"):]
    lines = card.splitlines()
    assert lines[0].strip() == "K_POINTS crystal_b", lines[0]
    assert int(lines[1]) == 10, "the vertex count on the card: %r" % lines[1]
    weights = [int(l.split()[3]) for l in lines[2:] if len(l.split()) == 4]
    assert len(weights) == 10, weights
    assert weights[:-1] == [30] * 9, weights
    total = sum(weights[:-1]) + 1
    assert total == 271, "crystal_b gives %d points, not 271" % total
    print("k-path card: 10 vertices, 30 per segment, crystal_b gives 271 points")

    # every vertex of the path appears once, so no two consecutive k-points coincide
    for i in range(len(points) - 1):
        assert points[i] != points[i + 1], "segment %d starts where it ends" % i
    print("no segment starts where the previous one ended: no duplicate k-points")

    # --- the eigenvalues pw.x prints come back, and occupancies do not
    blocks = parse.parse_eigenvalues(BANDS_OUT)
    assert len(blocks) == 3, "k-point blocks: %d" % len(blocks)
    assert [len(b["energies"]) for b in blocks] == [8, 8, 8], [len(b["energies"]) for b in blocks]
    assert blocks[0]["k"] == (0.0, 0.0, 0.0), blocks[0]["k"]
    assert abs(blocks[0]["energies"][0] + 5.6818) < 1e-9, blocks[0]["energies"][0]
    assert blocks[2]["energies"][0] == -3.12, blocks[2]["energies"][0]
    flat = [v for b in blocks for v in b["energies"]]
    assert 1.0 not in flat, "the occupation numbers were read as energies"
    print("eigenvalues: 3 k-points x 8 bands, occupancies not mistaken for energies")

    # --- a path visits Gamma twice, and both visits must survive
    twice = BANDS_OUT + BANDS_OUT.replace("k = 0.0000 0.0000 0.0000", "k = 0.0000 0.0000 0.0000")
    blocks2 = parse.parse_eigenvalues(twice)
    assert len(blocks2) == 6, "a repeated k point was merged away: %d blocks" % len(blocks2)
    assert [b["k"] for b in blocks2[:3]] == [b["k"] for b in blocks2[3:]], "order changed"
    print("a k point that appears twice on a path is kept twice, in order")

    # --- the plot series: one line per band, x = k-point number
    bands = parse.bands_from_eigenvalues(blocks)
    assert len(bands) == 8, len(bands)
    assert len(bands[0]) == 3, len(bands[0])
    assert [p[0] for p in bands[0]] == [1, 2, 3], [p[0] for p in bands[0]]
    assert bands[0][0][1] == -5.6818, bands[0][0]
    print("plot fallback series: 8 bands x 3 k-points, x is the k-point number")

    # --- on the real fixture the same reader finds the printed eigenvalues
    text = open(os.path.join(FIX, "scf_insulator.out"), encoding="utf-8").read()
    blocks = parse.parse_eigenvalues(text)
    assert blocks, "no eigenvalues found in the SCF fixture"
    assert len(blocks[0]["energies"]) == 8, len(blocks[0]["energies"])
    print("the SCF fixture: %d k-point block(s), %d bands each"
          % (len(blocks), len(blocks[0]["energies"])))

    # --- a file with no eigenvalues at all gives nothing, not a crash
    assert parse.parse_eigenvalues("JOB DONE\n") == []
    assert parse.bands_from_eigenvalues([]) == []
    print("a file without eigenvalues returns nothing")
    print("bands checks passed")


if __name__ == "__main__":
    main()
