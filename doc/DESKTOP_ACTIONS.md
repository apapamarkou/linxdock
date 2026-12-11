# Desktop Actions Implementation

> See also: [Architecture — context_menu.py](ARCHITECTURE.md#context_menupy) · [Architecture — desktop_entry.py](ARCHITECTURE.md#desktop_entrypy) · [Functional Spec](SPEC.md)

## Overview

LinxDock now supports desktop entry actions (also known as "Quicklists" or "Jumplists") in app icon context menus. These are additional ways to invoke an application, as defined in the [freedesktop.org Desktop Entry Specification](https://specifications.freedesktop.org/desktop-entry/1.1/extra-actions.html).

## Examples

Common applications with desktop actions:
- **Firefox**: "New Window", "New Private Window"
- **Google Chrome**: "New Window", "New Incognito Window"
- **Terminal Emulators**: "New Window", "New Tab"
- **File Managers**: "New Window", "Open as Administrator"
- **Text Editors**: "New Window", "New File"

## User Experience

When a user right-clicks an app icon in the dock, the context menu will display:

1. Launch (if app not running)
2. Individual window titles (if multiple windows open)
3. **Desktop Actions** (e.g., "New Window", "New Private Window")
4. Pin/Unpin from Dock
5. Close Window(s)

The context menu has no **Properties** item. Preferences opens in-process from the dock menu. Apps launched from the dock keep running after the dock exits.

Dropping a `.desktop` file on the dock pins that app. Dropping an external directory pins it as a folder.

## Desktop File Format

Applications define actions in their `.desktop` files following this structure:

```ini
[Desktop Entry]
Version=1.0
Type=Application
Name=My Application
Comment=Does something useful
Icon=myapp
Exec=myapp %U
Actions=NewWindow;NewPrivateWindow;Settings;

[Desktop Action NewWindow]
Name=New Window
Exec=myapp --new-window

[Desktop Action NewPrivateWindow]
Name=New Private Window
Exec=myapp --private-window

[Desktop Action Settings]
Name=Settings
Icon=preferences-system
Exec=myapp --settings
```

### Key Points

- The `Actions` key in `[Desktop Entry]` lists action identifiers separated by semicolons
- Each action has its own `[Desktop Action <identifier>]` section
- Each action section must have:
  - `Name` (required): Display label shown to the user
  - `Exec` (required): Command to execute
  - `Icon` (optional): Icon to display with the action

## Implementation Details

### Parsing (src/linxdock/desktop_entry.py)

The `parse_desktop_file()` function extracts actions from desktop files:

```python
# Get actions list from main Desktop Entry group
action_list = entry.get("Actions", list=True) or []

# Parse each action group
actions = {}
for action_name in action_list:
    # Read from [Desktop Action <action_name>] group
    action_display_name = entry.get("Name", group=f"Desktop Action {action_name}")
    action_exec = entry.get("Exec", group=f"Desktop Action {action_name}")
    
    if action_exec:
        display_name = action_display_name or action_name
        actions[display_name] = action_exec
```

The parsed actions are stored in `AppEntry.actions` as a dictionary mapping display names to commands.

### Display (src/linxdock/context_menu.py)

The context menu builder adds action items:

**Wayland/Layer-Shell Path:**
```python
# Desktop actions (issue #4)
for action_name, exec_cmd in app.actions.items():
    items.append((action_name, lambda checked=False, cmd=exec_cmd: launch_action_cmd(cmd), True))
if app.actions:
    items.append(_SEP)
```

**X11 Native Menu Path:**
```python
# Desktop actions (issue #4)
for action_name, exec_cmd in app.actions.items():
    action = menu.addAction(action_name)
    action.triggered.connect(lambda checked, cmd=exec_cmd: launch_action_cmd(cmd))
if app.actions:
    menu.addSeparator()
```

### Execution (src/linxdock/context_menu.py)

The `launch_action_cmd()` function handles executing action commands:

```python
def launch_action_cmd(cmd: str):
    """Launch desktop action command (child never inherits layer-shell env vars)."""
    try:
        # Strip field codes (%f, %F, %u, %U, etc.)
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")
        
        # Launch in clean environment (no layer-shell vars)
        subprocess.Popen(shlex.split(cmd), env=_clean_env())
        logger.info(f"Launched action: {cmd}")
    except (SubprocessError, OSError) as e:
        logger.error(f"Failed to launch action: {e}")
```

### Key Features

1. **Field Code Removal**: Desktop entry field codes like `%U` (URL list) are stripped before execution
2. **Clean Environment**: Actions are launched without layer-shell environment variables
3. **Error Handling**: Failures are logged but don't crash the dock
4. **Fallback Display Names**: If an action doesn't have a `Name` field, the action identifier is used

## Testing

Tests are located in `tests/test_desktop_actions.py`:

```bash
python -m pytest tests/test_desktop_actions.py -v
```

The tests verify:
- Actions are correctly parsed from desktop files
- Display names are extracted from action groups
- Actions without `Name` fields fall back to action identifiers
- Files without actions return empty action dictionaries

## Creating Custom Actions

Application developers can add actions to their `.desktop` files:

```ini
[Desktop Entry]
Name=MyApp
Exec=myapp
Actions=ActionOne;ActionTwo;

[Desktop Action ActionOne]
Name=Do Something
Exec=myapp --do-something

[Desktop Action ActionTwo]
Name=Do Something Else
Exec=myapp --do-something-else
```

## Specification Compliance

This implementation follows the freedesktop.org Desktop Entry Specification v1.5:
- [Additional Application Actions](https://specifications.freedesktop.org/desktop-entry/1.1/extra-actions.html)
- [Desktop Entry Format](https://specifications.freedesktop.org/desktop-entry/latest/)

## Bug Fix History

### Original Issue
Desktop actions were not appearing in context menus due to incorrect pyxdg API usage.

**Incorrect Code:**
```python
action_exec = entry.get(f"Desktop Action {action_name}", "Exec")
```

**Corrected Code:**
```python
action_exec = entry.get("Exec", group=f"Desktop Action {action_name}")
```

The pyxdg `DesktopEntry.get()` method requires using the `group` parameter to access keys from non-default groups. The first argument is always the key name, not the group name.

See `TROUBLESHOOTING.md` for more details on this fix.
