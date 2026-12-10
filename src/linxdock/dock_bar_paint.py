"""Paint routine for the DockBar panel.

Extracted from dock_bar.py to keep that file within the 500-line budget.
Called exclusively by DockBar.paintEvent().
"""

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QBrush, QColor, QPen

from .dock_bar_layout import SeparatorIcon


def paint_dock_bar(
    painter,
    *,
    slots: list,
    scales: list,
    centers: list,
    ghost_slot_pos: int,
    real_slot_map: list,
    panel_w: int,
    panel_l: int,
    panel_y: int,
    panel_h: int,
    base: int,
    pad: int,
    spacing: int,
    config,
    trash_icon,
    ghost_pixmap,
    ghost_alpha: float,
    ghost_slot_width: float,
    widget_width: int,
) -> None:
    """Render the entire dock panel onto *painter*.

    Parameters mirror the internal state of DockBar; see DockBar.paintEvent for
    usage.
    """
    pl = panel_l
    py = panel_y

    # ---- Panel background ----
    panel_rect = QRect(pl, py, panel_w, panel_h)
    bg = QColor(config.appearance.background_color)
    bg.setAlpha(int(config.transparency * 220))
    r = config.appearance.border_radius
    painter.setPen(QPen(QColor(255, 255, 255, 25), 1))
    painter.setBrush(QBrush(bg))
    painter.drawRoundedRect(panel_rect, r, r)
    painter.setPen(QPen(QColor(255, 255, 255, 45), 1))
    painter.drawLine(pl + r, py + 1, pl + panel_w - r, py + 1)

    # ---- Build slot→center index map (excludes the dragged icon) ----
    icon_baseline = py + pad + base
    slots_to_centers: dict[int, int] = {}
    for j, orig_i in enumerate(real_slot_map):
        if orig_i != -1:
            slots_to_centers[orig_i] = j

    # ---- Main icons ----
    for i, icon in enumerate(slots):
        if i not in slots_to_centers:
            continue

        ci = slots_to_centers[i]
        scale = scales[i]
        scaled = int(base * scale)
        cx = pl + centers[ci]

        bounce = 0
        if hasattr(icon, "bounceOffset"):
            bounce = int(icon.bounceOffset)

        draw_x = cx - scaled // 2
        draw_y = icon_baseline - scaled - bounce

        if isinstance(icon, SeparatorIcon):
            painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
            painter.drawLine(cx, py + 10, cx, py + panel_h - 10)
            continue

        painter.drawPixmap(QRect(draw_x, draw_y, scaled, scaled), icon._pixmap)

        # Label
        if config.show_labels and hasattr(icon, "app_entry"):
            painter.setPen(QColor(255, 255, 255, 220))
            f = painter.font()
            f.setPixelSize(config.label_font_size)
            painter.setFont(f)
            name = icon.app_entry.name
            if len(name) > 12:
                name = name[:11] + "…"
            painter.drawText(
                QRect(
                    cx - base,
                    draw_y - config.label_font_size - 4,
                    base * 2,
                    config.label_font_size + 4,
                ),
                Qt.AlignmentFlag.AlignCenter,
                name,
            )

        # Running dot
        if hasattr(icon, "app_entry") and icon.app_entry.is_running:
            dot = 4
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
            painter.drawEllipse(cx - dot // 2, icon_baseline - dot - 1, dot, dot)

        # Progress bar
        progress = getattr(icon, "progress", -1.0)
        if 0.0 <= progress <= 1.0:
            bar_w = int(base * 0.7)
            bar_h = 3
            bx = cx - bar_w // 2
            by = icon_baseline - 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 60)))
            painter.drawRoundedRect(bx, by, bar_w, bar_h, bar_h // 2, bar_h // 2)
            if progress > 0:
                painter.setBrush(QBrush(QColor(137, 220, 235, 230)))
                painter.drawRoundedRect(
                    bx,
                    by,
                    max(bar_h, int(bar_w * progress)),
                    bar_h,
                    bar_h // 2,
                    bar_h // 2,
                )

        # Badge
        if hasattr(icon, "badge_count") and icon.badge_count > 0:
            bx, by = draw_x + scaled - 9, draw_y + 9
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 59, 48)))
            painter.drawEllipse(bx - 9, by - 9, 18, 18)
            txt = str(icon.badge_count) if icon.badge_count < 100 else "99+"
            painter.setPen(QColor(255, 255, 255))
            f = painter.font()
            f.setPixelSize(9)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(
                bx - 9, by - 9, 18, 18, Qt.AlignmentFlag.AlignCenter, txt
            )

    # ---- Poof overlay ----
    for i, icon in enumerate(slots):
        poof = getattr(icon, "_poof_progress", 0.0)
        if poof <= 0.01:
            continue
        if i not in slots_to_centers:
            continue
        ci = slots_to_centers[i]
        scale = scales[i]
        cx = pl + centers[ci]
        poof_scale = 1.0 + poof * 0.6
        scaled = int(base * scale * poof_scale)
        opacity = max(0.0, 1.0 - poof)
        draw_x = cx - scaled // 2
        draw_y = icon_baseline - scaled
        painter.save()
        painter.setOpacity(opacity)
        painter.drawPixmap(QRect(draw_x, draw_y, scaled, scaled), icon._pixmap)
        painter.restore()

    # ---- Trash ----
    if trash_icon:
        trash_x = pl + panel_w - pad - base
        if slots:
            trash_gap = spacing * 3
            sep_x = trash_x - trash_gap // 2
            painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
            painter.drawLine(sep_x, py + 10, sep_x, py + panel_h - 10)
        painter.drawPixmap(
            QRect(trash_x, icon_baseline - base, base, base),
            trash_icon._pixmap,
        )

    # ---- Folder-icon drag-hover ring ----
    for i, icon in enumerate(slots):
        if not getattr(icon, "drag_hover", False):
            continue
        if i not in slots_to_centers:
            continue
        ci = slots_to_centers[i]
        cx = pl + centers[ci]
        cy = icon_baseline - base // 2
        ring_r = base // 2 + 4
        painter.save()
        painter.setPen(QPen(QColor(140, 200, 255, 200), 3))
        painter.setBrush(QColor(140, 200, 255, 40))
        painter.drawEllipse(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
        painter.restore()

    # ---- Ghost drag placeholder ----
    if ghost_pixmap is not None and ghost_alpha > 0.01 and ghost_slot_pos >= 0:
        ghost_slot_w = int(ghost_slot_width)
        ghost_draw_size = min(ghost_slot_w, base)
        if ghost_draw_size > 4:
            gcx = pl + centers[ghost_slot_pos]
            gx = gcx - ghost_draw_size // 2
            gy = icon_baseline - ghost_draw_size

            painter.save()
            painter.setOpacity(ghost_alpha * 0.45)
            bubble_col = QColor(190, 190, 210, 230)
            br = ghost_draw_size // 5
            painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
            painter.setBrush(QBrush(bubble_col))
            painter.drawRoundedRect(gx, gy, ghost_draw_size, ghost_draw_size, br, br)
            painter.setOpacity(ghost_alpha * 0.55)
            painter.drawPixmap(
                QRect(gx, gy, ghost_draw_size, ghost_draw_size), ghost_pixmap
            )
            painter.restore()

    # ---- Hover name label ----
    for i, icon in enumerate(slots):
        if not hasattr(icon, "_preview_visible") or not icon._preview_visible:
            continue
        if not hasattr(icon, "app_entry"):
            continue
        if i not in slots_to_centers:
            continue

        ci = slots_to_centers[i]
        cx = pl + centers[ci]

        name = icon.app_entry.name
        f = painter.font()
        f.setPixelSize(12)
        f.setBold(False)
        painter.setFont(f)
        fm = painter.fontMetrics()
        text_w = fm.horizontalAdvance(name)
        text_h = fm.height()

        pad_x, pad_y = 10, 6
        lbl_w = text_w + pad_x * 2
        lbl_h = text_h + pad_y * 2
        lbl_x = cx - lbl_w // 2
        lbl_y = py - lbl_h - 8

        lbl_x = max(4, min(lbl_x, widget_width - lbl_w - 4))

        lbl_rect = QRect(lbl_x, lbl_y, lbl_w, lbl_h)
        painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
        painter.setBrush(QBrush(QColor(30, 30, 46, 230)))
        painter.drawRoundedRect(lbl_rect, 6, 6)
        painter.setPen(QColor(255, 255, 255, 230))
        painter.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, name)
