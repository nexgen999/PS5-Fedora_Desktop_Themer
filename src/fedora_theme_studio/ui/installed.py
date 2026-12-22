"""Page « Installés » : liste des éléments installés avec désinstallation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from .. import installer  # noqa: E402
from ..config import CATEGORIES, KIND_ICONS, KIND_LABELS  # noqa: E402
from .dialogs import confirm_uninstall  # noqa: E402
from .widgets import make_button, make_label, run_async  # noqa: E402


def _format_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%d/%m/%Y %H:%M")
    except (ValueError, OSError):
        return iso[:16].replace("T", " ")


class InstalledPage(Gtk.Box):
    def __init__(self, window: Any) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.set_vexpand(True)
        self.set_hexpand(True)

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.append(self.stack)

        self.empty_page = Adw.StatusPage(
            title="Aucun élément installé",
            description="Parcourez les thèmes, icônes, curseurs, fonds d'écran et extensions, "
            "puis cliquez sur « Installer ». Les éléments installés apparaissent ici.",
            icon_name="folder-download-symbolic",
        )
        self.stack.add_named(self.empty_page, "empty")

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(820)
        clamp.set_margin_top(16)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(14)
        clamp.set_margin_end(14)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        clamp.set_child(self.list_box)
        scroller.set_child(clamp)
        self.stack.add_named(scroller, "list")

        self.refresh()

    def refresh(self) -> None:
        while True:
            child = self.list_box.get_first_child()
            if child is None:
                break
            self.list_box.remove(child)
        entries = self.window.manifest.all()
        if not entries:
            self.stack.set_visible_child_name("empty")
            return
        self.stack.set_visible_child_name("list")

        order = [c.key for c in CATEGORIES]
        grouped: dict[str, list[installer.InstalledEntry]] = {}
        for entry in entries:
            grouped.setdefault(entry.kind, []).append(entry)
        for kind in order + [k for k in grouped if k not in order]:
            items = grouped.get(kind)
            if not items:
                continue
            header = make_label(f"{KIND_LABELS.get(kind, kind)} ({len(items)})", css=("heading",))
            self.list_box.append(header)
            listbox = Gtk.ListBox()
            listbox.set_selection_mode(Gtk.SelectionMode.NONE)
            listbox.add_css_class("boxed-list")
            for entry in items:
                listbox.append(self._make_row(entry))
            self.list_box.append(listbox)

        count = len(entries)
        summary = make_label(
            f"{count} élément(s) installé(s) — dossier de données : {self.window.paths.data_dir}",
            css=("dim-label", "caption"),
        )
        self.list_box.append(summary)

    def _make_row(self, entry: installer.InstalledEntry) -> Adw.ActionRow:
        row = Adw.ActionRow()
        row.set_title(entry.name)
        row.set_title_lines(2)
        location = ", ".join(entry.paths)
        subtitle = f"Installé le {_format_date(entry.installed_at)} · {entry.file_count} fichiers"
        row.set_subtitle(subtitle)
        row.set_subtitle_selectable(True)
        row.set_tooltip_text(location)
        icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(entry.kind, "folder-symbolic"))
        icon.set_valign(Gtk.Align.CENTER)
        row.add_prefix(icon)

        button = make_button("", "user-trash-symbolic", css=("flat",))
        button.set_tooltip_text(f"Désinstaller {entry.name}")
        button.set_valign(Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: self._ask_uninstall(entry, button))
        row.add_suffix(button)
        return row

    def _ask_uninstall(self, entry: installer.InstalledEntry, button: Gtk.Button) -> None:
        confirm_uninstall(self.get_root(), entry.name, lambda: self._uninstall(entry, button))

    def _uninstall(self, entry: installer.InstalledEntry, button: Gtk.Button) -> None:
        button.set_sensitive(False)
        self.window.journal.append(f"Désinstallation de « {entry.name} »…")
        paths = self.window.paths
        manifest = self.window.manifest

        def work():
            return installer.uninstall_entry(entry.id, paths=paths, manifest=manifest)

        def done(result) -> None:
            self.window.journal.append(f"« {entry.name} » désinstallé.")
            self.window.toast(f"« {entry.name} » désinstallé")
            self.window.on_item_changed()

        def error(exc: Exception) -> None:
            message = str(exc) or "Erreur pendant la désinstallation."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            button.set_sensitive(True)

        run_async(work, done, error)
