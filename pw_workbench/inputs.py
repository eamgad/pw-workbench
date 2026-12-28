"""Writing Quantum ESPRESSO input files, byte for byte.

Every file this module produces is plain ASCII, with one space between a card
name and its options, and units stated on every card.
"""
from __future__ import annotations
from .structure import MASS, species, params_from_cell

def _f(x, nd=8):
    return ("%." + str(nd) + "f") % x

def _species_block(st, pseudos):
    out = ["ATOMIC_SPECIES"]
    for s in species(st["atoms"]):
        p = pseudos.get(s)
        if not p:
            raise ValueError("no pseudopotential chosen for %s" % s)
        out.append("  %-2s  %9.4f  %s" % (s, MASS[s], p))
    return out

def _cell_block(st):
    out = ["CELL_PARAMETERS angstrom"]
    for v in st["cell"]:
        out.append("  " + "  ".join(_f(x) for x in v))
    return out

def _positions_block(st, fixed=()):
    out = ["ATOMIC_POSITIONS crystal"]
    for i,(s,x,y,z) in enumerate(st["atoms"]):
        line = "  %-2s  %s  %s  %s" % (s, _f(x), _f(y), _f(z))
        if i in fixed: line += "  0 0 0"
        out.append(line)
    return out

def _kpoints_grid(nk):
    return ["K_POINTS automatic", "  %d %d %d 0 0 0" % tuple(nk)]

def _kpoints_path(labels, pts, npts):
    out = ["K_POINTS crystal_b", "  %d" % len(pts)]
    for i,(lab,(x,y,z)) in enumerate(zip(labels, pts)):
        w = npts if i < len(pts)-1 else 1
        out.append("  %s  %s  %s  %d" % (_f(x), _f(y), _f(z), w))
    return out

def _system(p, extra=None):
    out = ["&SYSTEM",
           "  ibrav        = 0",
           "  nat          = %d" % p["nat"],
           "  ntyp         = %d" % p["ntyp"],
           "  ecutwfc      = %.1f" % p["ecutwfc"],
           "  ecutrho      = %.1f" % p["ecutrho"]]
    if p.get("occupations"): out.append("  occupations  = '%s'" % p["occupations"])
    if p.get("occupations") == "smearing":
        if p.get("smearing"): out.append("  smearing     = '%s'" % p["smearing"])
        if p.get("degauss"):  out.append("  degauss      = %.4f" % p["degauss"])
    if p.get("nbnd"):        out.append("  nbnd         = %d" % p["nbnd"])
    if p.get("tot_charge"):  out.append("  tot_charge   = %+d" % int(p["tot_charge"]))
    if p.get("nosym"):       out.append("  nosym        = .true.")
    if p.get("noinv"):       out.append("  noinv        = .true.")
    if extra: out.extend(extra)
    out.append("/")
    return out

def _control(p, calculation):
    return ["&CONTROL",
            "  calculation  = '%s'" % calculation,
            "  prefix       = '%s'" % p["prefix"],
            "  outdir       = './'",
            "  pseudo_dir   = '%s'" % p["pseudo_dir"],
            "  verbosity    = 'high'",
            "  tprnfor      = .true.",
            "  tstress      = .false."] + \
           (["  etot_conv_thr = %.1e" % p["etot_conv_thr"],
             "  forc_conv_thr = %.1e" % p["forc_conv_thr"],
             "  nstep        = %d" % p["nstep"]] if calculation == "relax" else []) + \
           ["/"]

def _electrons(p, nscf=False):
    return ["&ELECTRONS",
            "  conv_thr         = %.1e" % (1e-10 if nscf else p["conv_thr"]),
            "  mixing_beta      = 0.7",
            "  electron_maxstep = 100",
            "/"]

def scf(st, p, calculation="scf", fixed=()):
    lines = _control(p, calculation)
    if p.get("tot_charge_note"):
        lines = ["! " + p["tot_charge_note"]] + lines
    lines += _system(p)
    lines += _electrons(p)
    if calculation == "relax":
        lines += ["&IONS", "  ion_dynamics = 'bfgs'", "/"]
    lines += _species_block(st, p["pseudos"])
    lines += _cell_block(st)
    lines += _positions_block(st, fixed if calculation == "relax" else ())
    lines += _kpoints_grid(p["nk"])
    return "\n".join(lines) + "\n"

def vc_relax(st, p):
    """Ions and cell together: calculation = 'vc-relax' plus a &CELL namelist."""
    lines = _control(p, "vc-relax")
    lines += _system(p)
    lines += _electrons(p)
    lines += ["&IONS",
              "  ion_dynamics = 'bfgs'",
              "/",
              "&CELL",
              "  cell_dynamics = 'bfgs'",
              "  press         = %.4f" % float(p.get("press", 0.0)),
              "  cell_dofree   = '%s'" % (p.get("cell_dofree") or "all"),
              "/"]
    lines += _species_block(st, p["pseudos"])
    lines += _cell_block(st)
    lines += _positions_block(st)
    lines += _kpoints_grid(p["nk"])
    return "\n".join(lines) + "\n"


def nscf(st, p):
    q = dict(p); q["occupations"] = p.get("dos_method", "tetrahedra")
    lines = _control(q, "nscf")
    lines += _system(q)
    lines += _electrons(q, nscf=True)
    lines += _species_block(st, p["pseudos"])
    lines += _cell_block(st)
    lines += _positions_block(st)
    lines += _kpoints_grid(p["nk_dense"])
    return "\n".join(lines) + "\n"

def bands(st, p):
    q = dict(p); q["nosym"] = True; q["noinv"] = True
    lines = _control(q, "bands")
    lines += _system(q)
    lines += _electrons(q, nscf=True)
    lines += _species_block(st, p["pseudos"])
    lines += _cell_block(st)
    lines += _positions_block(st)
    lines += _kpoints_path(p["path_labels"], p["path_points"], p["path_npts"])
    return "\n".join(lines) + "\n"

def dos_post(p):
    lines = ["&DOS",
             "  prefix  = '%s'" % p["prefix"],
             "  outdir  = './'",
             "  fildos  = '%s.dos'" % p["prefix"]]
    if p.get("dos_method") == "tetrahedra":
        pass
    else:
        lines += ["  ngauss  = 0", "  degauss = %.4f" % p.get("degauss", 0.01)]
    lines += ["  Emin    = %.1f" % p["dos_emin"],
              "  Emax    = %.1f" % p["dos_emax"],
              "  DeltaE  = %.2f" % p["dos_de"],
              "/"]
    return "\n".join(lines) + "\n"

def pdos_post(p):
    return "\n".join(["&PROJWFC",
                      "  prefix  = '%s'" % p["prefix"],
                      "  outdir  = './'",
                      "  filpdos = '%s.pdos'" % p["prefix"],
                      "  Emin    = %.1f" % p["dos_emin"],
                      "  Emax    = %.1f" % p["dos_emax"],
                      "  DeltaE  = %.2f" % p["dos_de"],
                      "/"]) + "\n"

def bands_post(p):
    """bands.x: plain energy ordering, which is also what QE does by default.

    no_overlap = .false. turns on the overlap-matching branch in punch_band: it
    pairs each band at k with the one at k-1 whose wavefunction overlaps most,
    but only among pairs less than 0.5 eV apart. At a degeneracy or a band
    crossing no such pair exists and QE dies in routine "overlap" with "mask
    has killed me" (PP/src/bands.f90), writing no filband.gnu. The default,
    no_overlap = .true., skips that branch and still writes both filband and
    filband.gnu.
    """
    return "\n".join(["&BANDS",
                      "  prefix     = '%s'" % p["prefix"],
                      "  outdir     = './'",
                      "  filband    = '%s.bands'" % p["prefix"],
                      "  lsym       = .false.",
                      "  no_overlap = .true.",
                      "/"]) + "\n"
