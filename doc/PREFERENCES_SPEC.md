# linxdock Preferences Specification

> See also: [README — Configuration section](../README.md#configuration) · [Architecture — config.py](ARCHITECTURE.md#configpy) · [Changelog](../CHANGELOG.md)

Authoritative reference for every configuration key accepted by `DockConfig` and
`AppearanceConfig`. Generated from `src/linxdock/config.py`.

## Table of Contents

1. [Config File Location](#config-file-location)
2. [DockConfig Fields](#dockconfig-fields)
3. [AppearanceConfig Sub-table](#appearanceconfig-sub-table)
4. [Collection Fields](#collection-fields)
5. [Deprecated / Migrated Keys](#deprecated--migrated-keys)
6. [Silently Ignored Keys](#silently-ignored-keys)
7. [Validation Behaviour](#validation-behaviour)
8. [Live Reload vs Restart Matrix](#live-reload-vs-restart-matrix)

---

## Config File Location

| Purpose | Path | Access |
|---------|------|--------|
| User config | `~/.config/linxdock/config.toml` | Read / Write |

The file is TOML format. Missing keys fall back to the defaults shown below.

---

## DockConfig Fields

### Position and Size

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `position` | string | `"bottom"` | `"bottom"`, `"left"`, `"right"`, `"top"` | Enum check; reset to `"bottom"` if not one of the four values |
| `icon_size` | integer | `48` | 32 – 128 (px) | Clamped to [32, 128]; non-numeric types reset to `48` |

### Auto-Hide

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `auto_hide` | boolean | `false` | `true`, `false` | None (type not enforced) |
| `auto_hide_delay_ms` | integer | `300` | 0 – 5000 (ms) | Clamped to [0, 5000]; non-numeric types reset to `300` |

### Visual Effects

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `transparency` | float | `0.85` | 0.0 – 1.0 | Clamped to [0.0, 1.0]; non-numeric types reset to `0.85` |
| `zoom_enabled` | boolean | `true` | `true`, `false` | None (type not enforced) |
| `zoom_factor` | float | `1.5` | 1.25 – 1.75 | Clamped to [1.25, 1.75]; non-numeric types reset to `1.5` |
| `zoom_range` | integer | `3` | 1 – 5 | Clamped to [1, 5]; non-numeric types reset to `3` |

### Labels

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `show_labels` | boolean | `false` | `true`, `false` | None (type not enforced) |
| `label_font_size` | integer | `11` | 8 – 24 (px) | Clamped to [8, 24]; non-numeric types reset to `11` |

### Behavior

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `click_to_minimize` | boolean | `true` | `true`, `false` | None (type not enforced) |
| `right_click_raises` | boolean | `false` | `true`, `false` | None (type not enforced) |
| `bounce_on_launch` | boolean | `true` | `true`, `false` | None (type not enforced) |
| `bounce_on_notify` | boolean | `true` | `true`, `false` | None (type not enforced) |

### Advanced (Restart Required)

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `multi_monitor` | string | `"all"` | `"all"`, `"primary"` | Enum check; reset to `"all"` if not one of the two values |
| `workspace_awareness` | boolean | `false` | `true`, `false` | None (type not enforced) |

> **Note:** `monitor-N` strings are **not** accepted by the current code; the validator
> resets any unrecognised value to `"all"`.

---

## AppearanceConfig Sub-table

Stored under the `[appearance]` TOML section.

| Key | Type | Default | Valid values | Validation |
|-----|------|---------|--------------|------------|
| `background_color` | string | `"#1e1e2e"` | `#RRGGBB`, `#RRGGBBAA` (alpha stripped), `rgb(r,g,b)`, `rgba(r,g,b,a)` | Color parsing via `_parse_color()`; normalised to `#rrggbb`; falls back to `"#1e1e2e"` on invalid input |
| `border_radius` | integer | `16` | 5 – 50 (px) | Clamped to [5, 50]; non-numeric types reset to `16` |
| `padding` | integer | `8` | 0 – 32 (px) | Clamped to [0, 32]; non-numeric types reset to `8` |
| `icon_spacing` | integer | `6` | 0 – 20 (px) | Clamped to [0, 20]; non-numeric types reset to `6` |

### Color parsing details

`background_color` is normalised by `_parse_color()`:

- `#rrggbb` — accepted as-is (lowercase or uppercase hex digits).
- `#rrggbbaa` — alpha byte stripped; only the first 6 hex digits are kept.
- `rgba(r, g, b, a)` / `rgb(r, g, b)` — converted to `#rrggbb`; each channel must be 0–255.
- Anything else — replaced with the default `#1e1e2e` and a warning is logged.

---

## Collection Fields

### `pinned_apps`

**Type:** array of strings  
**Default:** `[]`  
**Format:** Absolute paths to `.desktop` files, e.g. `/usr/share/applications/firefox.desktop`.

The special sentinel value `"::separator::"` is also permitted (inserts a visual divider).

**Validation:** Non-string items are skipped. After type-checking, paths that no longer
exist on disk are pruned automatically (warning logged).

```toml
pinned_apps = [
  "/usr/share/applications/firefox.desktop",
  "::separator::",
  "/usr/share/applications/org.kde.konsole.desktop",
]
```

---

### `pinned_folders`

**Type:** table where each value is an array of strings — `dict[str, list[str]]`  
**Default:** `{}`  
**Format:** `name = ["/path/one", "/path/two"]`

Non-string keys and non-string list items are skipped (warning logged).

```toml
[pinned_folders]
Dev = ["/home/user/Projects"]
Media = ["/home/user/Music", "/home/user/Videos"]
```

---

### `pinned_home_folders`

**Type:** array of strings  
**Default:** `[]`  
**Format:** Filesystem paths to home-directory folders shown as recent-file fans in the dock.

No additional validation beyond the string-list check.

```toml
pinned_home_folders = [
  "/home/user/Downloads",
  "/home/user/Documents",
]
```

---

### `home_folder_views`

**Type:** table — `dict[str, str]`  
**Default:** `{}`  
**Format:** Maps a folder path (or name) to a view type string.

Accepted view types: `"grid"`, `"list"`, `"fan_stack"`. Non-string keys or values are
skipped (warning logged). The validator does **not** enforce the view-type enum — unknown
strings are stored as-is.

```toml
[home_folder_views]
"/home/user/Downloads" = "fan_stack"
"/home/user/Documents" = "grid"
```

---

## Deprecated / Migrated Keys

These keys are **automatically renamed** when loading a config. A warning is logged.
Using the new name directly is preferred.

| Old key (deprecated) | New key | Notes |
|----------------------|---------|-------|
| `zoom_scale` | `zoom_factor` | Renamed for clarity |
| `auto_hide_enabled` | `auto_hide` | Renamed for consistency |

If the new key is **also** present in the file, the old key is discarded and the new key's
value wins.

---

## Silently Ignored Keys

The following keys are removed from the config dict on load. A warning is logged but no
error is raised and the key is never persisted.

| Key | Reason |
|-----|--------|
| `indicator_color` | Feature removed; key is no longer used |

---

## Validation Behaviour

All validation is performed by `validate_config()` after loading. The function mutates
the config in place and logs a single warning if any issues were found.

### Clamping (numeric fields)

Out-of-range numbers are clamped to the nearest bound rather than rejected. For example,
`icon_size = 200` becomes `128`.

If the value is not a number at all (e.g. a string where an int is expected), the field
is reset to its default.

### String enums

`position` and `multi_monitor` must match one of their allowed strings exactly
(case-sensitive). Any other value is reset to the default without clamping.

### Type mismatches in collections

`pinned_apps`, `pinned_folders`, `pinned_home_folders`, and `home_folder_views` tolerate
partial type errors: invalid individual items are skipped and the rest are kept.

---

## Live Reload vs Restart Matrix

| Config key | Live reload | Restart required |
|------------|-------------|-----------------|
| `position` | ✅ | — |
| `icon_size` | ✅ | — |
| `auto_hide` | ✅ | — |
| `auto_hide_delay_ms` | ✅ | — |
| `transparency` | ✅ | — |
| `zoom_enabled` | ✅ | — |
| `zoom_factor` | ✅ | — |
| `zoom_range` | ✅ | — |
| `show_labels` | ✅ | — |
| `label_font_size` | ✅ | — |
| `click_to_minimize` | ✅ | — |
| `right_click_raises` | ✅ | — |
| `bounce_on_launch` | ✅ | — |
| `bounce_on_notify` | ✅ | — |
| `appearance.background_color` | ✅ | — |
| `appearance.border_radius` | ✅ | — |
| `appearance.padding` | ✅ | — |
| `appearance.icon_spacing` | ✅ | — |
| `pinned_apps` | ✅ | — |
| `pinned_folders` | ✅ | — |
| `pinned_home_folders` | ✅ | — |
| `home_folder_views` | ✅ | — |
| `multi_monitor` | — | ✅ |
| `workspace_awareness` | — | ✅ |

---

## Minimal Example Config

> A shorter annotated example is in the [README — Configuration section](../README.md#configuration).

```toml
# ~/.config/linxdock/config.toml

position = "bottom"
icon_size = 48
transparency = 0.85
zoom_enabled = true
zoom_factor = 1.5
zoom_range = 3
auto_hide = false
auto_hide_delay_ms = 300
show_labels = false
label_font_size = 11
click_to_minimize = true
right_click_raises = false
bounce_on_launch = true
bounce_on_notify = true
multi_monitor = "all"
workspace_awareness = false

pinned_apps = [
  "/usr/share/applications/firefox.desktop",
]

[appearance]
background_color = "#1e1e2e"
border_radius = 16
padding = 8
icon_spacing = 6
```
