"""Structures: read an xyz (plain or ASE extxyz), hold a cell, guess the lattice."""
from __future__ import annotations
import math, os, re

# Standard atomic weights (IUPAC, rounded). Mass matters only for dynamics;
# it is written into ATOMIC_SPECIES because Quantum ESPRESSO requires a value.
MASS = {
 "H":1.008,"He":4.0026,"Li":6.94,"Be":9.0122,"B":10.81,"C":12.011,"N":14.007,
 "O":15.999,"F":18.998,"Ne":20.180,"Na":22.990,"Mg":24.305,"Al":26.982,"Si":28.085,
 "P":30.974,"S":32.06,"Cl":35.45,"Ar":39.948,"K":39.098,"Ca":40.078,"Sc":44.956,
 "Ti":47.867,"V":50.942,"Cr":51.996,"Mn":54.938,"Fe":55.845,"Co":58.933,"Ni":58.693,
 "Cu":63.546,"Zn":65.38,"Ga":69.723,"Ge":72.630,"As":74.922,"Se":78.971,"Br":79.904,
 "Kr":83.798,"Rb":85.468,"Sr":87.62,"Y":88.906,"Zr":91.224,"Nb":92.906,"Mo":95.95,
 "Tc":98.0,"Ru":101.07,"Rh":102.91,"Pd":106.42,"Ag":107.87,"Cd":112.41,"In":114.82,
 "Sn":118.71,"Sb":121.76,"Te":127.60,"I":126.90,"Xe":131.29,"Cs":132.91,"Ba":137.33,
 "La":138.91,"Ce":140.12,"Pr":140.91,"Nd":144.24,"Pm":145.0,"Sm":150.36,"Eu":151.96,
 "Gd":157.25,"Tb":158.93,"Dy":162.50,"Ho":164.93,"Er":167.26,"Tm":168.93,"Yb":173.05,
 "Lu":174.97,"Hf":178.49,"Ta":180.95,"W":183.84,"Re":186.21,"Os":190.23,"Ir":192.22,
 "Pt":195.08,"Au":196.97,"Hg":200.59,"Tl":204.38,"Pb":207.2,"Bi":208.98,"Po":209.0,
 "At":210.0,"Rn":222.0,"Fr":223.0,"Ra":226.0,"Ac":227.0,"Th":232.04,"Pa":231.04,
 "U":238.03,"Np":237.0,"Pu":244.0,"Am":243.0,"Cm":247.0,
}

def _cell_from_params(a,b,c,alpha,beta,gamma):
    al,be,ga = (math.radians(x) for x in (alpha,beta,gamma))
    va=[a,0.0,0.0]
    vb=[b*math.cos(ga), b*math.sin(ga), 0.0]
    cx=c*math.cos(be)
    cy=c*(math.cos(al)-math.cos(be)*math.cos(ga))/math.sin(ga)
    cz=math.sqrt(max(c*c-cx*cx-cy*cy,0.0))
    return [va,vb,[cx,cy,cz]]

def cell_from_abc(a, b, c, alpha=90.0, beta=90.0, gamma=90.0):
    """A cell from its three lengths and three angles, for inputs written in celldm()."""
    return _cell_from_params(a, b, c, alpha, beta, gamma)


def params_from_cell(cell):
    import math as m
    v=[m.sqrt(sum(x*x for x in row)) for row in cell]
    def ang(u,w):
        du=sum(a*b for a,b in zip(u,w)); nu=m.sqrt(sum(a*a for a in u))*m.sqrt(sum(b*b for b in w))
        return m.degrees(m.acos(max(-1.0,min(1.0,du/nu)))) if nu else 0.0
    return v[0],v[1],v[2],ang(cell[1],cell[2]),ang(cell[0],cell[2]),ang(cell[0],cell[1])

def read_xyz(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    if len(lines) < 2:
        raise ValueError("not an xyz file: fewer than two lines")
    try:
        n = int(lines[0].split()[0])
    except Exception:
        raise ValueError("not an xyz file: first line is not an atom count")
    comment = lines[1]
    atoms = []
    for line in lines[2:2+n]:
        p = line.split()
        if len(p) < 4:
            raise ValueError("atom line is not 'Element x y z': %r" % line[:40])
        sym = p[0][0].upper() + p[0][1:].lower()
        if sym not in MASS:
            raise ValueError("unknown element %r" % p[0])
        atoms.append((sym, float(p[1]), float(p[2]), float(p[3])))
    if len(atoms) != n:
        raise ValueError("header says %d atoms, found %d" % (n, len(atoms)))
    cell = None
    m = re.search(r'Lattice\s*=\s*"([^"]+)"', comment)
    if m:
        v = [float(x) for x in m.group(1).split()]
        if len(v) == 9:
            cell = [v[0:3], v[3:6], v[6:9]]
    return {"atoms": atoms, "cell": cell, "comment": comment, "path": os.path.abspath(path)}

def bravais(cell):
    """Name the lattice family of a cell, for choosing a k-path. Conservative."""
    if not cell:
        return "unknown"
    a,b,c,al,be,ga = params_from_cell(cell)
    t = 0.02  # relative tolerance
    def near(x,y): return abs(x-y) <= t*max(abs(x),abs(y),1e-9)
    def ang90(x): return abs(x-90.0) <= 1.0
    if near(a,b) and near(b,c):
        if ang90(al) and ang90(be) and ang90(ga):
            return "cubic-P"
        if near(al,60.0) and near(be,60.0) and near(ga,60.0):
            return "cubic-F"
        if near(al,109.4712) and near(be,109.4712) and near(ga,109.4712):
            return "cubic-I"
    if near(a,b) and near(b,c) and near(al,be) and near(be,ga) and not ang90(al):
        return "rhombohedral"
    if near(a,b) and ang90(al) and ang90(be) and near(ga,120.0):
        return "hexagonal"
    if near(a,b) and ang90(al) and ang90(be) and ang90(ga) and not near(c,a):
        return "tetragonal-P"
    return "unknown"

# Valence electrons per element, used for the electron count and the band count.
VALENCE = {"H": 1, "He": 2, "Li": 3, "Be": 2, "B": 3, "C": 4, "N": 5, "O": 6, "F": 7, "Ne": 8,
           "Na": 1, "Mg": 2, "Al": 3, "Si": 4, "P": 5, "S": 6, "Cl": 7, "Ar": 8,
           "K": 1, "Ca": 2, "Ti": 4, "V": 5, "Cr": 6, "Mn": 7, "Fe": 8, "Co": 9, "Ni": 10,
           "Cu": 11, "Zn": 12, "Ga": 3, "Ge": 4, "As": 5, "Se": 6, "Br": 7,
           "Mo": 6, "Ag": 11, "Cd": 12, "In": 3, "Sn": 4, "Sb": 5, "Te": 6, "I": 7,
           "Ba": 2, "W": 6, "Pt": 10, "Au": 11, "Hg": 12, "Pb": 4, "Bi": 5}


def default_k_grid(structure):
    """How dense the k-grid should be for this cell.

    Roughly 40 A of cell per k point, but a big cell needs few points: a 64-atom
    supercell wants 2x2x2 at most, not the 7x7x7 of the cubic cell it came from.
    The grid is Gamma-centred, which is what a supercell calculation wants.
    """
    a, b, c, *_ = params_from_cell(structure["cell"])
    count = len(structure["atoms"])
    cap = 2 if count > 40 else 3 if count > 20 else 16
    grid = lambda length: max(1, min(cap, int(round(40.0 / max(length, 1e-6)))))
    return [grid(a), grid(b), grid(c)]


def species(atoms):
    seen=[]
    for s,_,_,_ in atoms:
        if s not in seen: seen.append(s)
    return seen

def natoms(atoms): return len(atoms)

def cell_volume(cell):
    if not cell: return 0.0
    (a1,a2,a3),(b1,b2,b3),(c1,c2,c3)=cell
    return abs(a1*(b2*c3-b3*c2)-a2*(b1*c3-b3*c1)+a3*(b1*c2-b2*c1))
