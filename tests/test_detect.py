"""Finding Quantum ESPRESSO on either platform, checked without either one.

The Windows cases are simulated by passing the suffix explicitly, so the file
names and the folder layout can be tested from Linux.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pw_workbench import detect


def check(label, got, want):
    ok = got == want
    print("%-46s %-28s %s" % (label, repr(got), "ok" if ok else "WANT %r" % (want,)))
    return ok


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("")


def main():
    good = True
    good &= check("pw.x on Linux", detect.exe_filename("pw.x", ".x"), "pw.x")
    good &= check("pw.x on Windows", detect.exe_filename("pw.x", ".exe"), "pw.exe")
    good &= check("projwfc.x on Windows", detect.exe_filename("projwfc.x", ".exe"), "projwfc.exe")

    # a Windows-style unpack: <root>\bin\pw.exe beside the DLLs, and a pseudo folder
    with tempfile.TemporaryDirectory() as root:
        for name in ("pw.exe", "bands.exe", "dos.exe", "projwfc.exe", "mpiexec.exe"):
            touch(os.path.join(root, "bin", name))
        touch(os.path.join(root, "pseudo", "Si.pbe-n-rrkjus_psl.1.0.0.UPF"))
        found = detect.scan_folder(root, ".exe")
        good &= check("Windows folder: pw.exe", found.get("pw.x"), os.path.join(root, "bin", "pw.exe"))
        good &= check("Windows folder: projwfc.exe", found.get("projwfc.x"),
                      os.path.join(root, "bin", "projwfc.exe"))
        good &= check("Windows folder: mpiexec", found.get("mpirun"),
                      os.path.join(root, "bin", "mpiexec.exe"))
        good &= check("Windows folder: pseudo dir", found.get("pseudo_dir"),
                      os.path.join(root, "pseudo"))

    # a Linux build: the executables sit in bin/ with no suffix
    with tempfile.TemporaryDirectory() as root:
        for name in ("pw.x", "bands.x", "dos.x", "projwfc.x"):
            touch(os.path.join(root, "bin", name))
        found = detect.scan_folder(root, ".x")
        good &= check("Linux folder: pw.x", found.get("pw.x"), os.path.join(root, "bin", "pw.x"))
        good &= check("Linux folder: no mpiexec", "mpirun" in found, False)

    # an empty folder says so rather than guessing
    with tempfile.TemporaryDirectory() as root:
        good &= check("empty folder finds nothing", detect.scan_folder(root, ".exe"), {})

    good &= check("memory is readable here", detect.total_memory_bytes() > 0, True)

    # pseudopotential names, as the QE library ships them
    files = ["Si.pz-vbc.UPF", "Si.pbe-n-rrkjus_psl.1.0.0.UPF", "O.pbe-n-kjpaw_psl.1.0.0.UPF",
             "C.pz-vbc.UPF"]
    good &= check("Si picks the PBE set", detect.match_pseudo("Si", files),
                  "Si.pbe-n-rrkjus_psl.1.0.0.UPF")
    good &= check("O picks its own file", detect.match_pseudo("O", files),
                  "O.pbe-n-kjpaw_psl.1.0.0.UPF")
    good &= check("C picks its own file", detect.match_pseudo("C", files), "C.pz-vbc.UPF")
    good &= check("upper-case .UPF alone", detect.match_pseudo("Si", ["Si.pz-vbc.UPF"]),
                  "Si.pz-vbc.UPF")
    good &= check("lower-case file name", detect.match_pseudo("Si", ["si.pz-vbc.upf"]),
                  "si.pz-vbc.upf")
    good &= check("dash form", detect.match_pseudo("Si", ["Si-pz-vbc.UPF"]), "Si-pz-vbc.UPF")
    good &= check("missing element", detect.match_pseudo("Fe", files), None)
    good &= check("no file is mistaken for another element",
                  detect.match_pseudo("S", ["Si.pz-vbc.UPF"]), None)

    # explicit settings win, and are reported under the canonical names
    with tempfile.TemporaryDirectory() as root:
        pw = os.path.join(root, "pw.x")
        touch(pw)
        bins = detect.find_binaries({"pw": pw})
        good &= check("explicit pw.x is used", bins.get("pw.x"), pw)

    print("\n%s" % ("all checks passed" if good else "SOME CHECKS FAILED"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
