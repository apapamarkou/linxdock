#!/usr/bin/env bash
# Manual D-Bus verification commands for linxdock.
#
# Prerequisites: linxdock must be running (service registered on session bus).
# Run these commands in a terminal after starting linxdock.
#
# Service:    io.github.linxdock
# Object:     /io/github/linxdock
# Interface:  io.github.linxdock.Dock1
#
# Adjust DESKTOP_PATH to a valid .desktop file on your system.

SERVICE="io.github.linxdock"
OBJECT="/io/github/linxdock"
IFACE="io.github.linxdock.Dock1"
DESKTOP_PATH="/usr/share/applications/firefox.desktop"

echo "=== Verifying linxdock D-Bus service ==="

echo ""
echo "--- Check service is on the bus ---"
qdbus "$SERVICE"

echo ""
echo "--- Introspect object ---"
qdbus "$SERVICE" "$OBJECT"

echo ""
echo "--- GetPinnedApps ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.GetPinnedApps"

echo ""
echo "--- PinApp ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.PinApp" "$DESKTOP_PATH"

echo ""
echo "--- GetPinnedApps (after PinApp) ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.GetPinnedApps"

echo ""
echo "--- UnpinApp ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.UnpinApp" "$DESKTOP_PATH"

echo ""
echo "--- SetBadge (count=5) ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.SetBadge" "$DESKTOP_PATH" 5

echo ""
echo "--- SetBadge (count=0, clears badge) ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.SetBadge" "$DESKTOP_PATH" 0

echo ""
echo "--- SetProgress (50%) ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.SetProgress" "$DESKTOP_PATH" 0.5

echo ""
echo "--- SetProgress (clear, -1.0) ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.SetProgress" "$DESKTOP_PATH" -1.0

echo ""
echo "--- BounceApp ---"
qdbus "$SERVICE" "$OBJECT" "$IFACE.BounceApp" "$DESKTOP_PATH"

echo ""
echo "--- UpdateRunningApps (empty map) ---"
# a{sai} with empty dict — pass as empty array literal
qdbus "$SERVICE" "$OBJECT" "$IFACE.UpdateRunningApps" "{}"

echo ""
echo "--- Quit (commented out to avoid closing the dock during testing) ---"
# qdbus "$SERVICE" "$OBJECT" "$IFACE.Quit"

echo ""
echo "=== Done ==="
