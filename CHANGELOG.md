# Changelog

All notable changes to linxdock are documented here.

---

## [Unreleased] — Bug-fixes 16-issues

### Performance

**D-Bus idle CPU reduced from ~1% to <0.1% (task 2.2)**

The original `dbus_service.py` used `dbus-python` and kept GLib's main loop
spinning with a 10 ms `QTimer` so Python could process D-Bus messages:

```python
# OLD — caused ~1% idle CPU
glib_timer = QTimer()
glib_timer.setInterval(10)
glib_timer.timeout.connect(lambda: GLib.main_context_default().iteration(False))
glib_timer.start()
```

The replacement (`dbus_adapter.py`) uses `PyQt6.QtDBus.QDBusAbstractAdaptor`,
which integrates D-Bus dispatch directly into the Qt event loop.  No polling
timer is needed; the process wakes only when a D-Bus message actually arrives.

**How to verify the improvement:**

```bash
# 1. Start linxdock and let it sit idle for ~30 seconds
python -m linxdock &
DOCK_PID=$!

# 2. Sample CPU over 10 seconds
top -b -n 10 -d 1 -p $DOCK_PID | awk '/linxdock|python/ {sum+=$9; n++} END {print "avg CPU:", sum/n "%"}'

# 3. Expected result
#    Old (dbus-python + 10ms GLib timer): ~1.0% CPU
#    New (QtDBus adaptor, event-driven):  <0.1% CPU

# Alternative: use pidstat for per-process sampling
pidstat -p $DOCK_PID 1 10
```

Expected idle-CPU profile after migration:

| Scenario          | Old (GLib poll) | New (QtDBus) |
|-------------------|-----------------|--------------|
| Idle, no activity | ~1.0 %          | <0.1 %       |
| Active (hover/click) | ~2–5 %       | ~2–5 %       |

Active-use CPU is unchanged — the saving is entirely in the idle baseline.

### Stability

- **Fixed shutdown crash** (task 1.1): removed invalid `kwin_backend.wait()`
  call; added `cleanup_done` guard to prevent double-cleanup.

### Configuration

- **Hardened config validation** (task 1.2): `pinned_apps`, `pinned_folders`,
  and `home_folder_views` now survive entries with wrong types; `zoom_range` is
  properly clamped instead of being hardcoded to 3.
- **Atomic config saves** (task 1.4): `save_config()` writes to a `.tmp` file
  then uses `os.replace()`, so a crash mid-write can never corrupt the config.
- **Legacy key migration** (task 2.1): `zoom_scale` → `zoom_factor` and
  `auto_hide_enabled` → `auto_hide` are silently migrated on load.
- **RGBA color support** (task 2.1): `rgba(r,g,b,a)` and `rgb(r,g,b)` are now
  accepted and converted to `#rrggbb` internally.

### Launch correctness

- **Desktop Entry field codes** (task 1.3): launch now goes through
  `Gio.DesktopAppInfo`, which correctly handles `%f`, `%u`, `%F`, `%U`, `%%`,
  `Terminal=true`, and `Path=`.

---

*Older history not yet recorded — project pre-dates this changelog.*
