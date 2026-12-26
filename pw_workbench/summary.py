"""The summary pane, as text rows built from the output files.

Kept out of the window so it can be checked against saved outputs without a
display: the window asks for rows, and this module answers.
"""
from __future__ import annotations

from . import parse


def step_rows(name, text, natoms=None):
    r = parse.parse_out(text)
    rows = ["%s: %s" % (name, r.get("status", "?"))]
    if "energy_ry" in r:
        rows.append("  total energy        %.8f Ry   (%.4f eV)" % (r["energy_ry"], r["energy_ev"]))
        if natoms:
            rows.append("  per atom            %.6f Ry   (%.4f eV)"
                        % (r["energy_ry"] / natoms, r["energy_ev"] / natoms))
    if "scf_iterations" in r:
        rows.append("  SCF                 converged in %d iterations" % r["scf_iterations"])
    elif r.get("scf_converged") is False:
        rows.append("  SCF                 NOT converged")
    if "fermi_ev" in r:
        rows.append("  Fermi energy        %.4f eV   (smeared occupations)" % r["fermi_ev"])
    elif "homo_ev" in r:
        rows.append("  highest occupied    %.4f eV" % r["homo_ev"])
        rows.append("  lowest unoccupied   %.4f eV" % r["lumo_ev"])
        rows.append("  gap                 %.4f eV" % (r["lumo_ev"] - r["homo_ev"]))
    if "total_force" in r:
        rows.append("  total force         %.6f Ry/bohr" % r["total_force"])
    if r.get("relax_converged"):
        rows.append("  BFGS                converged in %d steps" % r.get("relax_steps", 0))
    if "final_energy_ry" in r:
        rows.append("  final energy        %.8f Ry" % r["final_energy_ry"])
    if "nk" in r:
        rows.append("  k points            %d" % r["nk"])
    if "nbands" in r:
        rows.append("  bands               %d" % r["nbands"])
    if "npw" in r:
        rows.append("  plane waves         %s" % format(r["npw"], ","))
    if "qe_ram_gb" in r:
        rows.append("  QE RAM estimate     %.2f GB   (measured by pw.x)" % r["qe_ram_gb"])
    if "wall_s" in r:
        rows.append("  wall time           %.1f s" % r["wall_s"])
    sp = parse.parse_spilling(text)
    if sp is not None:
        rows.append("  spilling parameter  %.4f" % sp)
    return rows


def convergence_rows(cutoffs, energies):
    if len(energies) < 2:
        return []
    ref = energies[-1]
    rows = ["Convergence against the highest cutoff:",
            "  cutoff      total energy (Ry)      difference (meV)"]
    for c, e in zip(cutoffs or [], energies):
        rows.append("  %3d Ry      %.8f           %+9.2f" % (c, e, (e - ref) * 1000.0))
    return rows


def rows(steps, job=None, conv_cutoffs=None, natoms=None, header=()):
    """steps: [(name, output text)]. header: extra (label, value) pairs first."""
    out = []
    for label, value in header:
        out.append("%-12s %s" % (label, value))
    if header:
        out.append("")
    energies = []
    for name, text in steps:
        out.extend(step_rows(name, text, natoms))
        if job == "conv":
            r = parse.parse_out(text)
            if "energy_ry" in r:
                energies.append(r["energy_ry"])
        out.append("")
    if job == "conv":
        conv = convergence_rows(conv_cutoffs, energies)
        if conv:
            out.extend(conv)
    return out
