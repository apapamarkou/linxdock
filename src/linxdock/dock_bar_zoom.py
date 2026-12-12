"""Zoom animation mixin for DockBar.

Extracted from dock_bar.py to keep that file within the 500-line budget.
``DockBarZoom`` owns the per-frame tick, scale interpolation, ghost-slot
animation, and zoom application from cursor position.

Expects the following on ``self``:
    config, _scales, _target_scales, _anim_timer
    _ghost_slot_width, _ghost_target_slot_width
    _ghost_alpha, _ghost_target_alpha, _ghost_pixmap
    _ghost_prev_slot_width, _ghost_prev_index
    _spacing, _base
    _icon_slots(), _compute_layout(), _panel_left()
    _place_hit_widgets(), update(), mapToGlobal(), rect()
"""

from .animations import compute_zoom_scale

_ZOOM_LERP = 0.25
_GHOST_LERP = 0.25


class DockBarZoom:
    """Mixin providing zoom animation and tick logic for DockBar."""

    # ------------------------------------------------------------------ #
    #  Scale helpers
    # ------------------------------------------------------------------ #

    def _set_target_scales(self, targets: list[float]) -> None:
        self._target_scales = targets
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _hide_stale_previews(self) -> None:
        """Hide name tooltips of icons the cursor is no longer over."""
        from PyQt6.QtCore import QPoint, QRect
        from PyQt6.QtGui import QCursor

        cur = QCursor.pos()
        for icon in self._icon_slots():
            if not getattr(icon, "_preview_visible", False):
                continue
            rect = QRect(icon.mapToGlobal(QPoint(0, 0)), icon.size())
            if not rect.contains(cur):
                icon.preview_timer.stop()
                icon._in_preview_grace = False
                icon.hide_preview()

    def _reset_zoom(self) -> None:
        self._last_cursor_x = None
        self._hide_stale_previews()
        self._set_target_scales([1.0] * len(self._icon_slots()))

    # ------------------------------------------------------------------ #
    #  Per-frame tick
    # ------------------------------------------------------------------ #

    def _tick(self) -> None:
        """Interpolate scales, ghost slot width, and ghost alpha each frame."""
        done = True

        # --- icon scales ---
        n = min(len(self._scales), len(self._target_scales))
        for i in range(n):
            diff = self._target_scales[i] - self._scales[i]
            if abs(diff) > 0.005:
                self._scales[i] += diff * _ZOOM_LERP
                done = False
            else:
                self._scales[i] = self._target_scales[i]

        # --- ghost slot width (macOS "icons push apart") ---
        sw_diff = self._ghost_target_slot_width - self._ghost_slot_width
        if abs(sw_diff) > 0.5:
            self._ghost_slot_width += sw_diff * _GHOST_LERP
            done = False
        else:
            self._ghost_slot_width = self._ghost_target_slot_width

        # --- ghost icon opacity ---
        alpha_diff = self._ghost_target_alpha - self._ghost_alpha
        if abs(alpha_diff) > 0.01:
            self._ghost_alpha += alpha_diff * _GHOST_LERP
            done = False
        else:
            self._ghost_alpha = self._ghost_target_alpha

        # --- previous ghost slot closing ---
        if self._ghost_prev_slot_width > 0.5:
            self._ghost_prev_slot_width -= self._ghost_prev_slot_width * _GHOST_LERP
            done = False
        else:
            self._ghost_prev_slot_width = 0.0
            self._ghost_prev_index = -1

        # When the main slot has fully closed, clear everything.
        if self._ghost_slot_width < 0.5 and self._ghost_target_slot_width == 0.0:
            self._ghost_pixmap = None
            self._ghost_slot_width = 0.0
            self._ghost_alpha = 0.0
            self._ghost_prev_slot_width = 0.0
            self._ghost_prev_index = -1

        self._place_hit_widgets()
        self.update()
        win = self.window()
        if hasattr(win, "update_input_region"):
            win.update_input_region()

        if done:
            self._anim_timer.stop()

    # ------------------------------------------------------------------ #
    #  Zoom from cursor position
    # ------------------------------------------------------------------ #

    def _refresh_zoom(self) -> None:
        """Recompute zoom targets after a layout change (e.g. running-app update).

        If the cursor is known and zoom is enabled, recomputes scales from the
        last stored cursor x so the zoom envelope follows the new icon count.
        Otherwise resets all targets to 1.0 — but never blindly zeroes *current*
        scales, so the visible dock does not snap during the transition.
        """
        n = len(self._icon_slots())
        # Extend or trim _scales to match the new slot count, preserving existing
        # values so the animation interpolates smoothly from wherever things were.
        if len(self._scales) < n:
            self._scales.extend([1.0] * (n - len(self._scales)))
        else:
            self._scales = self._scales[:n]

        last_x = getattr(self, "_last_cursor_x", None)
        if last_x is not None and self.config.zoom_enabled:
            self._apply_zoom(last_x)
        else:
            self._set_target_scales([1.0] * n)

    def _apply_zoom(self, cursor_x_global: int) -> None:
        """Compute target scales from global cursor x."""
        win = self.window()
        if getattr(win, "auto_hide_state", "visible") == "hidden":
            self._reset_zoom()
            return
        self._last_cursor_x = cursor_x_global
        self._hide_stale_previews()
        if not self.config.zoom_enabled:
            return
        slots = self._icon_slots()
        panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, real_slot_map = (
            self._compute_layout(self._scales)
        )
        pl = self._panel_left(panel_w)
        cursor_panel_x = (
            cursor_x_global - self.mapToGlobal(self.rect().topLeft()).x() - pl
        )

        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        targets = []
        for i, icon in enumerate(slots):
            if i not in slots_to_centers:
                targets.append(self._scales[i] if i < len(self._scales) else 1.0)
                continue
            ci = slots_to_centers[i]
            cx = centers[ci]
            s = compute_zoom_scale(
                cursor_panel_x,
                cx,
                self.config.zoom_factor,
                self.config.zoom_range,
                self._spacing,
                self._base,
            )
            targets.append(s)
        self._set_target_scales(targets)
