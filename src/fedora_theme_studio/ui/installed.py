"""Page « Installés » : éléments gérés par l'application et éléments détectés sur le système."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from .. import installer  # noqa: E402
from ..config import CATEGORIES, KIND_ICONS, KIND_LABELS  # noqa: E402
from ..scanner import FoundItem, remove_unmanaged, scan_installed  # noqa: E402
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
            title="Aucun élément trouvé",
            description="Aucun thème, jeu d'icônes, curseur, fond d'écran ou extension n'a été trouvé dans "
            "vos dossiers GNOME (~/.local/share/themes, icons, backgrounds, gnome-shell/extensions). "
            "Parcourez les thèmes puis cliquez sur « Installer ».",
            icon_name="folder-download-symbolic",
        )
        self.stack.add_named(self.empty_page, "empty")

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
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
        items = scan_installed(self.window.paths, self.window.manifest)
        if not items:
            self.stack.set_visible_child_name("empty")
            return
        self.stack.set_visible_child_name("list")

        order = [c.key for c in CATEGORIES]
        grouped: dict[str, list[FoundItem]] = {}
        for item in items:
            grouped.setdefault(item.kind, []).append(item)
        for kind in order + [k for k in grouped if k not in order]:
            group = grouped.get(kind)
            if not group:
                continue
            header = make_label(f"{KIND_LABELS.get(kind, kind)} ({len(group)})", css=("heading",))
            self.list_box.append(header)
            listbox = Gtk.ListBox()
            listbox.set_selection_mode(Gtk.SelectionMode.NONE)
            listbox.add_css_class("boxed-list")
            for item in group:
                listbox.append(self._make_row(item))
            self.list_box.append(listbox)

        managed = sum(1 for it in items if it.managed)
        detected = len(items) - managed
        parts = [f"{len(items)} élément(s)"]
        if managed:
            parts.append(f"{managed} installé(s) par l'application")
        if detected:
            parts.append(f"{detected} détecté(s) sur le système")
        summary = make_label(
            " · ".join(parts) + f" — dossier de données : {self.window.paths.data_dir}",
            css=("dim-label", "caption"),
            wrap=True,
        )
        self.list_box.append(summary)

    def _make_row(self, item: FoundItem) -> Adw.ActionRow:
        row = Adw.ActionRow()
        row.set_title(item.name)
        row.set_title_lines(2)
        kind_label = KIND_LABELS.get(item.kind, item.kind)
        if item.managed and item.installed_at:
            subtitle = f"{kind_label} · Installé le {_format_date(item.installed_at)} · {item.file_count} fichiers · {item.path}"
        else:
            subtitle = f"{kind_label} · Détecté sur le système · {item.file_count} fichiers · {item.path}"
        row.set_subtitle(subtitle)
        row.set_subtitle_lines(2)
        row.set_subtitle_selectable(True)
        row.set_tooltip_text(item.path)
        icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(item.kind, "folder-symbolic"))
        icon.set_valign(Gtk.Align.CENTER)
        row.add_prefix(icon)

        configure_button = make_button("", "emblem-system-symbolic", css=("flat",))
        configure_button.set_tooltip_text(f"Configurer {item.name}")
        configure_button.set_valign(Gtk.Align.CENTER)
        configure_button.connect("clicked", lambda *_: self.window.open_config_for(item.kind, item))
        row.add_suffix(configure_button)

        remove_button = make_button("", "user-trash-symbolic", css=("flat",))
        remove_button.set_tooltip_text(f"Supprimer {item.name}")
        remove_button.set_valign(Gtk.Align.CENTER)
        remove_button.connect("clicked", lambda *_: self._ask_remove(item, remove_button))
        row.add_suffix(remove_button)
        return row

    # -- suppression --------------------------------------------------------
    def _ask_remove(self, item: FoundItem, button: Gtk.Button) -> None:
        if item.managed:
            body = "Les fichiers installés par Fedora Theme Studio seront supprimés de votre dossier personnel."
        else:
            body = (
                f"Ce dossier a été détecté sur votre système (non installé par l'application) :\n{item.path}\n\n"
                "La suppression est définitive."
            )
        dialog = Adw.AlertDialog(heading=f"Supprimer « {item.name} » ?", body=body)
        dialog.add_response("cancel", "Annuler")
        dialog.add_response("remove", "Supprimer")
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")

        def on_response(_dialog, response: str) -> None:
            if response == "remove":
                self._remove(item, button)

        dialog.connect("response", on_response)
        dialog.present(self.get_root())

    def _remove(self, item: FoundItem, button: Gtk.Button) -> None:
        button.set_sensitive(False)
        self.window.journal.append(f"Suppression de « {item.name} » ({item.path})…")
        paths = self.window.paths
        manifest = self.window.manifest

        def work():
            if item.managed and item.entry_id is not None:
                return installer.uninstall_entry(item.entry_id, paths=paths, manifest=manifest)
            remove_unmanaged(item.path, paths)
            return None

        def done(result) -> None:
            self.window.journal.append(f"« {item.name} » supprimé.")
            self.window.toast(f"« {item.name} » supprimé")
            self.window.on_item_changed()

        def error(exc: Exception) -> None:
            message = str(exc) or "Erreur pendant la suppression."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            button.set_sensitive(True)

        run_async(work, done, error)
