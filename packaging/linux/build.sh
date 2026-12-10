#!/usr/bin/env bash
# Builds the Linux packages of Dedalo (.deb) on a Debian-family machine.
#
#   bash packaging/linux/build.sh            # version taken from backend/app/version.py
#   bash packaging/linux/build.sh --skip-model-export
#
# Output, in packaging/linux/output/:
#   dedalo_<version>_amd64.deb        the program (what an update sends)
#   dedalo-modello_1.0.0_all.deb      the embedding model (~420 MB, almost never changes)
# Requirements and the update procedure: packaging/linux/BUILD.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PACKAGING="$ROOT/packaging/linux"
BUILD="$PACKAGING/build"
OUTPUT="$PACKAGING/output"
MODEL_NAME="sentence-bert-base-italian-xxl-uncased"
MODEL_DIR="$ROOT/backend/models/$MODEL_NAME"
MODEL_PACKAGE_VERSION="1.0.0"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$ROOT/backend/app/version.py")"
SKIP_MODEL_EXPORT=0
[ "${1:-}" = "--skip-model-export" ] && SKIP_MODEL_EXPORT=1

step() { printf '\n=== %s\n' "$1"; }
die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

[ -n "$VERSION" ] || die "version not found in backend/app/version.py"
for tool in python3 npm dpkg-deb; do
  command -v "$tool" >/dev/null || die "$tool not found (see BUILD.md)"
done
# The updates are checked with this public key: a package without it could never be updated.
# DEDALO_PUBLIC_KEY lets a test build use a throwaway key instead of the supplier's.
PUBLIC_KEY="${DEDALO_PUBLIC_KEY:-$PACKAGING/update_public_key.txt}"
[ -f "$PUBLIC_KEY" ] || die "public key missing: $PUBLIC_KEY.
Create the key pair once:  PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py keygen"

echo "Dedalo $VERSION - build in $ROOT"
mkdir -p "$BUILD" "$OUTPUT"
# The spec bundles the key from here, so the build never depends on where it came from.
cp "$PUBLIC_KEY" "$BUILD/update_public_key.txt"

step "1. Embedding model (ONNX)"
if [ -f "$MODEL_DIR/model.onnx" ]; then
  echo "found: $MODEL_DIR"
elif [ "$SKIP_MODEL_EXPORT" = 1 ]; then
  die "model missing and --skip-model-export given"
else
  # A separate environment: the export needs PyTorch, which the app does not ship.
  python3 -m venv "$BUILD/venv-export"
  "$BUILD/venv-export/bin/pip" install --quiet torch --index-url https://download.pytorch.org/whl/cpu
  "$BUILD/venv-export/bin/pip" install --quiet optimum-onnx onnxruntime==1.30.0
  "$BUILD/venv-export/bin/python" "$ROOT/backend/scripts/export_onnx_model.py" --output "$MODEL_DIR"
fi

step "2. Runtime environment"
[ -x "$BUILD/venv-desktop/bin/python" ] || python3 -m venv "$BUILD/venv-desktop"
PY="$BUILD/venv-desktop/bin/python"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r "$PACKAGING/requirements-desktop.txt"
"$PY" -m pip freeze > "$BUILD/requirements-desktop.lock.txt"
PYTHONPATH="$ROOT/backend" "$PY" -c "import desktop.launcher, onnxruntime; print('imports ok')"

step "3. Frontend (desktop mode)"
(cd "$ROOT/frontend" && npm ci --silent && npm run build --silent -- --mode desktop)

step "4. Icon"
"$PY" -c "
import sys
sys.path.insert(0, '$ROOT/packaging/windows')
from make_icon import draw_icon
draw_icon(256).save('$BUILD/dedalo.png')
"

step "5. Program (PyInstaller)"
"$PY" -m PyInstaller --noconfirm --clean \
  --distpath "$PACKAGING/dist" --workpath "$BUILD/pyinstaller" "$PACKAGING/dedalo.spec"
test -x "$PACKAGING/dist/dedalo/dedalo" || die "PyInstaller did not produce dist/dedalo/dedalo"

step "6. Package dedalo_${VERSION}_amd64.deb"
TREE="$BUILD/tree-dedalo"
rm -rf "$TREE"
mkdir -p "$TREE/DEBIAN" "$TREE/opt" "$TREE/usr/bin" "$TREE/usr/share/applications" \
  "$TREE/usr/share/icons/hicolor/256x256/apps" "$TREE/usr/share/polkit-1/actions"
cp -a "$PACKAGING/dist/dedalo" "$TREE/opt/dedalo"
ln -s /opt/dedalo/dedalo "$TREE/usr/bin/dedalo"
cp "$PACKAGING/dedalo.desktop" "$TREE/usr/share/applications/dedalo.desktop"
cp "$BUILD/dedalo.png" "$TREE/usr/share/icons/hicolor/256x256/apps/dedalo.png"
cp "$PACKAGING/it.dedalo.update.policy" "$TREE/usr/share/polkit-1/actions/it.dedalo.update.policy"
SIZE_KB="$(du -sk "$TREE" | cut -f1)"
# libc6: the program is built here and needs at least this machine's C library.
LIBC="$(dpkg-query -W -f='${Version}' libc6 | sed 's/-.*//')"
cat > "$TREE/DEBIAN/control" <<CONTROL
Package: dedalo
Version: $VERSION
Architecture: amd64
Maintainer: Dedalo <noreply@dedalo.invalid>
Installed-Size: $SIZE_KB
Depends: libc6 (>= $LIBC), dedalo-modello (>= $MODEL_PACKAGE_VERSION)
Recommends: xdg-utils, pkexec
Section: utils
Priority: optional
Description: Dedalo - guided troubleshooting for production lines
 Semantic search in a knowledge base of faults, causes and solutions.
 The data of each user stays in ~/.local/share/dedalo and is never touched
 by installing, updating or removing the program.
CONTROL
dpkg-deb --build --root-owner-group "$TREE" "$OUTPUT/dedalo_${VERSION}_amd64.deb"

step "7. Package dedalo-modello_${MODEL_PACKAGE_VERSION}_all.deb"
TREE="$BUILD/tree-modello"
rm -rf "$TREE"
mkdir -p "$TREE/DEBIAN" "$TREE/usr/share/dedalo-modello"
cp -a "$MODEL_DIR" "$TREE/usr/share/dedalo-modello/$MODEL_NAME"
cat > "$TREE/DEBIAN/control" <<CONTROL
Package: dedalo-modello
Version: $MODEL_PACKAGE_VERSION
Architecture: all
Maintainer: Dedalo <noreply@dedalo.invalid>
Installed-Size: $(du -sk "$TREE" | cut -f1)
Section: utils
Priority: optional
Description: Embedding model for Dedalo
 Italian sentence-embedding model (ONNX) used by Dedalo. It is a package of its
 own because it is large and almost never changes: updating Dedalo does not resend it.
CONTROL
# The model does not compress (floating point weights): fast compression, same size.
dpkg-deb -Zgzip -z1 --build --root-owner-group "$TREE" "$OUTPUT/dedalo-modello_${MODEL_PACKAGE_VERSION}_all.deb"

step "Done"
ls -lh "$OUTPUT"/*.deb
echo
echo "Sign the program package (once per update):"
echo "  PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py sign $OUTPUT/dedalo_${VERSION}_amd64.deb"
