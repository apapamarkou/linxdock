#!/usr/bin/env bash
# Test .deb installation on Debian or Ubuntu.
# Usage: test-deb.sh <deb-file> [distro-version]
set -euo pipefail

DEB_FILE="${1:-}"
DISTRO_VER="${2:-13}"

[[ -f "$DEB_FILE" ]] || { echo "✗ .deb not found: $DEB_FILE"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "⚠ docker not found — skipping"; exit 2; }

if [[ "$DISTRO_VER" =~ ^[0-9]+$ ]]; then
    IMAGE="debian:$DISTRO_VER"
    LABEL="Debian $DISTRO_VER"
else
    IMAGE="ubuntu:$DISTRO_VER"
    LABEL="Ubuntu $DISTRO_VER"
fi

DEB_NAME="$(basename "$DEB_FILE")"
echo "→ Testing $DEB_NAME on $LABEL"
echo "→ Pulling Docker image: $IMAGE"
docker pull "$IMAGE"

docker run --rm \
    -v "$DEB_FILE:/tmp/$DEB_NAME:ro" \
    "$IMAGE" \
    bash -euo pipefail -c "
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq
        apt-get install -y -qq /tmp/$DEB_NAME 2>&1 | tail -5
        echo '→ Verifying installation'
        dpkg -l linxdock | grep '^ii'
        python3 -c 'import linxdock; print(\"linxdock import OK\")'
        test -f /usr/bin/linxdock && echo 'linxdock binary OK'
        test -f /usr/bin/linxdock-preferences && echo 'linxdock-preferences binary OK'
        test -f /usr/share/applications/linxdock.desktop && echo 'linxdock desktop file OK'
        test -f /usr/share/applications/linxdock-preferences.desktop && echo 'linxdock-preferences desktop file OK'
        test -f /usr/share/icons/hicolor/scalable/apps/linxdock.svg && echo 'linxdock icon OK'
        test -f /usr/share/icons/hicolor/scalable/apps/linxdock-preferences.svg && echo 'linxdock-preferences icon OK'
        command -v gtk-launch || { echo 'gtk-launch missing'; exit 1; }
        echo 'All checks passed'
    "
echo "✓ $DEB_NAME on $LABEL — OK"
