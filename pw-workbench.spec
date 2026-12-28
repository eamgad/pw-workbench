# PyInstaller spec for a single-file Windows build of PW Workbench.
#   python -m pip install pyinstaller
#   python -m PyInstaller pw-workbench.spec
#
# The exe carries the version the app itself declares in pw_workbench/__init__.py,
# so a new release needs no edit here. The file comes out as
#     dist/PW-Workbench-<version>.exe
# and needs no Python and no Qt install.
import os
import re

_root = SPECPATH
with open(os.path.join(_root, 'pw_workbench', '__init__.py'), encoding='utf-8') as _fh:
    _found = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', _fh.read(), re.M)
if not _found:
    raise SystemExit('no __version__ in pw_workbench/__init__.py')
_version = _found.group(1)

a = Analysis(
    ['packaging/entry.pyw'],
    pathex=['.'],
    binaries=[],
    datas=[('pw_workbench/assets', 'pw_workbench/assets')],
    hiddenimports=['matplotlib.backends.backend_qtagg'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'PyQt5', 'PyQt6', 'PySide2'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PW-Workbench-%s' % _version,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=None,
)
