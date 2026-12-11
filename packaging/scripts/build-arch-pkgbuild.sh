#!/usr/bin/env bash
# Generate a PKGBUILD for Arch Linux and test it with makepkg in Docker.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="$(grep '^version' "$REPO_ROOT/pyproject.toml" | head -1 | sed 's/.*= *"\(.*\)"/\1/')"
OUTPUT="$REPO_ROOT/packaging/output"
PKGBUILD_DIR="$OUTPUT/arch"

mkdir -p "$PKGBUILD_DIR"

# Build a local source tarball to use inside the container
# (avoids needing the GitHub tag to exist yet)
LOCAL_TARBALL="$PKGBUILD_DIR/linxdock-$VERSION.tar.gz"
git -C "$REPO_ROOT" archive --format=tar.gz --prefix="linxdock-$VERSION/" HEAD \
    -o "$LOCAL_TARBALL"
LOCAL_SHA256="$(sha256sum "$LOCAL_TARBALL" | cut -d' ' -f1)"

# Checksum for the distributed PKGBUILD: only the real GitHub tag tarball counts.
SOURCE_URL="https://github.com/apapamarkou/linxdock/archive/refs/tags/v$VERSION.tar.gz"
if git -C "$REPO_ROOT" tag --points-at HEAD | grep -qx "v$VERSION"; then
    echo "→ HEAD is tagged v$VERSION; downloading $SOURCE_URL"
    TMP_TARBALL="$(mktemp)"
    curl -fsSL "$SOURCE_URL" -o "$TMP_TARBALL"
    SHA256="$(sha256sum "$TMP_TARBALL" | cut -d' ' -f1)"
    rm -f "$TMP_TARBALL"
    SUMS_LINE="sha256sums=('$SHA256')"
else
    SHA256="SKIP"
    SUMS_LINE="# HEAD is not tagged v$VERSION, so the GitHub tag tarball checksum is unknown.
# Regenerate from a tagged commit (or run updpkgsums) before publishing.
sha256sums=('SKIP')"
fi

echo "→ Generating PKGBUILD for linxdock $VERSION"
cat > "$PKGBUILD_DIR/PKGBUILD" << EOF
# Maintainer: Andrianos Papamarkou <papamarkoua@gmail.com>
pkgname=linxdock
pkgver=$VERSION
pkgrel=1
pkgdesc="A macOS-style dock panel for Linux (X11 + Wayland)"
arch=('any')
url="https://github.com/apapamarkou/linxdock"
license=('GPL-3.0-or-later')
depends=('python>=3.11' 'python-pyqt6' 'python-pyqt6-qt6' 'python-pyxdg' 'python-xlib' 'python-tomli-w' 'gtk3')
makedepends=('python-pip' 'python-hatchling')
source=("https://github.com/apapamarkou/linxdock/archive/refs/tags/v\${pkgver}.tar.gz")
$SUMS_LINE

build() {
    cd "\$srcdir/linxdock-\$pkgver"
    python -m hatchling build
}

package() {
    cd "\$srcdir/linxdock-\$pkgver"

    # Manual wheel installation (avoids pip XML bug in Python 3.14)
    local wheel="\$(ls dist/linxdock-*.whl)"
    local pyver="\$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    local sitelib="\$pkgdir/usr/lib/python\$pyver/site-packages"

    python -m zipfile -e "\$wheel" "\$pkgdir/tmp"
    mkdir -p "\$sitelib"
    cp -r "\$pkgdir/tmp/linxdock" "\$sitelib/"
    cp -r "\$pkgdir/tmp/linxdock-"*".dist-info" "\$sitelib/"
    rm -rf "\$pkgdir/tmp"

    # Create entry points
    mkdir -p "\$pkgdir/usr/bin"
    cat > "\$pkgdir/usr/bin/linxdock" << 'ENTRY'
#!/usr/bin/python
import sys
from linxdock.main import main
sys.exit(main())
ENTRY
    chmod +x "\$pkgdir/usr/bin/linxdock"

    cat > "\$pkgdir/usr/bin/linxdock-preferences" << 'ENTRY'
#!/usr/bin/python
import sys
from linxdock.preferences_main import main
sys.exit(main())
ENTRY
    chmod +x "\$pkgdir/usr/bin/linxdock-preferences"

    install -Dm644 src/linxdock/icons/linxdock.svg \
        "\$pkgdir/usr/share/icons/hicolor/scalable/apps/linxdock.svg"
    install -Dm644 src/linxdock/icons/linxdock-preferences.svg \
        "\$pkgdir/usr/share/icons/hicolor/scalable/apps/linxdock-preferences.svg"
    install -Dm644 packaging/specs/linxdock.desktop \
        "\$pkgdir/usr/share/applications/linxdock.desktop"
    install -Dm644 packaging/specs/linxdock-preferences.desktop \
        "\$pkgdir/usr/share/applications/linxdock-preferences.desktop"
    install -Dm644 LICENSE \
        "\$pkgdir/usr/share/licenses/\$pkgname/LICENSE"
}
EOF

echo "✓ PKGBUILD written to $PKGBUILD_DIR/PKGBUILD"
echo "  sha256: $SHA256"
[[ "$SHA256" == "SKIP" ]] && echo "  Note: sha256sums=SKIP (HEAD not tagged v$VERSION); regenerate from the tagged commit."

# Test with makepkg inside an Arch Docker container using the local tarball
if command -v docker >/dev/null 2>&1; then
    echo "→ Testing PKGBUILD with makepkg in Docker (archlinux)"
    docker run --rm \
        -v "$PKGBUILD_DIR:/build:z" \
        archlinux:latest \
        bash -euo pipefail -c "
            pacman -Sy --noconfirm base-devel python-pip python-hatchling 2>/dev/null
            useradd -m builder
            cp /build/PKGBUILD /home/builder/
            # Use local tarball instead of downloading from GitHub
            cp /build/linxdock-$VERSION.tar.gz /home/builder/
            chown -R builder /home/builder/
            cd /home/builder
            # Patch source= to use local file for testing
            # (the local checksum lives only in this container copy, never in the distributed PKGBUILD)
            sed -i -e 's|^source=(.*)|source=(\"linxdock-$VERSION.tar.gz\")|' \\
                   -e \"s|^sha256sums=(.*)|sha256sums=('$LOCAL_SHA256')|\" PKGBUILD
            sudo -u builder makepkg --noconfirm --nodeps -f
            find /home/builder -name '*.pkg.tar.zst' -exec cp {} /build/ \;
        "
    echo "✓ Arch package in $PKGBUILD_DIR/"
else
    echo "⚠ Docker not found — PKGBUILD generated but not tested"
    echo "  To build: cd $PKGBUILD_DIR && makepkg -si"
fi
