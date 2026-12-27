"""Packs the program into one file for Android phones: "dist/Drawing Robot.apk". On Linux, in this folder:

    python3.14 build_apk.py            for phones (64 bit, Android 10 or newer)
    python3.14 build_apk.py x86_64     for a simulated phone on a PC

Needs Python 3.14 (what it compiles goes into the app), Java 17 or newer (JDK), cmake, ninja, nasm and unzip. The first run fetches the
parts others made into ../.build/apk (4 GB): Python, NumPy, PyJNIus and Qt come ready for Android, Pillow is compiled. Java starts the
app (android/java), android/main.c starts Python, and the rest is the same program as on Windows.
"""
import compileall
import fnmatch
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from py_compile import PycInvalidationMode

from packing import HERE, VERSION, licences

PHONE = sys.argv[1:] != ["x86_64"]
ABI, CPU = ("arm64-v8a", "aarch64") if PHONE else ("x86_64", "x86_64")
OLDEST, MADE_FOR = 29, 35                       # Android versions: 10, the oldest that Qt's files for Python run on, and 15
QT = "Core", "Gui", "Widgets", "Svg"            # the parts of Qt that the program uses; android/res/values/libs.xml names them too
ANDROID = HERE / "android"
PARTS = Path(os.environ.get("APK_PARTS", HERE.parent / ".build/apk")).resolve()
MADE = PARTS / f"made-{ABI}"
WHEEL = ABI.replace("-", "_")                   # as Python's packages write it
OUT = HERE / "dist" / f"Drawing Robot{'' if PHONE else ' x86_64'}.apk"

PYTHON, PYSIDE, PILLOW, JPEG, WEBP, LCMS, NDK = "3.14.8-0", "6.12.1", "13.0.0", "3.2.0", "1.6.0", "2.19.1", "r30"      # NDK: the one that PySide6 was made with
MAVEN = f"https://repo1.maven.org/maven2/com/chaquo/python/target/{PYTHON}/target-{PYTHON}"
PYPI, GITHUB, GOOGLE = "https://files.pythonhosted.org/packages", "https://github.com", "https://dl.google.com/android/repository"
QT_IO = "https://download.qt.io/official_releases/QtForPython"
FROM = {                                        # where each part comes from, and its SHA-256
    "library": (f"{MAVEN}-stdlib.zip", "ee75692740405f62f4d0ca54e3838d17cf663b76d7f617edaf392d7f0afe1faf"),
    "jnius-java": (f"{PYPI}/95/17/a241fdb4ab3316d6d342bc6338293095b14a9f117a023da63424acef1f62/pyjnius-1.9.0.tar.gz",
                   "038511848c8a4c6a85b8788274b7eec4b2c78ecd5651cd05b8ea864a42c22d64"),
    "pillow": (f"{PYPI}/ce/a4/9cc30690a394a8305e8be4c9036aa16d0dfddadd09079860b582f562496d/pillow-{PILLOW}.tar.gz",
               "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510"),
    "jpeg": (f"{GITHUB}/libjpeg-turbo/libjpeg-turbo/releases/download/{JPEG}/libjpeg-turbo-{JPEG}.tar.gz",
             "6f30092cef9fb839779646608f4ee14ae3cbac989c47fa05e841b0841f09878e"),
    "webp": (f"{GITHUB}/webmproject/libwebp/archive/refs/tags/v{WEBP}.tar.gz", "93a852c2b3efafee3723efd4636de855b46f9fe1efddd607e1f42f60fc8f2136"),
    "lcms": (f"{GITHUB}/mm2/Little-CMS/releases/download/lcms{LCMS}/lcms2-{LCMS}.tar.gz", "bfc54f7bab59fbc921012014a8032e4cba4abd46db47d46b76416a8c0b2815c8"),
    "ndk": (f"{GOOGLE}/android-ndk-{NDK}-linux.zip", "753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2"),
    "sdk-tools": (f"{GOOGLE}/build-tools_r{MADE_FOR}_linux.zip", "bd3a4966912eb8b30ed0d00b0cda6b6543b949d5ffe00bea54c04c81e1561d88"),
    "sdk": (f"{GOOGLE}/platform-{MADE_FOR}_r02.zip", "0988cacad01b38a18a47bac14a0695f246bc76c1b06c0eeb8eb0dc825ab0c8e0"),
    **({"python": (f"{MAVEN}-{ABI}.zip", "13e1b17b2bd52983e13bf830a47317109f51a00ed23ecd91e8bc7d007c3f9033"),
        "numpy": (f"{PYPI}/e9/38/f7abab5f5a48866da203ab54b8426da301446899eb43068c2fb00d7321c6/numpy-2.6.0rc1-cp314-cp314-android_24_{WHEEL}.whl",
                  "99dbf744bb76b49722dd50f2b8b7137e5f683a37a4653c3e6771ae4a8e93a104"),
        "jnius": (f"{PYPI}/2b/44/f69a886b8071e9c4f53137a14af39d63c0e312c1412997fd13d3954626d7/pyjnius-1.9.0-cp314-cp314-android_24_{WHEEL}.whl",
                  "b75c19dec33cf7b255333b3b447dc2e3a55d8da1e695445f8cdba307df5e7e68"),
        "pyside": (f"{QT_IO}/pyside6/pyside6-{PYSIDE}-{PYSIDE}-cp310-abi3-android_{CPU}.whl", "c6bc0410f327d26508e5ed906ae73b5d0bd665824237a79e7e83eff9da20dae5"),
        "shiboken": (f"{QT_IO}/shiboken6/shiboken6-{PYSIDE}-{PYSIDE}-cp310-abi3-android_{CPU}.whl", "4ebb902c62b73b24785f250b307130061b33af685c461a9c087f170af1c29fce"),
        } if PHONE else {
        "python": (f"{MAVEN}-{ABI}.zip", "1708385fd325d69efd95b97c2c0006840d2f6a756426e6c20b0dd6fa1bdcfe0f"),
        "numpy": (f"{PYPI}/7e/81/cb10e05998c953f04ae620f48082d0d28400d5358032bd1e48d42ef48503/numpy-2.6.0rc1-cp314-cp314-android_24_{WHEEL}.whl",
                  "d6a575413ed77e682fb75c25d70d8c9fc6e1fd7959de9397c553319914f2e0d0"),
        "jnius": (f"{PYPI}/9b/bd/e558125ef40e04f3032a7c4c9b32a08b963c757140f61cfd6c938be8bc01/pyjnius-1.9.0-cp314-cp314-android_24_{WHEEL}.whl",
                  "529ad706eba5684008b2d028c41c4e77e24ffae49631afd0e886b04f3f2f2a17"),
        "pyside": (f"{QT_IO}/pyside6/pyside6-{PYSIDE}-{PYSIDE}-cp310-abi3-android_{CPU}.whl", "2cb2d808a7c9de5dfe265b569201734ae2ecb7da247f68fb502ef37da7a3daa1"),
        "shiboken": (f"{QT_IO}/shiboken6/shiboken6-{PYSIDE}-{PYSIDE}-cp310-abi3-android_{CPU}.whl", "203c7cddf05cf5fbd6605140269b159a9344c0e6a178fa0b95fcb8c4247bfc77"),
        }),
}


def run(*command, **more):
    return subprocess.run([str(c) for c in command], check=True, **more)


def part(name):
    """The folder of something others made: fetched once, compared with its checksum, and unpacked."""
    url, known = FROM[name]
    file = PARTS / url.rsplit("/", 1)[1]
    folder, half = Path(f"{file}.files"), Path(f"{file}.half")
    if not folder.exists():
        PARTS.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(half, ignore_errors=True)
        half.mkdir()
        if not file.exists():
            print("Fetching", url)
            with urllib.request.urlopen(url) as web, open(half / "file", "wb") as f:
                shutil.copyfileobj(web, f, 1 << 20)
            (half / "file").rename(file)
        with open(file, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != known:
                sys.exit(f"{file} isn't the file it should be. Delete it and try again.")
        run(*(("tar", "xf", file, "-C", half) if file.suffix == ".gz" else ("unzip", "-q", file, "-d", half)))
        half.rename(folder)
    return folder


def cmake(source, folder, *options, install=False):
    """Compile for the phone."""
    run("cmake", "-S", source, "-B", folder, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", f"-DANDROID_ABI={ABI}", f"-DANDROID_PLATFORM={OLDEST}",
        f"-DCMAKE_TOOLCHAIN_FILE={ndk()}/build/cmake/android.toolchain.cmake", f"-DCMAKE_INSTALL_PREFIX={MADE}", *options, stdout=subprocess.DEVNULL)
    run("cmake", "--build", folder, "--", "--quiet", *["install"] * install, stdout=subprocess.DEVNULL)
    return folder


def ndk(tool=""):
    folder = part("ndk") / f"android-ndk-{NDK}"
    return folder / "toolchains/llvm/prebuilt/linux-x86_64" / tool if tool else folder


def compiled():
    """main.c and Pillow, as .so files."""
    if not (MADE / "lib").exists():
        cmake(part("jpeg") / f"libjpeg-turbo-{JPEG}", MADE / "jpeg", "-DENABLE_SHARED=0", "-DWITH_TURBOJPEG=0", "-DWITH_TOOLS=0", install=True)
        cmake(part("webp") / f"libwebp-{WEBP}", MADE / "webp", *(f"-DWEBP_BUILD_{x}=0" for x in (
            "ANIM_UTILS", "CWEBP", "DWEBP", "GIF2WEBP", "IMG2WEBP", "VWEBP", "WEBPINFO", "WEBPMUX", "EXTRAS")), install=True)
    return cmake(ANDROID, MADE / "ours", f"-DPYTHON={part('python')}", f"-DPILLOW={part('pillow')}/pillow-{PILLOW}", f"-DLCMS={part('lcms')}/lcms2-{LCMS}",
                 f"-DMADE={MADE}")


# What nobody needs on the phone: tests, notes for programmers, and Python's parts for encrypted connections and databases.
SPARE = ["*/tests/*", "*.pyi", "*.pxd", "*.typed", "*.a", "*/__pycache__/*", "*/include/*", "*/pkgconfig/*", "*/_examples/*", "numpy/f2py/*",
         "numpy/*/_simd.*", "numpy/*/_*_tests.*", "config-3.14-*", "_pyrepl/*", "*sqlite3*", "*ssl.*", "_hashlib.*", "_zstd.*", "*xx*",
         "_remote_debugging.*", "PIL/*Tk*", "PIL/ImageQt.*"]


def python_files(ours):
    """Everything Python reads, compiled, in one folder: its library, the packages and the program."""
    out = MADE / "python"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    def take(folder, *names):
        for name in names:
            for file in sorted(folder.glob(name)):
                for f in [file] if file.is_file() else file.rglob("*"):
                    to = f.relative_to(folder)
                    if f.is_file() and not any(fnmatch.fnmatch(str(to), s) for s in SPARE):
                        (out / to).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(f, out / to)
    take(part("library"), "*")
    take(part("python") / "lib-dynload" / ABI, "*")
    take(part("numpy"), "numpy", "numpy.libs")
    take(part("jnius"), "jnius", "jnius_config")
    take(part("shiboken"), "shiboken6/*.py", "shiboken6/Shiboken.abi3.so")
    take(part("pyside"), "PySide6/*.py", "PySide6/support", *(f"PySide6/Qt{q}.abi3.so" for q in QT))
    take(part("pillow") / f"pillow-{PILLOW}" / "src", "PIL")
    for f in ours.glob("_*.so"):
        shutil.copyfile(f, out / "PIL" / f.name)
    take(HERE, "drawing_robot")
    source = [part("pillow") / f"pillow-{PILLOW}", part("jpeg") / f"libjpeg-turbo-{JPEG}", part("webp") / f"libwebp-{WEBP}", part("lcms") / f"lcms2-{LCMS}"]
    licences(out / "drawing_robot/assets/licences.txt", ".so", [
        ("Python, https://www.python.org", [Path(os.__file__).parent / "LICENSE.txt"]),
        ("NumPy, https://numpy.org", sorted(f for f in part("numpy").glob("*.dist-info/licenses/**/*") if f.is_file())),
        ("Pillow, https://python-pillow.github.io", [source[0] / "LICENSE"]), ("libjpeg-turbo, https://libjpeg-turbo.org", [source[1] / "LICENSE.md", source[1] / "README.ijg"]),
        ("libwebp, https://chromium.googlesource.com/webm/libwebp", [source[2] / "COPYING"]), ("Little CMS, https://www.littlecms.com", [source[3] / "LICENSE"]),
        ("PyJNIus, https://github.com/kivy/pyjnius", list(part("jnius").glob("*.dist-info/licenses/LICENSE")))])
    if not compileall.compile_dir(out, quiet=1, legacy=True, workers=0, stripdir=str(out), invalidation_mode=PycInvalidationMode.UNCHECKED_HASH):
        sys.exit("Python couldn't compile everything")
    for f in out.rglob("*.py"):
        f.unlink()
    return out


def libraries(ours, python):
    """The .so files that lie beside the program: Qt, Python and what they need themselves. Android's own are on every phone."""
    system = ndk(f"sysroot/usr/lib/{CPU}-linux-android")
    folders = [ours, part("python") / "jniLibs" / ABI, part("pyside") / "PySide6/Qt/lib", part("pyside") / "PySide6", part("shiboken") / "shiboken6", system]
    there = {f.name: f for folder in reversed(folders) for f in folder.glob("*.so")}
    android = {f.name: f for f in (system / str(OLDEST)).glob("*.so")}
    plugin = part("pyside") / f"PySide6/Qt/plugins/platforms/libplugins_platforms_qtforandroid_{ABI}.so"
    inside = {f.name: f for f in python.rglob("*.so")}
    take, look, wanted = {plugin.name: plugin}, [plugin, *inside.values()], [f"libmain_{ABI}.so"] + [f"libQt6{q}_{ABI}.so" for q in QT]
    while look or wanted:
        while look:
            said = run(ndk("bin/llvm-readelf"), "-d", look.pop(), capture_output=True, text=True).stdout
            wanted += re.findall(r"\(NEEDED\).*\[(.+)\]", said)
        name = wanted.pop()
        if name not in android and name not in inside and name not in take:
            take[name] = there[name]
            look.append(there[name])
    # the linker finds out whether every function that they call is in one of them, or in the oldest Android
    run(ndk("bin/clang"), f"--target={CPU}-linux-android{OLDEST}", "-shared", "-Wl,--no-allow-shlib-undefined", "-o", os.devnull,
        *take.values(), *inside.values(), *android.values())
    return take.values()


def java(tools, android):
    """The app's Java part with Qt's, as Android reads it, and the pictures and texts from android/res."""
    out = MADE / "java"
    shutil.rmtree(out, ignore_errors=True)
    (out / "classes").mkdir(parents=True)
    a, b, *c = [int(n) for n in VERSION.split(".")] + [0, 0]
    run(tools / "aapt2", "compile", "--dir", ANDROID / "res", "-o", out / "res.zip")
    run(tools / "aapt2", "link", "-o", out / "app.apk", "-I", android, "--manifest", ANDROID / "AndroidManifest.xml", "--java", out / "names", out / "res.zip",
        "--min-sdk-version", OLDEST, "--target-sdk-version", MADE_FOR, "--version-name", VERSION, "--version-code", a * 10000 + b * 100 + c[0])
    jars = [part("pyside") / "PySide6/jar" / f for f in ("Qt6Android.jar", "Qt6AndroidBindings.jar")]
    run("javac", "-nowarn", "--release", 17, "-encoding", "utf8", "-cp", os.pathsep.join(map(str, [android, *jars])), "-d", out / "classes",
        *ANDROID.glob("java/**/*.java"), *(out / "names").rglob("*.java"), *part("jnius-java").glob("*/jnius/src/org/jnius/NativeInvocationHandler.java"))
    run("java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", OLDEST, "--lib", android, "--output", out,
        *(out / "classes").rglob("*.class"), *jars)
    return out / "app.apk", out / "classes.dex"


def pack(python, libs, app, classes, tools):
    """All of it in one signed file."""
    made = MADE / "python.zip"
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(python.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(python))
    with zipfile.ZipFile(app, "a", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(classes, "classes.dex")
        z.write(made, "assets/python.zip", zipfile.ZIP_STORED)
        for f in sorted(libs):
            stripped = MADE / "stripped.so"
            run(ndk("bin/llvm-strip"), "--strip-unneeded", "-o", stripped, f)
            z.write(stripped, f"lib/{ABI}/{f.name}")
    OUT.parent.mkdir(exist_ok=True)
    run(tools / "zipalign", "-f", 4, app, OUT)
    # Android only takes an update that is signed with the same key, so the key is kept here for everyone to see. It proves nothing about who made the app.
    run(tools / "apksigner", "sign", "--ks", ANDROID / "debug.keystore", "--ks-pass", "pass:android", "--v4-signing-enabled", "false", OUT)
    print(f"{OUT}: {OUT.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    if sys.version_info[:2] != (3, 14):
        sys.exit("This needs Python 3.14, the version that goes into the app.")
    ours = compiled()
    files = python_files(ours)
    sdk = part("sdk-tools") / "android-15", part("sdk") / f"android-{MADE_FOR}/android.jar"
    pack(files, libraries(ours, files), *java(*sdk), sdk[0])
