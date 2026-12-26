# PyInstaller spec for a single-file Windows build of PW Workbench.
#   python -m pip install pyinstaller
#   pyinstaller pw-workbench.spec
# The result is dist/PW-Workbench.exe, which needs no Python and no Qt install.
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
    name='PW-Workbench',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=None,
)
