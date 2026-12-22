"""Terminal intégré : VTE si disponible, sinon terminal PTY de secours."""

from __future__ import annotations

import os
import sys
import pty
import select
import signal
import struct
import subprocess
import termios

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


class _VteTerminal(Gtk.Box):
    """Terminal VTE complet (sélection, couleurs, redimensionnement)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.terminal = Vte.Terminal()
        self.terminal.set_hexpand(True)
        self.terminal.set_vexpand(True)
        self.terminal.set_scrollback_lines(10000)
        self.terminal.set_cursor_blink_mode(Vte.CursorBlinkMode.ON)
        self.terminal.set_mouse_autohide(True)
        self.append(self.terminal)
        self._spawned = False

    def _on_spawned(self, terminal, pid, error=None, *_user_data) -> None:
        if error is not None:
            print(f"Terminal VTE : échec du lancement du shell ({error})", file=sys.stderr)
            return
        if pid > 0:
            self._spawned = True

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


class _FallbackTerminal(Gtk.Box):
    """Terminal simple basé sur un PTY et un Gtk.TextView (si VTE absent)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self._master_fd: int = -1
        self._proc: subprocess.Popen | None = None
        self._decoder = __import__("codecs").getincrementaldecoder("utf-8")(errors="replace")

        scroller = Gtk.ScrolledWindow()
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(True)
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.CHAR)
        self.view.add_css_class("terminal-view")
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
        if self._proc is not None:
            return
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
                close_fds=True,
                cwd=os.path.expanduser("~"),
                env=env,
                start_new_session=True,
            )
        finally:
            os.close(slave)
        self._master_fd = master
        self._write_text(f"$ {' '.join(default_shell())}\n")
        GLib.io_add_watch(master, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._on_output)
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
        # Nettoyage minimal des séquences d'échappement ANSI.
        import re

        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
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

    def close(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                os.killpg(os.getpgid(self._proc.pid), signal.SIGHUP)
            except OSError:
                pass


class TerminalWidget(Gtk.Box):
    """Encapsule VTE (si présent) ou le terminal de secours."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.using_vte = HAS_VTE
        self._impl = _VteTerminal() if HAS_VTE else _FallbackTerminal()
        self.append(self._impl)
        self._impl.start()

    def grab_focus_terminal(self) -> None:
        self._impl.grab_focus_terminal()

    def close(self) -> None:
        if isinstance(self._impl, _FallbackTerminal):
            self._impl.close()


# --------------------------------------------------------------------------
# Journal d'activité (commandes, installations, erreurs)
# --------------------------------------------------------------------------
class JournalView(Gtk.ScrolledWindow):
    def __init__(self) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_height(110)
        self.set_max_content_height(180)
        self.set_vexpand(False)
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(False)
        self.view.set_monospace(True)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.add_css_class("journal-view")
        self.buffer = self.view.get_buffer()
        self.set_child(self.view)

    def append(self, message: str) -> None:
        from datetime import datetime

        stamp = datetime.now().strftime("%H:%M:%S")
        end = self.buffer.get_end_iter()
        self.buffer.insert(end, f"[{stamp}] {message}\n")
        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.view.scroll_mark_onscreen(mark)
        self.buffer.delete_mark(mark)

    def clear(self) -> None:
        self.buffer.set_text("")
