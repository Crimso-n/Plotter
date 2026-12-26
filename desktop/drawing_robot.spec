# Packs the program into one file: dist/Drawing Robot.exe. On Windows, in this folder:
#   python -m pip install -r requirements.txt
#   python -m PyInstaller --noconfirm drawing_robot.spec
# On Linux: ./build_exe.sh does the same with Wine.
import re
import sys
from importlib.metadata import distribution
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vi

HERE = Path(SPECPATH)
VERSION = re.search(r'__version__ = "([\d.]+)"', (HERE / "drawing_robot" / "__init__.py").read_text("utf8"))[1]


def licences():
    """One text file with the licences of everything in the .exe that others made."""
    def of(package):
        return next(Path(f.locate()) for f in distribution(package).files if f.name.startswith("LICENSE") and "dist-info" in str(f))
    parts = [
        ("Qt 6 and PySide6, https://www.qt.io\nUnder the GNU Lesser General Public License, version 3. The program uses them as separate files (.dll and .pyd), "
         "so they can be exchanged; how to build it is in https://github.com/Crimso-n/Plotter", [HERE / "licences/LGPL-3.txt", HERE / "licences/GPL-3.txt"]),
        ("The letters of the window: Saira", [HERE.parent / "docs/Saira-OFL.txt"]),
        ("The handwriting: EMS Felix and EMS Allure", [HERE.parent / "docs/fonts-OFL.txt"]),
        ("Python, https://www.python.org", [Path(sys.base_prefix) / "LICENSE.txt"]), ("NumPy, https://numpy.org", [of("numpy")]),
        ("Pillow, https://python-pillow.github.io", [of("pillow")]), ("pySerial, https://github.com/pyserial/pyserial", [HERE / "licences/pyserial.txt"])]
    out = Path(workpath) / "licences.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    line = "=" * 78
    out.write_text("Drawing Robot is made with the work of others. Thank you.\n\n" + "\n\n".join(
        f"{line}\n{head}\n{line}\n\n" + "\n\n".join(p.read_text("utf8") for p in files) for head, files in parts), "utf8")
    return str(out)


def version():
    n = tuple(([int(x) for x in VERSION.split(".")] + [0] * 4)[:4])
    words = {"FileDescription": "Drawing Robot", "ProductName": "Drawing Robot", "FileVersion": VERSION, "ProductVersion": VERSION, "OriginalFilename": "Drawing Robot.exe"}
    return vi.VSVersionInfo(vi.FixedFileInfo(n, n), [vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in words.items()])]),
                                                     vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])])


# parts of Qt and Python that come along but are never used: without them the file is much smaller and starts sooner
SPARE = re.compile(r"opengl32sw|d3dcompiler|qt6(network|opengl|pdf|qml|quick|virtual)|qtnetwork|translations|plugins.(imageformats|iconengines|styles|tls|network|"
                   r"platforminput|generic)|qdirect2d|qminimal|qoffscreen|_avif", re.I)

a = Analysis([str(HERE / "run.py")], pathex=[str(HERE)],
             datas=[(str(HERE / "drawing_robot" / "assets"), "drawing_robot/assets"), (licences(), "drawing_robot/assets")],
             hiddenimports=["secrets"],                     # numpy.random asks for it from compiled code, where PyInstaller cannot see it
             excludes=["tkinter", "unittest", "pydoc", "doctest", "sqlite3", "ssl", "_ssl", "_hashlib", "PySide6.QtNetwork", "PIL.ImageTk", "PIL.ImageQt", "PIL.AvifImagePlugin", "setuptools",
                       "pytest"])
a.binaries = [b for b in a.binaries if not SPARE.search(b[0])]
a.datas = [d for d in a.datas if not SPARE.search(d[0])]
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="Drawing Robot", icon=str(HERE / "icon.ico"), version=version(), console=False, upx=False)
