# Packs the program into one file: dist/Drawing Robot.exe. On Windows, in this folder:
#   python -m pip install -r requirements.txt
#   python -m PyInstaller --noconfirm drawing_robot.spec
# On Linux: ./build_exe.sh does the same with Wine.
import re
import sys
from importlib.metadata import distribution
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vi

sys.path.insert(0, SPECPATH)
from packing import HERE, VERSION, licences


def licence(package):
    return next(Path(f.locate()) for f in distribution(package).files if f.name.startswith("LICENSE") and "dist-info" in str(f))


def version():
    n = tuple(([int(x) for x in VERSION.split(".")] + [0] * 4)[:4])
    words = {"FileDescription": "Drawing Robot", "ProductName": "Drawing Robot", "FileVersion": VERSION, "ProductVersion": VERSION, "OriginalFilename": "Drawing Robot.exe"}
    return vi.VSVersionInfo(vi.FixedFileInfo(n, n), [vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in words.items()])]),
                                                     vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])])


# parts of Qt and Python that come along but are never used: without them the file is much smaller and starts sooner
SPARE = re.compile(r"opengl32sw|d3dcompiler|qt6(network|opengl|pdf|qml|quick|virtual)|qtnetwork|translations|plugins.(imageformats|iconengines|styles|tls|network|"
                   r"platforminput|generic)|qdirect2d|qminimal|qoffscreen|_avif", re.I)

texts = licences(Path(workpath) / "licences.txt", ".dll and .pyd", [
    ("Python, https://www.python.org", [Path(sys.base_prefix) / "LICENSE.txt"]), ("NumPy, https://numpy.org", [licence("numpy")]),
    ("Pillow, https://python-pillow.github.io", [licence("pillow")]), ("pySerial, https://github.com/pyserial/pyserial", [HERE / "licences/pyserial.txt"])])
a = Analysis([str(HERE / "run.py")], pathex=[str(HERE)],
             datas=[(str(HERE / "drawing_robot" / "assets"), "drawing_robot/assets"), (texts, "drawing_robot/assets")],
             hiddenimports=["secrets"],                     # numpy.random asks for it from compiled code, where PyInstaller cannot see it
             excludes=["tkinter", "unittest", "pydoc", "doctest", "sqlite3", "ssl", "_ssl", "_hashlib", "PySide6.QtNetwork", "PIL.ImageTk", "PIL.ImageQt", "PIL.AvifImagePlugin", "setuptools",
                       "pytest"])
a.binaries = [b for b in a.binaries if not SPARE.search(b[0])]
a.datas = [d for d in a.datas if not SPARE.search(d[0])]
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="Drawing Robot", icon=str(HERE / "icon.ico"), version=version(), console=False, upx=False)
