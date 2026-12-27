"""What the .exe and the .apk share when they are packed: the version, and one text file with the licences of everything in them that others made."""
import re
from pathlib import Path

HERE = Path(__file__).parent
VERSION = re.search(r'__version__ = "([\d.]+)"', (HERE / "drawing_robot" / "__init__.py").read_text("utf8"))[1]


def licences(out, files, others):
    """files: as what Qt's parts lie beside the program; others: what else is in there, as (name, [files with the licence])."""
    parts = [
        (f"Qt 6 and PySide6, https://www.qt.io\nUnder the GNU Lesser General Public License, version 3. The program uses them as separate files ({files}), "
         "so they can be exchanged; how to build it is in https://github.com/Crimso-n/Plotter", [HERE / "licences/LGPL-3.txt", HERE / "licences/GPL-3.txt"]),
        ("The letters of the window: Saira", [HERE.parent / "docs/Saira-OFL.txt"]),
        ("The handwriting: EMS Felix and EMS Allure", [HERE.parent / "docs/fonts-OFL.txt"]), *others]
    line = "=" * 40                         # so short that it fits on a phone
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("Drawing Robot is made with the work of others. Thank you.\n\n" + "\n\n".join(
        f"{line}\n{head}\n{line}\n\n" + "\n\n".join(p.read_text("utf8") for p in texts) for head, texts in parts), "utf8")
    return str(out)
