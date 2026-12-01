# LinxDock Examples

This directory contains example configuration files and desktop entries for testing and demonstration purposes.

## Desktop Entry Actions Example

**File:** `example-with-actions.desktop`

This example desktop file demonstrates how to define desktop entry actions (Quicklists/Jumplists) that appear in the app icon's context menu.

### How to Test

1. Copy the example to your applications directory:
   ```bash
   cp examples/example-with-actions.desktop ~/.local/share/applications/
   ```

2. Launch LinxDock and pin the "Example App with Actions" to the dock

3. Right-click the app icon in the dock

4. You should see the following actions in the context menu:
   - New Window
   - Private Window
   - Settings
   - About

5. Clicking each action will execute the corresponding command

### Customizing

You can create your own desktop actions by editing the `.desktop` file:

```ini
[Desktop Entry]
Name=My App
Exec=myapp
Actions=Action1;Action2;

[Desktop Action Action1]
Name=Display Name for Action 1
Exec=myapp --action1
Icon=icon-name-1

[Desktop Action Action2]
Name=Display Name for Action 2
Exec=myapp --action2
Icon=icon-name-2
```

### Notes

- Action identifiers in the `Actions=` line must match the `[Desktop Action <identifier>]` section names
- Each action section requires a `Name` and `Exec` field
- The `Icon` field is optional but recommended
- Actions appear in the context menu in the order they're defined

For more information, see:
- `/doc/DESKTOP_ACTIONS.md` - Complete implementation documentation
- [freedesktop.org Desktop Entry Specification](https://specifications.freedesktop.org/desktop-entry/1.1/extra-actions.html)
