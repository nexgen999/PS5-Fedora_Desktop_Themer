"""Page « Installés » : éléments gérés par l'application et éléments détectés sur le système."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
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
        self._filter = "all"
        self._items: list[FoundItem] = []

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
        browse_button = make_button("Parcourir les thèmes", "system-search-symbolic", css=("pill", "suggested-action"))
        browse_button.set_halign(Gtk.Align.CENTER)
        browse_button.connect("clicked", lambda *_: self.window.view_stack.set_visible_child_name("browse"))
        self.empty_page.set_child(browse_button)
        self.stack.add_named(self.empty_page, "empty")

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(940)
        clamp.set_margin_top(20)
        clamp.set_margin_bottom(28)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)

        # En-tête de la page
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        head_titles.set_hexpand(True)
        head_titles.append(make_label("Installés", css=("title-1",)))
        self.summary_label = make_label("", css=("dim-label", "caption"), wrap=True)
        head_titles.append(self.summary_label)
        header.append(head_titles)
        root.append(header)

        # Filtres
        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        filters.add_css_class("linked")
        filters.set_halign(Gtk.Align.START)
        self._filter_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, label in (("all", "Tout"), ("managed", "Installés par l'application"), ("system", "Détectés sur le système")):
            button = Gtk.ToggleButton(label=label)
            button.add_css_class("flat")
            button.connect("toggled", self._on_filter_toggled, key)
            filters.append(button)
            self._filter_buttons[key] = button
        self._filter_buttons["all"].set_active(True)
        root.append(filters)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        root.append(self.list_box)

        clamp.set_child(root)
        scroller.set_child(clamp)
        self.stack.add_named(scroller, "list")

        self.refresh()

    # -- filtres ------------------------------------------------------------
    def _on_filter_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if not button.get_active():
            # On garde toujours un filtre actif.
            if self._filter == key:
                button.set_active(True)
            return
        if self._filter == key:
            return
        self._filter = key
        for other_key, other in self._filter_buttons.items():
            if other_key != key and other.get_active():
                other.set_active(False)
        self._rebuild()

    def _matches_filter(self, item: FoundItem) -> bool:
        if self._filter == "managed":
            return item.managed
        if self._filter == "system":
            return not item.managed
        return True

    # -- données ------------------------------------------------------------
    def refresh(self) -> None:
        self._items = scan_installed(self.window.paths, self.window.manifest)
        if not self._items:
            self.summary_label.set_text("")
            self.stack.set_visible_child_name("empty")
            return
        self.stack.set_visible_child_name("list")
        self._rebuild()

    def _rebuild(self) -> None:
        while True:
            child = self.list_box.get_first_child()
            if child is None:
                break
            self.list_box.remove(child)

        items = self._items
        managed = sum(1 for it in items if it.managed)
        detected = len(items) - managed
        parts = [f"{len(items)} élément(s)"]
        if managed:
            parts.append(f"{managed} installé(s) par l'application")
        if detected:
            parts.append(f"{detected} détecté(s) sur le système")
        self.summary_label.set_text(" · ".join(parts))
        self._filter_buttons["managed"].set_label(f"Application ({managed})")
        self._filter_buttons["system"].set_label(f"Système ({detected})")

        visible = [it for it in items if self._matches_filter(it)]
        if not visible:
            empty = make_label(
                "Aucun élément pour ce filtre." if self._filter != "all" else "Aucun élément.", css=("dim-label",), wrap=True
            )
            empty.set_margin_top(12)
            self.list_box.append(empty)
            return

        order = [c.key for c in CATEGORIES]
        grouped: dict[str, list[FoundItem]] = {}
        for item in visible:
            grouped.setdefault(item.kind, []).append(item)
        for kind in order + [k for k in grouped if k not in order]:
            group = grouped.get(kind)
            if not group:
                continue
            self.list_box.append(self._make_group_header(kind, len(group)))
            listbox = Gtk.ListBox()
            listbox.set_selection_mode(Gtk.SelectionMode.NONE)
            listbox.add_css_class("boxed-list")
            listbox.add_css_class("installed-list")
            for item in group:
                listbox.append(self._make_row(item))
            self.list_box.append(listbox)

        footer = make_label(
            f"Dossier de données : {self.window.paths.data_dir}", css=("dim-label", "caption"), wrap=True, selectable=True
        )
        footer.set_margin_top(2)
        self.list_box.append(footer)

    def _make_group_header(self, kind: str, count: int) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.add_css_class("installed-group-header")
        icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(kind, "folder-symbolic"))
        icon.set_pixel_size(18)
        icon.add_css_class("dim-label")
        box.append(icon)
        box.append(make_label(KIND_LABELS.get(kind, kind), css=("installed-group-title",)))
        badge = make_label(str(count), css=("count-pill", "caption"))
        badge.set_valign(Gtk.Align.CENTER)
        box.append(badge)
        return box

    def _make_row(self, item: FoundItem) -> Adw.ActionRow:
        row = Adw.ActionRow()
        row.add_css_class("installed-row")
        row.set_title(item.name)
        row.set_title_lines(2)
        kind_label = KIND_LABELS.get(item.kind, item.kind)
        if item.managed and item.installed_at:
            line1 = f"{kind_label} · Installé le {_format_date(item.installed_at)} · {item.file_count} fichiers"
        else:
            line1 = f"{kind_label} · Détecté sur le système · {item.file_count} fichiers"
        row.set_subtitle(f"{line1}\n{item.path}")
        row.set_subtitle_lines(2)
        row.set_subtitle_selectable(True)
        row.set_tooltip_text(item.path)

        icon_box = Gtk.CenterBox()
        icon_box.set_size_request(36, 36)
        icon_box.add_css_class("installed-icon")
        icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(item.kind, "folder-symbolic"))
        icon.set_pixel_size(18)
        icon_box.set_center_widget(icon)
        icon_box.set_valign(Gtk.Align.CENTER)
        row.add_prefix(icon_box)

        badge = make_label(
            "Application" if item.managed else "Système",
            css=("badge-installed" if item.managed else "badge-system", "caption"),
        )
        badge.set_valign(Gtk.Align.CENTER)
        badge.set_tooltip_text("Installé par Fedora Theme Studio" if item.managed else "Détecté sur le système")
        row.add_suffix(badge)

        folder_button = make_button("", "folder-symbolic", css=("flat",))
        folder_button.set_tooltip_text(f"Ouvrir le dossier de {item.name}")
        folder_button.set_valign(Gtk.Align.CENTER)
        folder_button.connect("clicked", lambda *_: self.window.open_path(Path(item.path)))
        row.add_suffix(folder_button)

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
