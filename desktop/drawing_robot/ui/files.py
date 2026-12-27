"""Files the user chose. A phone hands them out as addresses, content://…, that only Qt can read and write."""
from pathlib import Path

from PySide6.QtCore import QFile, QFileInfo, QStandardPaths


def name_of(path):
    return QFileInfo(path).fileName() if "://" in path else Path(path).name


def local(path):
    """The same file where everything else can read it: for an address a copy, which stays until the next one."""
    if "://" not in path:
        return path
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / "opened"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    to = folder / Path(name_of(path)).name
    if not QFile(path).copy(str(to)):
        raise OSError(0, "the phone doesn’t hand it over")
    return str(to)


def store(path, data):
    if "://" not in path:
        return Path(path).write_bytes(data)
    f = QFile(path)
    if not f.open(QFile.OpenModeFlag.WriteOnly | QFile.OpenModeFlag.Truncate) or f.write(data) != len(data) or not f.flush():
        raise OSError(0, f.errorString())
    f.close()
