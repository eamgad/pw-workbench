"""The Windows exe is named after the version the app declares.

The defect this locks down: the spec hardcoded name='PW-Workbench', so the file
the runner produced carried no version at all and the release asset could not
tell 0.3.5 from 0.2.4 by name. The name now comes from pw_workbench/__init__.py,
so a release needs no edit in the spec.

PyInstaller is not needed: the spec is executed here with stub Analysis, PYZ and
EXE, which is exactly what PyInstaller itself does with it.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "pw-workbench.spec")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "build-windows.yml")


class Stub:
    """Stands in for Analysis, PYZ and EXE, and remembers what it was given."""

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kw = kwargs
        self.pure = []
        self.scripts = []
        self.binaries = []
        self.datas = []


def run_spec():
    with open(SPEC, encoding="utf-8") as fh:
        source = fh.read()
    namespace = {"SPECPATH": ROOT, "Analysis": Stub, "PYZ": Stub, "EXE": Stub}
    exec(compile(source, SPEC, "exec"), namespace)          # noqa: S102 - the spec is ours
    return namespace


def declared_version():
    with open(os.path.join(ROOT, "pw_workbench", "__init__.py"), encoding="utf-8") as fh:
        return re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', fh.read(), re.M).group(1)


def main():
    version = declared_version()
    assert re.match(r"^\d+\.\d+\.\d+$", version), "version looks odd: %r" % version

    ns = run_spec()
    name = ns["exe"].kw.get("name")
    assert name == "PW-Workbench-%s" % version, "the exe is named %r, not after %s" % (name, version)
    assert "PW-Workbench" != name, "the name still carries no version"
    assert ns["exe"].kw.get("console") is False, "the build must stay windowed"
    print("spec: the exe is named %s.exe, taken from pw_workbench/__init__.py" % name)

    # a different version in the package must change the name with no edit anywhere
    original = ns["exe"].kw["name"]
    swapped = os.path.join(ROOT, "pw_workbench", "__init__.py")
    text = open(swapped, encoding="utf-8").read()
    try:
        open(swapped, "w", encoding="utf-8").write(
            re.sub(r'(__version__\s*=\s*)["\'][^"\']+["\']', r'\1"9.9.9"', text))
        ns2 = run_spec()
        assert ns2["exe"].kw["name"] == "PW-Workbench-9.9.9", \
            "the name did not follow the version: %r" % ns2["exe"].kw["name"]
    finally:
        open(swapped, "w", encoding="utf-8").write(text)
    assert run_spec()["exe"].kw["name"] == original, "the version file was not restored"
    print("a version bump alone renames the exe, and the file was restored")

    # the workflow has to look for that name, not for the old fixed one
    flow = open(WORKFLOW, encoding="utf-8").read()
    assert "dist/PW-Workbench-*.exe" in flow, "the workflow does not glob for the versioned exe"
    assert "dist/PW-Workbench.exe" not in flow, "the workflow still names the unversioned file"
    assert "dist/PW-Workbench-*.exe" in flow.split("Attach the exe to the release")[1], \
        "the release step does not use the glob"
    print("workflow: every dist path globs PW-Workbench-*.exe, the old fixed name is gone")

    # the spec must still bundle the assets and the Qt backend
    datas = str(ns["a"].kw.get("datas"))
    assert "pw_workbench/assets" in datas, datas
    assert "matplotlib.backends.backend_qtagg" in str(ns["a"].kw.get("hiddenimports"))
    print("spec: assets and the Qt backend are still bundled")
    print("packaging checks passed")


if __name__ == "__main__":
    main()
