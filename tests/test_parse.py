"""Parser checks against saved outputs.

The fixtures are written to the documented format of Quantum ESPRESSO 7.x,
line for line, because the real outputs only arrive one at a time. When a real
run comes in, its .out belongs here as another fixture and the assertions are
the numbers the run printed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import parse

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def read(name):
    with open(os.path.join(HERE, name), errors="replace") as fh:
        return fh.read()


def check(label, got, want, tol=1e-6):
    ok = (abs(got - want) <= tol) if isinstance(want, float) else (got == want)
    print("%-40s %-22s %s" % (label, repr(got), "ok" if ok else "WANT %r" % (want,)))
    return ok


def main():
    good = True
    r = parse.parse_out(read("scf_insulator.out"))
    good &= check("insulator: version", r.get("version"), "7.6")
    good &= check("insulator: total energy", r.get("energy_ry"), -22.80493136)
    good &= check("insulator: energy in eV", round(r.get("energy_ev", 0), 4), -310.2769, 1e-3)
    good &= check("insulator: SCF iterations", r.get("scf_iterations"), 9)
    good &= check("insulator: highest occupied", r.get("homo_ev"), 5.9211)
    good &= check("insulator: lowest unoccupied", r.get("lumo_ev"), 6.6312)
    good &= check("insulator: total force", r.get("total_force"), 0.0)
    good &= check("insulator: k points", r.get("nk"), 10)
    good &= check("insulator: bands", r.get("nbands"), 16)
    good &= check("insulator: plane waves", r.get("npw"), 1153)
    good &= check("insulator: QE RAM estimate", r.get("qe_ram_gb"), 1.20)
    good &= check("insulator: wall time", round(r.get("wall_s", 0), 2), 1.45, 1e-2)
    good &= check("insulator: status", r.get("status"), "Terminated normally")

    r = parse.parse_out(read("scf_metal.out"))
    good &= check("metal: Fermi energy", r.get("fermi_ev"), 8.4213)
    good &= check("metal: SCF iterations", r.get("scf_iterations"), 14)
    good &= check("metal: total force", r.get("total_force"), 0.031204)
    good &= check("metal: wall time", round(r.get("wall_s", 0), 2), 13.55, 1e-2)

    r = parse.parse_out(read("relax.out"))
    good &= check("relax: BFGS converged", r.get("relax_converged"), True)
    good &= check("relax: BFGS steps", r.get("relax_steps"), 5)
    good &= check("relax: final energy", r.get("final_energy_ry"), -41.7732119)
    good &= check("relax: total force", r.get("total_force"), 0.000812)

    r = parse.parse_out(read("failure.out"))
    good &= check("failure: status", r.get("status"), "stopped in c_bands")
    good &= check("failure: no total energy", "energy_ry" in r, False)

    print("\n%s" % ("all checks passed" if good else "SOME CHECKS FAILED"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
