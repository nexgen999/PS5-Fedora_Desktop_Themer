"""Application Libadwaita : actions, menu, fenêtre principale."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib  # noqa: E402

from . import __app_id__, __app_name__, __version__  # noqa: E402
from .ui.window import StudioWindow  # noqa: E402


class StudioApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=__app_id__, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.window: StudioWindow | None = None
        GLib.set_prgname(__app_id__)
        GLib.set_application_name(__app_name__)

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        self._setup_actions()
        self.set_accels_for_action("app.quit", ["<Control>q"])
        self.set_accels_for_action("app.check-updates", ["<Control>u"])
        self.set_accels_for_action("app.settings", ["<Control>comma"])
        self.set_accels_for_action("app.changelog", ["F1"])

    def _setup_actions(self) -> None:
        simple_actions = {
            "check-updates": lambda *_: self._window_call(lambda w: w.check_updates(manual=True)),
            "settings": lambda *_: self._window_call(lambda w: w.open_settings()),
            "changelog": lambda *_: self._window_call(lambda w: w.open_changelog()),
            "about": lambda *_: self._window_call(lambda w: w.open_about()),
            "install-local": lambda *_: self._window_call(lambda w: w.install_local_file_dialog()),
            "uninstall": lambda *_: self._window_call(lambda w: w.confirm_uninstall_application()),
            "quit": lambda *_: self.quit(),
        }
        for name, callback in simple_actions.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        self._add_toggle_action("auto-update", "auto_update", lambda w, value: w.set_auto_update(value))
        self._add_toggle_action("auto-restart", "auto_restart", lambda w, value: w.set_auto_restart(value))

    def _add_toggle_action(self, action_name: str, config_attr: str, apply_callback) -> None:
        action = Gio.SimpleAction.new_stateful(action_name, None, GLib.Variant.new_boolean(True))
        self.add_action(action)

        def on_activate(_action, _param) -> None:
            current = action.get_state().get_boolean()
            action.set_state(GLib.Variant.new_boolean(not current))
            self._window_call(lambda w: apply_callback(w, not current))

        action.connect("activate", on_activate)
        self._toggle_handlers = getattr(self, "_toggle_handlers", {})
        self._toggle_handlers[action_name] = (action, config_attr)

    def _window_call(self, callback) -> None:
        if self.window is None:
            return
        callback(self.window)

    def do_activate(self) -> None:
        if self.window is None:
            self.window = StudioWindow(self)
            self._sync_toggle_states()
        self.window.present()

    def _sync_toggle_states(self) -> None:
        if self.window is None:
            return
        for action_name, (action, config_attr) in getattr(self, "_toggle_handlers", {}).items():
            value = bool(getattr(self.window.config, config_attr, True))
            action.set_state(GLib.Variant.new_boolean(value))

    @property
    def version(self) -> str:
        return __version__
