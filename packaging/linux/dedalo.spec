# PyInstaller specification of the Dedalo desktop app (Linux).
# Run by build.sh:  pyinstaller --distpath packaging/linux/dist --workpath packaging/linux/build/pyinstaller dedalo.spec
#
# onedir build: a folder with the "dedalo" program and its libraries, copied by the .deb to /opt/dedalo.
# The embedding model is NOT included: it is the separate package dedalo-modello.

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

PACKAGING = Path(SPECPATH).resolve()  # noqa: F821 - SPECPATH is defined by PyInstaller
ROOT = PACKAGING.parents[1]

# Resources keep the repository layout: desktop/paths.py finds them the same way in both.
datas = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    # Alembic reads env.py and versions/*.py from disk by path, so they are plain files.
    (str(ROOT / "backend" / "migrations" / "env.py"), "backend/migrations"),
    (str(ROOT / "backend" / "migrations" / "versions" / "*.py"), "backend/migrations/versions"),
    (str(ROOT / "database" / "seed_catalog.sql"), "database"),
    (str(ROOT / "database" / "sample_diagnostics.csv"), "database"),
    (str(ROOT / "database" / "sample_registry.csv"), "database"),
    (str(ROOT / "database" / "sample_problems.csv"), "database"),
    # Public key that checks the signature of the updates (build.sh refuses to build without it).
    (str(PACKAGING / "build" / "update_public_key.txt"), "."),
]

analysis = Analysis(  # noqa: F821 - PyInstaller spec globals
    [str(ROOT / "backend" / "desktop" / "__main__.py")],
    pathex=[str(ROOT / "backend")],
    datas=datas,
    # uvicorn and alembic load parts of themselves by name at runtime (see the Windows spec).
    hiddenimports=[
        *collect_submodules("uvicorn"),
        *collect_submodules("alembic", filter=lambda name: not name.startswith("alembic.testing")),
        "sqlalchemy.dialects.mysql",
        "sqlalchemy.dialects.sqlite",
    ],
    # Development-only libraries; "webview" is the Windows window, unused on Linux.
    excludes=["torch", "sentence_transformers", "transformers", "pymysql", "tkinter", "pytest", "webview"],
    noarchive=False,
)

pyz = PYZ(analysis.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    # Lowercase: the program is /opt/dedalo/dedalo (desktop/updater.py looks for that path).
    name="dedalo",
    # With a console so that "dedalo" in a terminal prints its address; from the menu icon it is not seen.
    console=True,
    upx=False,
)

COLLECT(  # noqa: F821
    exe,
    analysis.binaries,
    analysis.datas,
    name="dedalo",
    upx=False,
)
