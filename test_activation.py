#!/usr/bin/env python3
"""Test window activation via D-Bus to running dock."""

import dbus

# Connect to the running dock
bus = dbus.SessionBus()

try:
    # Get the dock's D-Bus service
    dock = bus.get_object('com.example.linxdock', '/linxdock')
    iface = dbus.Interface(dock, 'com.example.linxdock')
    
    # Trigger click on first running app (you'll need to find the desktop file name)
    # For now, just print what's available
    print("Dock D-Bus service found")
    print("Available methods:")
    print(iface.Introspect())
    
except dbus.DBusException as e:
    print(f"Could not connect to dock: {e}")
    print("\nManually test by:")
    print("1. Open Firefox (or any app)")
    print("2. Click another window to make it active")
    print("3. Click the Firefox icon in the dock")
    print("4. Firefox should come to the front")
