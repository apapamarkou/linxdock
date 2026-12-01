#!/bin/bash
# Test script to run the dock with detailed logging for window menu debugging

echo "======================================================================"
echo "LinxDock Window Menu Test"
echo "======================================================================"
echo ""
echo "Instructions:"
echo "1. Launch an application with MULTIPLE windows (e.g., Firefox)"
echo "2. Right-click the app icon in the dock"
echo "3. Click on one of the 'Window N' menu items"
echo "4. Watch the log output below"
echo ""
echo "Look for lines containing:"
echo "  - 'Window menu: adding Window'"
echo "  - 'Window menu callback:'"
echo "  - 'activate_window called with'"
echo "  - 'KWinBackend.activate'"
echo ""
echo "======================================================================"
echo ""

# Run the dock with full logging
cd "$(dirname "$0")"
python -m src.linxdock.main 2>&1 | grep -E "(Window menu|activate_window|KWinBackend\.activate)"
