# PyInstaller build of the desktop app, for Linux, Windows and macOS.
#   python3 docker/fetch_stockfish.py desktop   # this system's Stockfish into .cache/
#   uv run --group desktop pyinstaller --noconfirm desktop/chess-trainer.spec
# The result is a folder, dist/chess-trainer/, with the executable inside; on macOS also
# dist/Chess Trainer.app.
# One folder, not one file: a single file unpacks ~150 MB to a temp folder on every launch.
import re
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'__version__ = "(.+)"', (ROOT / "app" / "__init__.py").read_text()).group(1)
STOCKFISH = ROOT / ".cache" / ("stockfish.exe" if sys.platform == "win32" else "stockfish")
if not STOCKFISH.exists():
    sys.exit(f"missing {STOCKFISH}: run python3 docker/fetch_stockfish.py desktop first")

# The app finds its files next to app/ (app/config.py), so they keep their repo paths.
datas = [
    (str(ROOT / "web"), "web"),
    (str(ROOT / "openings"), "openings"),
    (str(ROOT / "i18n" / "locales.toml"), "i18n"),
    (str(ROOT / "catalog" / "data"), "catalog/data"),
    (str(ROOT / "catalog" / "SOURCE_COMMIT"), "catalog"),
    (str(ROOT / "evals"), "evals"),
    (str(ROOT / "app" / "engine" / "levels.toml"), "app/engine"),
    (str(ROOT / "app" / "db" / "migrations"), "app/db/migrations"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "THIRD_PARTY_LICENSES.md"), "."),
    # Stockfish's build tag and its license and authors, as fetch_stockfish.py leaves them.
    *[(str(ROOT / ".cache" / name), "stockfish") for name in ("VERSION", "Copying.txt", "AUTHORS")],
    (str(ROOT / "desktop" / "icon.png"), "desktop"),
]

a = Analysis(
    [str(ROOT / "desktop" / "launcher.py")],
    pathex=[str(ROOT)],
    # Not on macOS: PyInstaller thins and re-signs every Mach-O it collects, even as data, and
    # its copy of the universal Stockfish lost the embedded network (5.5 MB of ~100 MB) and
    # died with a bus error. It is copied in after the build instead (end of this file).
    binaries=[] if sys.platform == "darwin" else [(str(STOCKFISH), "stockfish")],
    datas=datas,
    # uvicorn picks its loop and protocol modules by name at run time.
    hiddenimports=[
        {"linux": "desktop.qt_window", "darwin": "desktop.cocoa_window"}.get(sys.platform, "json"),
        *collect_submodules("uvicorn"),
    ],
    excludes=["tkinter", "pytest", "playwright", "PIL"],
)

# Qt brings QML modules, 3D, multimedia and ~50 languages the window never uses (~150 MB).
UNUSED_QT = re.compile(
    r"PyQt6/Qt6/(qml/"
    r"|lib/libQt6(Quick3D|QuickControls2|QuickDialogs2|QuickTemplates2|QuickEffects|QuickShapes"
    r"|QuickTimeline|QuickParticles|ShaderTools|Multimedia|Sensors|TextToSpeech|RemoteObjects"
    r"|Test|Pdf|SpatialAudio)"
    r"|translations/(?!qtwebengine_locales/(en-US|pt-BR|es|es-419)\.pak$"
    r"|(qt|qtbase|qtwebengine)_(en|pt_BR|es)\.qm$))"
)
a.binaries = [b for b in a.binaries if not UNUSED_QT.search(b[0].replace("\\", "/"))]
a.datas = [d for d in a.datas if not UNUSED_QT.search(d[0].replace("\\", "/"))]

# Linux takes these from the system, as its video driver does. The build system's are older than a
# newer distribution's driver needs: next to the bundled libstdc++ (Ubuntu 22.04) Ubuntu 26.04's Mesa
# did not load, for lack of GLIBCXX_3.4.31, and the app aborted before its window opened (1.0.1).
# The bundled libgbm did not work with that Mesa either, so the window drew without the GPU.
# libxkbcommon and libxkbcommon-x11 share private structures, so both must be the same version. The
# CI's package has only the first, and Qt found the second in the system: on X11 in Ubuntu 26.04,
# changing the keyboard layout crashed the app (up to 1.0.3). Neither is bundled, whichever of them
# the build system has. scripts/desktop_smoke.py checks it.
SYSTEM_LIBS = {
    "libstdc++.so.6",
    "libgcc_s.so.1",
    "libgbm.so.1",
    "libxkbcommon.so.0",
    "libxkbcommon-x11.so.0",
}
if sys.platform == "linux":
    a.binaries = [b for b in a.binaries if Path(b[0]).name not in SYSTEM_LIBS]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="chess-trainer",
    console=False,
    # web/logo.svg at 1024 px; PyInstaller turns it into .ico (Windows) with Pillow.
    icon=str(ROOT / "desktop" / "icon.png"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="chess-trainer")

# macOS shows an icon and a name only for an .app bundle; Windows takes them from the .exe,
# Linux from a .desktop entry (desktop/README.md).
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Chess Trainer.app",
        icon=str(ROOT / "desktop" / "icon-macos.png"),  # with the margin of macOS's icon grid
        bundle_identifier="io.github.nielsencampos.chess-trainer",
        version=VERSION,
        info_plist={"CFBundleDisplayName": "Chess Trainer", "NSHighResolutionCapable": True},
    )

    # Stockfish, byte for byte, next to its VERSION and license (see Analysis above). The CI
    # signs the whole bundle ad hoc afterwards, which signs it without thinning it.
    for folder in (
        Path(DISTPATH) / "chess-trainer" / "_internal" / "stockfish",
        Path(DISTPATH) / "Chess Trainer.app" / "Contents" / "Frameworks" / "stockfish",
    ):
        shutil.copy2(STOCKFISH, folder / "stockfish")
