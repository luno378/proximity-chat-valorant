# PyInstaller : fabrique build/pyinstaller/ProximityChat/ (le logiciel et ses bibliothèques).
# Lancer avec installateur/construire.ps1 plutôt que directement.
# Pas d'exe « tout-en-un » ni de compression UPX : ce sont eux qui déclenchent le plus de fausses
# alertes des antivirus.
from pathlib import Path

racine = Path(SPECPATH).parent

a = Analysis(
    [str(racine / "installateur" / "lancer.py")],
    pathex=[str(racine)],
    datas=[
        (str(racine / "logiciel" / "ui"), "logiciel/ui"),
        (str(racine / "logiciel" / "cartes"), "logiciel/cartes"),
    ],
    hiddenimports=["logiciel.capture_coin"],
    excludes=["tkinter", "matplotlib", "PIL", "IPython", "pytest", "scipy", "pandas", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ProximityChat",
    console=False,
    upx=False,
    icon=str(racine / "installateur" / "icone.ico"),
    version=str(racine / "installateur" / "version.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="ProximityChat")
