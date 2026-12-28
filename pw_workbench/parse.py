"""Reading numbers back out of a run.

Rules carried from the design: a number the output does not contain is
reported as missing, never as zero, and every derived number says so.
"""
from __future__ import annotations
import re

NUM = r"[-+]?\d+\.\d+(?:[EeDd][-+]?\d+)?"

def _f(x):
    return float(x.replace("D","E").replace("d","e"))

def parse_out(text):
    r = {"missing": []}
    m = re.search(r"Program\s+(\w+)\s+v\.([^\s]+)\s+starts", text)
    if m:
        r["program"] = m.group(1); r["version"] = m.group(2)
    m = re.search(r"number of k points\s*=\s*(\d+)", text)
    if m: r["nk"] = int(m.group(1))
    m = re.search(r"number of Kohn-Sham states\s*=\s*(\d+)", text)
    if m: r["nbands"] = int(m.group(1))
    m = re.search(r"number of plane waves\s*=\s*(\d+)", text) or \
        re.search(r"number of plane waves in this process\s*=\s*(\d+)", text)
    if m: r["npw"] = int(m.group(1))
    m = re.search(r"(\d+)\s+MiB available memory on the printing compute node", text)
    if m: r["qe_available_mib"] = int(m.group(1))
    m = re.search(r"Estimated total dynamical RAM\s*>\s*([\d.]+)\s*GB", text)
    if m: r["qe_ram_gb"] = float(m.group(1))

    energies = re.findall(r"^!\s+total energy\s+=\s+(%s)\s+Ry" % NUM, text, re.M)
    if energies:
        ry = _f(energies[-1]); r["energy_ry"] = ry; r["energy_ev"] = ry * 13.605693122994
    else:
        r["missing"].append("total energy")

    m = re.search(r"convergence has been achieved in\s+(\d+)\s+iterations", text)
    if m:
        r["scf_converged"] = True; r["scf_iterations"] = int(m.group(1))
    elif "convergence NOT achieved" in text or "convergence not achieved" in text:
        r["scf_converged"] = False
    else:
        r["missing"].append("SCF convergence")

    m = re.search(r"the Fermi energy is\s+(%s)\s+ev" % NUM, text, re.I)
    if m:
        r["fermi_ev"] = _f(m.group(1)); r["fermi_kind"] = "Fermi energy (smeared)"
    else:
        m = re.search(r"highest occupied, lowest unoccupied level \(ev\):\s+(%s)\s+(%s)" % (NUM, NUM), text)
        if m:
            r["homo_ev"] = _f(m.group(1)); r["lumo_ev"] = _f(m.group(2))
            r["fermi_kind"] = "highest occupied / lowest unoccupied"
        else:
            r["missing"].append("Fermi energy")

    forces = re.findall(r"Total force\s*=\s*(%s)" % NUM, text)
    if forces: r["total_force"] = _f(forces[-1])
    m = re.search(r"Total SCF correction\s*=\s*(%s)" % NUM, text)
    if m: r["scf_correction"] = _f(m.group(1))

    m = re.search(r"bfgs converged in\s+(\d+)\s+scf cycles and\s+(\d+)\s+bfgs steps", text)
    if m:
        r["relax_converged"] = True
        r["relax_steps"] = int(m.group(2))
    elif "End of BFGS Geometry Optimization" in text:
        r["relax_converged"] = None; r["missing"].append("BFGS convergence statement")
    m = re.search(r"Final energy\s*=\s*(%s)\s+Ry" % NUM, text)
    if m: r["final_energy_ry"] = _f(m.group(1))

    m = re.search(r"PWSCF\s*:\s*\d+h?\s*(\d+)m\s*:\s*([\d.]+)s CPU", text)
    if not m:
        m = re.search(r"PWSCF\s*:\s*([\d.]+)s CPU\s+([\d.]+)s WALL", text)
    if m:
        try: r["wall_s"] = float(m.group(2))
        except Exception: pass

    if "JOB DONE" in text: r["status"] = "Terminated normally"
    else:
        err = re.search(r"Error in routine\s+(\S+)\s*\((\d+)\)", text)
        r["status"] = ("stopped in %s" % err.group(1)) if err else "no JOB DONE line"
    m = re.search(r"%%%%%%\s*\n.*?Error in routine\s+(\S+)", text, re.S)
    return r

def parse_final_cell(text):
    """The relaxed cell and atoms from the 'Begin final coordinates' block.

    Returns {"cell": [[...]], "atoms": [(sym, x, y, z)] (fractional), "volume_ang3": float}
    or None when the run printed no such block.
    """
    block = re.search(r"Begin final coordinates(.*?)End final coordinates", text, re.S)
    if not block:
        return None
    body = block.group(1)
    out = {}
    m = re.search(r"new unit-cell volume\s*=\s*(%s)\s*a\.u\.\^3\s*\(\s*(%s)\s*Angstrom\^3" % (NUM, NUM), body)
    if m:
        out["volume_ang3"] = _f(m.group(2))
    cell = re.search(r"CELL_PARAMETERS[^\n]*\n((?:\s*%s\s+%s\s+%s[^\n]*\n){3})" % (NUM, NUM, NUM), body)
    if not cell:
        return None
    out["cell"] = [[_f(v) for v in line.split()[:3]] for line in cell.group(1).strip().splitlines()]
    atoms = re.search(r"ATOMIC_POSITIONS[^\n]*\n((?:\s*\w+[^\n]*\n)+)", body)
    if atoms:
        rows = []
        for line in atoms.group(1).strip().splitlines():
            parts = line.split()
            if len(parts) >= 4:
                try:
                    rows.append((parts[0], _f(parts[1]), _f(parts[2]), _f(parts[3])))
                except ValueError:
                    pass
        crystal = "ATOMIC_POSITIONS (crystal)" in body or "ATOMIC_POSITIONS crystal" in body
        if rows and not crystal:              # written in angstrom: make it fractional
            inv = _inverse(out["cell"])
            rows = [(sym, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3)) for i in range(3)])
                    for sym, x, y, z in rows]
        out["atoms"] = rows
    return out


def _inverse(m):
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
           - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    out = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            minor = [[m[r][c] for c in range(3) if c != j] for r in range(3) if r != i]
            out[j][i] = ((-1) ** (i + j)) * (minor[0][0] * minor[1][1] - minor[0][1] * minor[1][0]) / det
    return out


def parse_stress(text):
    """The last total stress block: 3x3 in kbar, the 3x3 in Ry/bohr^3, and P."""
    blocks = list(re.finditer(
        r"total\s+stress\s+\(Ry/bohr\*\*3\)\s+\(kbar\)\s+P=\s*(%s)\s*\n"
        r"((?:\s*%s\s+%s\s+%s\s+%s\s+%s\s+%s[^\n]*\n){3})" % (NUM, NUM, NUM, NUM, NUM, NUM, NUM), text))
    if not blocks:
        return None
    last = blocks[-1]
    rows = [[_f(v) for v in line.split()[:6]] for line in last.group(2).strip().splitlines()]
    return {"pressure_kbar": _f(last.group(1)),
            "kbar": [[r[3], r[4], r[5]] for r in rows],
            "ry_bohr3": [[r[0], r[1], r[2]] for r in rows]}


def parse_bands(path):
    """bands.x filband.gnu: one block per band, 'x energy' lines, energies in eV."""
    bands, cur = [], []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    if cur: bands.append(cur); cur = []
                    continue
                p = line.split()
                if len(p) >= 2:
                    try: cur.append((float(p[0]), float(p[1])))
                    except ValueError: pass
        if cur: bands.append(cur)
    except OSError:
        return []
    return bands

K_BANDS = re.compile(r"^\s*k\s*=\s*(%s)\s+(%s)\s+(%s).*bands \(ev\)" % (NUM, NUM, NUM), re.M)


def parse_eigenvalues(text):
    """The eigenvalues pw.x prints at each k point, with verbosity='high'.

    Returns [{"k": (x, y, z), "energies": [...]}] in the order printed. A k
    point may legitimately appear more than once along a path (a band path
    visits Gamma twice), so nothing is merged: the list is the path."""
    out = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = K_BANDS.search(lines[i])
        if not m:
            i += 1
            continue
        k = (_f(m.group(1)), _f(m.group(2)), _f(m.group(3)))
        values, i = [], i + 1
        while i < len(lines):
            line = lines[i].strip()
            if not line:
                i += 1
                if values:
                    break
                continue
            try:
                values.extend(float(x) for x in line.split())
            except ValueError:
                break
            i += 1
        if values:
            out.append({"k": k, "energies": values})
    return out


def bands_from_eigenvalues(blocks):
    """The same shape parse_bands returns, with the k-point number as x."""
    if not blocks:
        return []
    nbnd = min(len(b["energies"]) for b in blocks)
    if nbnd <= 0:
        return []
    return [[(i + 1, b["energies"][ib]) for i, b in enumerate(blocks)]
            for ib in range(nbnd)]


def parse_dos(path):
    xs, ys = [], []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                p = line.split()
                if len(p) >= 2:
                    try:
                        xs.append(float(p[0])); ys.append(float(p[1]))
                    except ValueError:
                        pass
    except OSError:
        pass
    return xs, ys


def parse_pdos_tot(path):
    """projwfc .pdos_tot: E, DOS, PDOS... columns, states/eV against eV."""
    xs, tot, proj = [], [], []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                p = line.split()
                if len(p) >= 3:
                    try:
                        xs.append(float(p[0])); tot.append(float(p[1])); proj.append(sum(float(v) for v in p[2:]))
                    except ValueError:
                        pass
    except OSError:
        pass
    return xs, tot, proj

def parse_spilling(text):
    import re as _re
    m = _re.search(r"Spilling parameter:\s*([\d.]+)", text, _re.I)
    return float(m.group(1)) if m else None

def parse_lowdin(text):
    """The 'Lowdin charges:' table, as (atom, symbol, charge) rows."""
    import re as _re
    rows = []
    block = _re.search(r"Lowdin charges:(.*?)(?:\n\s*\n|Spilling)", text, _re.S)
    if not block: return rows
    for line in block.group(1).splitlines():
        p = line.split()
        if len(p) >= 6 and p[0].isdigit():
            try: rows.append((int(p[0]), p[1], float(p[-1])))
            except ValueError: pass
    return rows
