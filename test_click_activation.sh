#!/bin/bash
# Test script for window activation fix

echo "Testing window activation fix..."
echo ""
echo "Steps to test:"
echo "1. Start the dock (it will start automatically below)"
echo "2. Open Firefox or any application"
echo "3. Click on the Kiro window (or another window) to make Firefox inactive"
echo "4. Click the Firefox icon in the dock"
echo "5. Expected: Firefox window activates after a brief (50ms) delay"
echo ""
echo "Press Enter to start the dock, or Ctrl+C to cancel..."
read

cd "$(dirname "$0")"
python -m linxdock
