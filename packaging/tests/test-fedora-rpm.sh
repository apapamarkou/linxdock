#!/usr/bin/env bash
# Test RPM installation on Fedora.
# Usage: test-fedora-rpm.sh <rpm-file> [fedora-version]
set -euo pipefail

RPM_FILE="${1:-}"
FEDORA_VER="${2:-44}"

[[ -f "$RPM_FILE" ]] || { echo "✗ RPM not found: $RPM_FILE"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "⚠ docker not found — skipping"; exit 2; }

RPM_NAME="$(basename "$RPM_FILE")"
echo "→ Testing $RPM_NAME on Fedora $FEDORA_VER"
echo "→ Pulling Docker image: fedora:$FEDORA_VER"
docker pull "fedora:$FEDORA_VER"

docker run --rm \
    -v "$RPM_FILE:/tmp/$RPM_NAME:ro" \
    "fedora:$FEDORA_VER" \
    bash -euo pipefail -c "
        dnf install -y /tmp/$RPM_NAME 2>&1 | tail -5
        echo '→ Verifying installation'
        rpm -q linxdock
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
echo "✓ $RPM_NAME on Fedora $FEDORA_VER — OK"
