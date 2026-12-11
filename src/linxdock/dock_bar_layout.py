"""Layout computation for the dock bar."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

SEPARATOR_WIDTH = 12


class SeparatorIcon(QWidget):
    """Thin visual separator between pinned icons (painted by DockBar)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("SeparatorIcon")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        pass


def slot_width(icon, base_size: int) -> int:
    """Width of an icon slot at scale 1.0."""
    if isinstance(icon, SeparatorIcon):
        return SEPARATOR_WIDTH
    return base_size


def _is_dragged_slot(icon, dragged_path: str | None) -> bool:
    """True if ``icon`` is the slot being dragged (pinned app or home folder)."""
    if dragged_path is None:
        return False
    if dragged_path.startswith("home:"):
        fp = getattr(icon, "folder_path", None)
        return fp is not None and "home:" + fp == dragged_path
    return hasattr(icon, "app_entry") and icon.app_entry.desktop_path == dragged_path


def _folder_insert_at(real_slot_map: list, slots: list, ghost_idx: int, total: int):
    """Position in the working slot list for a folder ghost at folder index."""
    from .folder_icon import HomeDirFolderIcon

    pos = [
        j
        for j, oi in enumerate(real_slot_map)
        if oi != -1 and isinstance(slots[oi], HomeDirFolderIcon)
    ]
    if not pos:
        return total
    if ghost_idx < len(pos):
        return pos[max(ghost_idx, 0)]
    return pos[-1] + 1


def compute_layout(
    slots: list,
    scales: list[float],
    base: int,
    spacing: int,
    pad: int,
    ghost_index: int,
    ghost_slot_width: float,
    ghost_target_slot_width: float,
    ghost_prev_index: int,
    ghost_prev_slot_width: float,
    dragged_desktop_path: str | None,
    pinned_icons: list,
) -> tuple:
    """
    Returns (panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
    panel_coords: x=0 is left edge of panel.

    During a drag:
    - The dragged icon's slot is excluded entirely (no empty gap at origin).
    - A phantom slot of ghost_slot_width is injected at ghost_index (counted
      over pinned-app slots, excluding the dragged one).
    - If the ghost index just changed, a second phantom slot
      (ghost_prev_slot_width) is injected at ghost_prev_index to animate the
      old gap closing simultaneously.

    real_slot_map[j] gives the original slots index for slot j, or
    -1 when slot j is a ghost slot.
    """
    sp = spacing

    # Build slot_widths excluding the dragged icon (no empty gap).
    slot_widths: list[int] = []
    real_slot_map: list[int] = []  # -1 for ghost slots
    for i, (icon, sc) in enumerate(zip(slots, scales)):
        is_dragged = _is_dragged_slot(icon, dragged_desktop_path)
        if is_dragged:
            continue
        slot_widths.append(max(1, int(slot_width(icon, base) * sc)))
        real_slot_map.append(i)

    def _find_insert_at(ghost_idx: int) -> int:
        """Index in the current slot_widths/real_slot_map where a ghost at
        pinned-app-slot position ghost_idx should be inserted.
        Skips existing ghost sentinel entries (-1) when counting pinned apps."""
        if dragged_desktop_path is not None and dragged_desktop_path.startswith(
            "home:"
        ):
            return _folder_insert_at(
                real_slot_map, slots, ghost_idx, len(real_slot_map)
            )
        pinned_app_count = 0
        for j, orig_i in enumerate(real_slot_map):
            if orig_i == -1:
                continue  # skip previously inserted ghost sentinels
            if pinned_app_count >= ghost_idx:
                return j
            orig_icon = slots[orig_i]
            if hasattr(orig_icon, "app_entry") and orig_icon in pinned_icons:
                pinned_app_count += 1
        return len(slot_widths)

    ghost_slot_pos = -1
    ghost_prev_slot_pos = -1

    # Inject closing previous ghost slot first (animated transition).
    prev_w = int(ghost_prev_slot_width)
    if prev_w > 0 and ghost_prev_index >= 0 and ghost_prev_index != ghost_index:
        insert_at = _find_insert_at(ghost_prev_index)
        slot_widths.insert(insert_at, prev_w)
        real_slot_map.insert(insert_at, -1)
        ghost_prev_slot_pos = insert_at

    # Inject current ghost slot.
    ghost_w = int(ghost_slot_width)
    if ghost_w > 0:
        insert_at = _find_insert_at(ghost_index)
        slot_widths.insert(insert_at, ghost_w)
        real_slot_map.insert(insert_at, -1)
        ghost_slot_pos = insert_at

    icons_w = sum(slot_widths) + sp * max(len(slot_widths) - 1, 0)

    # Trash always base size, separated by a larger gap
    trash_gap = sp * 3
    trash_w = base
    panel_w = pad + icons_w + trash_gap + trash_w + pad

    # Centre x of each slot (in panel coords)
    centers: list[int] = []
    x = pad
    for w in slot_widths:
        centers.append(x + w // 2)
        x += w + sp

    return panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map


def compute_layout_vertical(
    slots: list,
    scales: list[float],
    base: int,
    spacing: int,
    pad: int,
    ghost_index: int,
    ghost_slot_width: float,
    ghost_prev_index: int,
    ghost_prev_slot_width: float,
    dragged_desktop_path: str | None,
    pinned_icons: list,
) -> tuple:
    """
    Returns (panel_h, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
    panel_coords: y=0 is top edge of panel.

    Vertical layout version of compute_layout.
    """
    sp = spacing

    # Build slot_heights excluding the dragged icon
    slot_heights: list[int] = []
    real_slot_map: list[int] = []
    for i, (icon, sc) in enumerate(zip(slots, scales)):
        is_dragged = _is_dragged_slot(icon, dragged_desktop_path)
        if is_dragged:
            continue
        slot_heights.append(max(1, int(slot_width(icon, base) * sc)))
        real_slot_map.append(i)

    def _find_insert_at(ghost_idx: int) -> int:
        if dragged_desktop_path is not None and dragged_desktop_path.startswith(
            "home:"
        ):
            return _folder_insert_at(
                real_slot_map, slots, ghost_idx, len(real_slot_map)
            )
        pinned_app_count = 0
        for j, orig_i in enumerate(real_slot_map):
            if orig_i == -1:
                continue
            if pinned_app_count >= ghost_idx:
                return j
            orig_icon = slots[orig_i]
            if hasattr(orig_icon, "app_entry") and orig_icon in pinned_icons:
                pinned_app_count += 1
        return len(slot_heights)

    ghost_slot_pos = -1
    ghost_prev_slot_pos = -1

    # Inject closing previous ghost slot
    prev_h = int(ghost_prev_slot_width)
    if prev_h > 0 and ghost_prev_index >= 0 and ghost_prev_index != ghost_index:
        insert_at = _find_insert_at(ghost_prev_index)
        slot_heights.insert(insert_at, prev_h)
        real_slot_map.insert(insert_at, -1)
        ghost_prev_slot_pos = insert_at

    # Inject current ghost slot
    ghost_h = int(ghost_slot_width)
    if ghost_h > 0:
        insert_at = _find_insert_at(ghost_index)
        slot_heights.insert(insert_at, ghost_h)
        real_slot_map.insert(insert_at, -1)
        ghost_slot_pos = insert_at

    icons_h = sum(slot_heights) + sp * max(len(slot_heights) - 1, 0)

    # Trash always base size, separated by a larger gap
    trash_gap = sp * 3
    trash_h = base
    panel_h = pad + icons_h + trash_gap + trash_h + pad

    # Centre y of each slot (in panel coords)
    centers: list[int] = []
    y = pad
    for h in slot_heights:
        centers.append(y + h // 2)
        y += h + sp

    return panel_h, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map


def panel_left(panel_w: int, widget_width: int) -> int:
    """X position of panel left edge within the full-width widget."""
    return (widget_width - panel_w) // 2
