# PyInstaller recipe for the desktop app: one folder, no console.
# Build the web UI first (npm run build in web/), then: uv run pyinstaller packaging/lamacast.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
ui = root / "web" / "dist"
if not (ui / "index.html").is_file():
    raise SystemExit("build the web UI first: npm run build in web/")

a = Analysis(
    [str(root / "packaging" / "entry.py")],
    pathex=[str(root)],
    datas=[
        (str(ui), "ui"),
        *collect_data_files("lamacast"),
        *collect_data_files("hllrcon"),
    ],
    # May be installed beside the core for development, never used by the app.
    excludes=["tkinter", "numpy", "PIL", "mypy", "mypyc", "ast_serialize", "pytest", "_pytest", "discord"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="Lamacast",
    icon=str(root / "packaging" / "lamacast.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Lamacast", upx=False)
