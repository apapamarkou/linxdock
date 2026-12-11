"""Tests for DockWindow config file watcher (Requirements 13.2, 13.3)."""

from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import QEventLoop, QTimer

from linxdock.config import DockConfig, save_config

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@contextmanager
def _window_ctx(config_path: Path):
    """Yield a DockWindow with the given config path, keeping all patches active.

    get_config_path is imported lazily inside DockWindow.__init__ and also
    inside _on_config_file_changed / _reload_config_if_changed, so we patch
    it at the source module (linxdock.config) for the full duration.
    """
    from linxdock.dock_window import DockWindow

    with (
        patch("linxdock.dock_window.apply_layer_shell", return_value=False),
        patch("linxdock.dock_window.register_dbus_adapter", return_value=(None, None)),
        patch("linxdock.dock_window.TaskManager"),
        patch("linxdock.config.get_config_path", return_value=config_path),
    ):
        cfg = DockConfig()
        win = DockWindow(cfg)
        try:
            yield win
        finally:
            win.close()


# ---------------------------------------------------------------------------
# 1. Watcher is set up with the config file path
# ---------------------------------------------------------------------------


def test_config_watcher_watches_config_file(qapp_session, tmp_path):
    """DockWindow._config_watcher must watch the config file (Req 13.3)."""
    config_path = tmp_path / "config.toml"
    save_config(DockConfig(), config_path)

    with _window_ctx(config_path) as win:
        watched = win._config_watcher.files()
        assert (
            str(config_path) in watched
        ), f"Expected {config_path} in watcher.files(), got {watched}"
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 2. _on_config_file_changed re-adds the path after atomic replace
# ---------------------------------------------------------------------------


def test_on_config_file_changed_re_adds_path(qapp_session, tmp_path):
    """After an inode-replace write, _on_config_file_changed re-adds the path (Req 13.3)."""
    config_path = tmp_path / "config.toml"
    save_config(DockConfig(), config_path)

    with _window_ctx(config_path) as win:
        # Simulate what QFileSystemWatcher does on atomic replace: drop the path
        win._config_watcher.removePath(str(config_path))
        assert str(config_path) not in win._config_watcher.files()

        # Call the slot as the watcher would (get_config_path patch still active)
        win._on_config_file_changed(str(config_path))

        assert (
            str(config_path) in win._config_watcher.files()
        ), "Path should be re-added to watcher after _on_config_file_changed"
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 3. _on_config_file_changed skips when _saving_config is True
# ---------------------------------------------------------------------------


def test_saving_config_flag_suppresses_reload(qapp_session, tmp_path):
    """_on_config_file_changed must not start the timer when _saving_config is True (Req 13.2)."""
    config_path = tmp_path / "config.toml"
    save_config(DockConfig(), config_path)

    with _window_ctx(config_path) as win:
        win._saving_config = True
        win._config_watcher.removePath(str(config_path))

        win._on_config_file_changed(str(config_path))

        assert (
            not win._config_reload_timer.isActive()
        ), "Reload timer must not start when _saving_config is True"
        win._saving_config = False
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 4. _reload_config_if_changed applies new config to dock_bar
# ---------------------------------------------------------------------------


def test_reload_applies_changed_config_to_dock_bar(qapp_session, tmp_path):
    """When the config on disk differs, apply_config must be called on dock_bar (Req 13.2)."""
    config_path = tmp_path / "config.toml"
    save_config(DockConfig(icon_size=48), config_path)

    new_cfg = DockConfig(icon_size=64)

    with _window_ctx(config_path) as win:
        with (
            patch.object(win.dock_bar, "apply_config") as mock_apply,
            patch("linxdock.config.load_config", return_value=new_cfg),
        ):
            win._reload_config_if_changed()

        mock_apply.assert_called_once_with(new_cfg)
        assert win.config is new_cfg
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 5. _reload_config_if_changed is a no-op when config matches what's loaded
# ---------------------------------------------------------------------------


def test_reload_no_op_when_config_unchanged(qapp_session, tmp_path):
    """_reload_config_if_changed must not call apply_config when config is identical (Req 13.2)."""
    config_path = tmp_path / "config.toml"
    cfg = DockConfig(icon_size=48)
    save_config(cfg, config_path)

    with _window_ctx(config_path) as win:
        # Return a config with identical values to the one already loaded
        same_cfg = DockConfig(**asdict(cfg))
        same_cfg.appearance = cfg.appearance

        with (
            patch.object(win.dock_bar, "apply_config") as mock_apply,
            patch("linxdock.config.load_config", return_value=same_cfg),
        ):
            win._reload_config_if_changed()

        mock_apply.assert_not_called()
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 6. End-to-end: writing a new config file triggers watcher and applies config
# ---------------------------------------------------------------------------


def test_watcher_fires_on_file_write(qapp_session, tmp_path):
    """Writing a modified config file must trigger the watcher and apply the new config (Req 13.3)."""
    config_path = tmp_path / "config.toml"
    save_config(DockConfig(icon_size=48), config_path)

    with _window_ctx(config_path) as win:
        applied: list[DockConfig] = []
        original_apply = win.dock_bar.apply_config

        def capture_apply(c):
            applied.append(c)
            original_apply(c)

        win.dock_bar.apply_config = capture_apply

        # Atomic replace — the same way Preferences dialog writes the file
        new_cfg = DockConfig(icon_size=64)
        save_config(new_cfg, config_path)

        # Wait up to 5 s for watcher notification + debounce timer (500 ms).
        # inotify delivery can lag by ~1 s when other windows are alive.
        loop = QEventLoop()
        poll = QTimer()
        poll.timeout.connect(lambda: loop.quit() if applied else None)
        poll.start(50)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        poll.stop()

        assert (
            len(applied) >= 1
        ), "apply_config was not called after writing a new config file"
        assert applied[-1].icon_size == 64

    qapp_session.processEvents()
