# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for DrayspoStudio.exe (one folder, no console). Built by .github/workflows/release-studio.yml:
#   pyinstaller tools/studio/build/studio.spec --noconfirm --distpath build/dist --workpath build/work
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

HERE = Path(SPECPATH).resolve().parent          # tools/studio
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
nums = ([int(x) for x in VERSION.split(".")] + [0, 0, 0, 0])[:4]   # Windows wants four numbers: 1.0 → 1.0.0.0

# Windows "Details" tab: product name and version.
version_file = Path(workpath) / "version_info.txt"
version_file.parent.mkdir(parents=True, exist_ok=True)
version_file.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(nums[:4])}, prodvers={tuple(nums[:4])}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Dray McFarlane'),
      StringStruct('FileDescription', 'Drayspo Studio'),
      StringStruct('FileVersion', '{VERSION}'),
      StringStruct('InternalName', 'DrayspoStudio'),
      StringStruct('OriginalFilename', 'DrayspoStudio.exe'),
      StringStruct('ProductName', 'Drayspo Studio'),
      StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""", encoding="utf-8")

hidden = ["keyring.backends.Windows", "win32com", "win32com.client", "pythoncom", "pywintypes", "PIL._tkinter_finder"]
try:
    hidden += collect_submodules("winrt")
except Exception:
    pass

a = Analysis(
    [str(HERE / "studio.py")],
    pathex=[str(HERE)],
    datas=[
        (str(HERE / "VERSION"), "."),
        (str(HERE / "CHANGELOG.md"), "."),
        (str(HERE / "studio.ico"), "."),
        (str(HERE / "studio.png"), "."),
        (str(HERE / "assets" / "splash"), "assets/splash"),
    ],
    hiddenimports=hidden,
    excludes=["numpy", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DrayspoStudio",
    console=False,
    icon=str(HERE / "studio.ico"),
    version=str(version_file),
)
coll = COLLECT(exe, a.binaries, a.datas, name="DrayspoStudio")
