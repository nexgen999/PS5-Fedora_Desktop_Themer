"""Terminal intégré : VTE si disponible, sinon terminal PTY de secours."""

from __future__ import annotations

import os
import re
import sys
import pty
import select
import signal
import subprocess
import termios
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

try:  # VTE 4 (paquet vte291-gtk4 / gir1.2-vte-3.91)
    gi.require_version("Vte", "3.91")
    from gi.repository import Vte  # type: ignore

    HAS_VTE = True
except (ValueError, ImportError):  # pragma: no cover - dépend de la machine
    Vte = None  # type: ignore
    HAS_VTE = False


def default_shell() -> list[str]:
    shell = os.environ.get("SHELL") or "/bin/bash"
    if not os.path.exists(shell):
        shell = "/bin/sh"
    return [shell]


def shell_display_name() -> str:
    """Nom court du shell lancé (ex. « bash »)."""
    try:
        return Path(default_shell()[0]).name or "shell"
    except Exception:  # noqa: BLE001 - affichage seulement
        return "shell"


# Palette sombre lisible (16 couleurs ANSI) pour le terminal VTE.
_VTE_PALETTE = (
    "#1e1e1e", "#f66151", "#33d17a", "#f8e45c",
    "#62a0ea", "#c061cb", "#33c7de", "#d0d0d0",
    "#5e5c64", "#ff7b72", "#57e389", "#ffd866",
    "#99c1f1", "#dc8add", "#56d4dd", "#ffffff",
)


class _VteTerminal(Gtk.Box):
    """Terminal VTE complet (sélection, couleurs, redimensionnement)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.add_css_class("terminal-frame")
        self._spawned = False
        self._pid = 0
        self.shell_name = shell_display_name()
        self.terminal = Vte.Terminal()
        self.terminal.set_hexpand(True)
        self.terminal.set_vexpand(True)
        self.terminal.set_scrollback_lines(10000)
        try:
            self.terminal.set_cursor_blink_mode(Vte.CursorBlinkMode.ON)
            self.terminal.set_mouse_autohide(True)
        except (AttributeError, TypeError):
            pass
        self.terminal.add_css_class("terminal-widget")
        self._apply_dark_colors()
        self.append(self.terminal)

    def _apply_dark_colors(self) -> None:
        """Applique un fond sombre et une palette ANSI lisible (si l'API existe)."""
        try:
            fg = Gdk.RGBA()
            bg = Gdk.RGBA()
            if not fg.parse("#e6e6e6") or not bg.parse("#15171c"):
                return
            palette: list[Gdk.RGBA] = []
            for value in _VTE_PALETTE:
                color = Gdk.RGBA()
                if color.parse(value):
                    palette.append(color)
            self.terminal.set_colors(fg, bg, palette)
        except (AttributeError, TypeError, GLib.Error):
            pass

    def _on_spawned(self, terminal, pid, error=None, *_user_data) -> None:
        if error is not None or pid <= 0:
            self._spawned = False
            self._pid = 0
            print(f"Terminal VTE : échec du lancement du shell ({error})", file=sys.stderr)
            return
        self._spawned = True
        self._pid = int(pid)

    def start(self) -> None:
        if self._spawned:
            return
        cwd = os.path.expanduser("~")
        envv = [f"{k}={v}" for k, v in os.environ.items() if k not in {"PYTHONPATH"}]
        # Ordre réel de Vte.Terminal.spawn_async (VTE 3.91) :
        # pty_flags, cwd, argv, envv, spawn_flags, child_setup, child_setup_data,
        # timeout, cancellable, callback, user_data
        self.terminal.spawn_async(
            Vte.PtyFlags.DEFAULT,
            cwd,
            default_shell(),
            envv,
            GLib.SpawnFlags.DEFAULT,
            None,
            None,
            -1,
            None,
            self._on_spawned,
            None,
        )

    def grab_focus_terminal(self) -> None:
        self.terminal.grab_focus()

    def clear(self) -> None:
        try:
            self.terminal.reset(True, True)
        except (AttributeError, TypeError, GLib.Error):
            pass

    def close(self) -> None:
        """Termine le shell lancé (sans fermer le widget)."""
        if self._pid > 0:
            try:
                os.kill(self._pid, signal.SIGHUP)
            except OSError:
                pass
        self._spawned = False
        self._pid = 0

    def restart(self) -> None:
        self.close()
        GLib.timeout_add(150, self._restart_now)

    def _restart_now(self) -> bool:
        self.start()
        return False


class _FallbackTerminal(Gtk.Box):
    """Terminal simple basé sur un PTY et un Gtk.TextView (si VTE absent)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.add_css_class("terminal-frame")
        self._master_fd: int = -1
        self._proc: subprocess.Popen | None = None
        self._watch_id: int = 0
        self._decoder = __import__("codecs").getincrementaldecoder("utf-8")(errors="replace")
        self.shell_name = shell_display_name()

        scroller = Gtk.ScrolledWindow()
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(True)
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.CHAR)
        self.view.add_css_class("terminal-view")
        self.view.add_css_class("terminal-widget")
        self.buffer = self.view.get_buffer()
        scroller.set_child(self.view)
        self.append(scroller)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.view.add_controller(keys)

        hint = Gtk.Label(label="Terminal de secours (VTE n'est pas installé : sudo dnf install vte291-gtk4)")
        hint.add_css_class("dim-label")
        hint.add_css_class("caption")
        self.append(hint)

    def start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        self._decoder = __import__("codecs").getincrementaldecoder("utf-8")(errors="replace")
        master, slave = pty.openpty()
        try:
            attrs = termios.tcgetattr(slave)
            attrs[3] &= ~termios.ECHO
            termios.tcsetattr(slave, termios.TCSANOW, attrs)
        except termios.error:
            pass
        env = os.environ.copy()
        env["TERM"] = "xterm-256color"
        try:
            self._proc = subprocess.Popen(
                default_shell(),
                stdin=slave,
                stdout=slave,
                stderr=slave,
                preexec_fn=os.setsid,
                close_fds=True,
                cwd=os.path.expanduser("~"),
                env=env,
            )
        finally:
            os.close(slave)
        self._master_fd = master
        self._write_text(f"$ {' '.join(default_shell())}\n")
        self._watch_id = GLib.io_add_watch(master, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._on_output)
        self.view.grab_focus()

    def _write_text(self, text: str) -> None:
        end = self.buffer.get_end_iter()
        self.buffer.insert(end, text)
        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.view.scroll_mark_onscreen(mark)
        self.buffer.delete_mark(mark)

    def _on_output(self, _fd, condition) -> bool:
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            return False
        try:
            data = os.read(self._master_fd, 4096)
        except OSError:
            return False
        if not data:
            return False
        text = self._decoder.decode(data)
        # Nettoyage minimal des séquences d'échappement ANSI et contrôles.
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
        text = re.sub(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", text)
        text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if text:
            GLib.idle_add(self._write_text, text)
        return True

    def _send(self, data: bytes) -> None:
        if self._master_fd < 0:
            return
        try:
            os.write(self._master_fd, data)
        except OSError:
            pass

    def _on_key(self, _controller, keyval, _keycode, state) -> bool:
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._send(b"\r")
            self._write_text("\n")
            return True
        if keyval == Gdk.KEY_BackSpace:
            self._send(b"\x7f")
            return True
        if keyval == Gdk.KEY_Tab:
            self._send(b"\t")
            return True
        if keyval == Gdk.KEY_Escape:
            self._send(b"\x1b")
            return True
        if keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            self._send(b"\x1b[5~" if keyval == Gdk.KEY_Page_Up else b"\x1b[6~")
            return False
        if keyval in (Gdk.KEY_Home, Gdk.KEY_End, Gdk.KEY_Delete):
            code = {
                Gdk.KEY_Home: b"\x1b[H",
                Gdk.KEY_End: b"\x1b[F",
                Gdk.KEY_Delete: b"\x1b[3~",
            }[keyval]
            self._send(code)
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right):
            code = {"Up": b"\x1b[A", "Down": b"\x1b[B", "Right": b"\x1b[C", "Left": b"\x1b[D"}[
                Gdk.keyval_name(keyval).replace("KP_", "")
            ]
            self._send(code)
            return True
        if ctrl and keyval < 128:
            char = chr(keyval).lower()
            if "a" <= char <= "z":
                self._send(bytes([keyval & 0x1F]))
                if char == "c":
                    self._write_text("^C\n")
                if char == "l":
                    self.buffer.set_text("")
                if char == "d":
                    self._write_text("^D\n")
                return True
        if ctrl:
            return False
        unicode_value = Gdk.keyval_to_unicode(keyval)
        if unicode_value:
            text = chr(unicode_value)
            self._send(text.encode("utf-8"))
            self._write_text(text)
            return True
        return False

    def grab_focus_terminal(self) -> None:
        self.view.grab_focus()

    def clear(self) -> None:
        self.buffer.set_text("")

    def _stop(self) -> None:
        if self._watch_id:
            try:
                GLib.source_remove(self._watch_id)
            except GLib.Error:
                pass
            self._watch_id = 0
        if self._proc is not None and self._proc.poll() is None:
            try:
                os.killpg(os.getpgid(self._proc.pid), signal.SIGHUP)
            except OSError:
                pass
        self._proc = None
        if self._master_fd >= 0:
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            self._master_fd = -1

    def close(self) -> None:
        self._stop()

    def restart(self) -> None:
        self._stop()
        self.buffer.set_text("")
        GLib.timeout_add(150, self._restart_now)

    def _restart_now(self) -> bool:
        self.start()
        return False


class TerminalWidget(Gtk.Box):
    """Encapsule VTE (si présent) ou le terminal de secours."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.add_css_class("terminal-frame")
        self.using_vte = HAS_VTE
        self._impl = _VteTerminal() if HAS_VTE else _FallbackTerminal()
        self.append(self._impl)
        self._impl.start()

    @property
    def shell_name(self) -> str:
        return getattr(self._impl, "shell_name", shell_display_name())

    def grab_focus_terminal(self) -> None:
        self._impl.grab_focus_terminal()

    def clear(self) -> None:
        self._impl.clear()

    def restart(self) -> None:
        self._impl.restart()

    def close(self) -> None:
        self._impl.close()


# --------------------------------------------------------------------------
# Journal d'activité (commandes, installations, erreurs)
# --------------------------------------------------------------------------
_ERROR_WORDS = (
    "erreur", "échec", "echec", "échoué", "echoue", "échouée", "impossible",
    "refusé", "refuse", "introuvable", "corrompu", "invalide", "dangereuse",
)
_SUCCESS_WORDS = (
    "installé", "installée", "installés", "appliqué", "appliquée", "appliqués",
    "terminé", "terminée", "enregistré", "enregistrée", "supprimé", "supprimée",
    "restauré", "restaurée", "réussi", "réussie", "activée", "désactivée",
    "désinstallé", "désinstallée", "appliquées", "appliqués", " ok", "ok.",
)
_WARN_WORDS = ("avertissement", "attention", "limite", "réessayer", "bientôt")


def _classify(message: str) -> str:
    text = str(message or "")
    lowered = text.lower()
    if text.startswith("$ ") or text.startswith("$"):
        return "command"
    if any(word in lowered for word in _ERROR_WORDS):
        return "error"
    if any(word in lowered for word in _WARN_WORDS):
        return "warn"
    if any(word in lowered for word in _SUCCESS_WORDS):
        return "success"
    return "info"


class JournalView(Gtk.ScrolledWindow):
    """Journal coloré des opérations, avec filtre et copie."""

    MAX_LINES = 3000

    def __init__(self) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_height(110)
        self.set_max_content_height(200)
        self.set_vexpand(False)
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(False)
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.add_css_class("journal-view")
        self.buffer = self.view.get_buffer()
        self.set_child(self.view)

        self._history: list[tuple[str, str, str]] = []
        self._filter = ""
        self._tags: dict[str, Gtk.TextTag] = {}
        self._create_tags()

    def _create_tags(self) -> None:
        table = self.buffer.get_tag_table()
        specs: dict[str, dict[str, object]] = {
            "ts": {"foreground": "#9a9996", "scale": 0.92},
            "error": {"foreground": "#e01b24", "weight": 600},
            "success": {"foreground": "#26a269", "weight": 600},
            "warn": {"foreground": "#e5a50a", "weight": 600},
            "command": {"foreground": "#3584e4", "weight": 700},
            "info": {},
        }
        for name, props in specs.items():
            tag = Gtk.TextTag.new(name)
            for key, value in props.items():
                try:
                    tag.set_property(key.replace("_", "-"), value)
                except (TypeError, ValueError):
                    pass
            table.add(tag)
            self._tags[name] = tag

    # -- API publique -------------------------------------------------------
    def append(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        level = _classify(message)
        entry = (stamp, str(message), level)
        self._history.append(entry)
        if len(self._history) > self.MAX_LINES:
            self._history = self._history[-self.MAX_LINES :]
            self._rebuild()
            return
        if self._matches(entry):
            self._insert(entry)

    def append_command(self, command: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        entry = (stamp, f"$ {command}", "command")
        self._history.append(entry)
        if len(self._history) > self.MAX_LINES:
            self._history = self._history[-self.MAX_LINES :]
            self._rebuild()
            return
        if self._matches(entry):
            self._insert(entry)

    def clear(self) -> None:
        self._history.clear()
        self.buffer.set_text("")

    def text(self) -> str:
        return "\n".join(f"[{stamp}] {message}" for stamp, message, _level in self._history)

    def line_count(self) -> int:
        return len(self._history)

    def copy_all(self) -> bool:
        try:
            display = Gdk.Display.get_default()
            if display is None:
                return False
            clipboard = display.get_clipboard()
            clipboard.set(self.text())
            return True
        except (AttributeError, TypeError, GLib.Error):
            return False

    def set_filter(self, text: str) -> None:
        new_filter = str(text or "").strip().lower()
        if new_filter == self._filter:
            return
        self._filter = new_filter
        self._rebuild()

    # -- rendu --------------------------------------------------------------
    def _matches(self, entry: tuple[str, str, str]) -> bool:
        if not self._filter:
            return True
        return self._filter in entry[1].lower()

    def _insert(self, entry: tuple[str, str, str]) -> None:
        stamp, message, level = entry
        auto_scroll = self._at_bottom()
        end = self.buffer.get_end_iter()
        self.buffer.insert_with_tags(end, f"[{stamp}] ", self._tags["ts"])
        end = self.buffer.get_end_iter()
        tag_names = [self._tags["info"]]
        if level in self._tags and level != "info":
            tag_names.append(self._tags[level])
        self.buffer.insert_with_tags(end, f"{message}\n", *tag_names)
        if auto_scroll:
            GLib.idle_add(self._scroll_to_end)

    def _scroll_to_end(self) -> bool:
        vadj = self.get_vadjustment()
        if vadj is not None:
            vadj.set_value(vadj.get_upper())
        return False

    def _at_bottom(self) -> bool:
        vadj = self.get_vadjustment()
        if vadj is None or vadj.get_upper() <= vadj.get_page_size():
            return True
        return (vadj.get_upper() - vadj.get_value() - vadj.get_page_size()) < 40

    def _rebuild(self) -> None:
        self.buffer.set_text("")
        for entry in self._history:
            if self._matches(entry):
                self._insert(entry)
        GLib.idle_add(self._scroll_to_end)
