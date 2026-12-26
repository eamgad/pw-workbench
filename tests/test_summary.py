"""The summary rows, built from the saved fixtures rather than from a window."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import summary

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def read(name):
    with open(os.path.join(HERE, name), errors="replace") as fh:
        return fh.read()


def main():
    rows = summary.rows([("01_scf", read("scf_insulator.out"))],
                        natoms=2, header=[("run folder", "/tmp/x"), ("status", "done")])
    text = "\n".join(rows)
    print(text)
    must = ["per atom", "gap", "k points", "plane waves", "QE RAM estimate", "wall time", "run folder"]
    missing = [m for m in must if m not in text]
    conv = summary.convergence_rows([30, 40, 50], [-22.70, -22.80, -22.80493136])
    print("\n".join(conv))
    ok = not missing and "Convergence against" in "\n".join(conv)
    print("\n%s" % ("summary checks passed" if ok else "MISSING: %s" % missing))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
