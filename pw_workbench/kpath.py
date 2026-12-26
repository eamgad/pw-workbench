"""High-symmetry points and paths, in crystal coordinates of the primitive cell.

Only the lattices whose standard points are unambiguous in crystal coordinates
are listed. Anything else gets no default path: the app asks for one instead of
drawing a plot with the wrong labels.
"""

PATHS = {
 "cubic-P": {
   "points": {"G":(0,0,0), "X":(0,0.5,0), "M":(0.5,0.5,0), "R":(0.5,0.5,0.5)},
   "path": ["G","X","M","G","R","X"],
 },
 "cubic-F": {
   "points": {"G":(0,0,0), "X":(0.5,0,0.5), "W":(0.5,0.25,0.75), "K":(0.375,0.375,0.75),
              "L":(0.5,0.5,0.5), "U":(0.625,0.25,0.625)},
   "path": ["G","X","W","K","G","L","U","W","L","K"],
 },
 "cubic-I": {
   "points": {"G":(0,0,0), "H":(0.5,-0.5,0.5), "N":(0,0.5,0), "P":(0.25,0.25,0.25)},
   "path": ["G","H","N","G","P","H"],
 },
 "hexagonal": {
   "points": {"G":(0,0,0), "M":(0.5,0,0), "K":(1/3,1/3,0), "A":(0,0,0.5),
              "L":(0.5,0,0.5), "H":(1/3,1/3,0.5)},
   "path": ["G","M","K","G","A","L","H","A"],
 },
 "tetragonal-P": {
   "points": {"G":(0,0,0), "X":(0,0.5,0), "M":(0.5,0.5,0), "Z":(0,0,0.5),
              "R":(0,0.5,0.5), "A":(0.5,0.5,0.5)},
   "path": ["G","X","M","G","Z","R","A","Z"],
 },
}

LABEL = {"G":"Γ"}

def default_path(lattice):
    """Return (labels, frac_points) for a lattice, or None."""
    p = PATHS.get(lattice)
    if not p: return None
    return [LABEL.get(k,k) for k in p["path"]], [p["points"][k] for k in p["path"]]

def parse_custom(text):
    """Parse 'Γ 0 0 0' or 'G 0 0 0' lines, one point per line."""
    labels, pts = [], []
    for line in text.strip().splitlines():
        if not line.strip(): continue
        p = line.replace(",", " ").split()
        if len(p) < 4: raise ValueError("each line needs a label and three numbers: %r" % line)
        labels.append(p[0]); pts.append((float(p[1]), float(p[2]), float(p[3])))
    if len(pts) < 2: raise ValueError("a path needs at least two points")
    return labels, pts
