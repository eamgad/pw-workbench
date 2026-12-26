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
