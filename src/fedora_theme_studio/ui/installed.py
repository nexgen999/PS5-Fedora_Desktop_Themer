"""Page « Installés » : éléments gérés par l'application et éléments détectés sur le système."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from .. import installer  # noqa: E402
from ..config import CATEGORIES, KIND_ICONS, KIND_LABELS  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..scanner import FoundItem, remove_unmanaged, scan_installed  # noqa: E402
from .widgets import make_button, make_label, run_async, set_button_label  # noqa: E402

EMPTY_DESCRIPTION = (
    "Aucun thème, jeu d'icônes, curseur, fond d'écran ou extension n'a été trouvé dans "
    "vos dossiers GNOME (~/.local/share/themes, icons, backgrounds, gnome-shell/extensions). "
    "Parcourez les thèmes puis cliquez sur « Installer »."
)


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
        self._nav_rows: dict[str, Gtk.ListBoxRow] = {}
        self._updating_nav = False
        self._search_text = ""
        self._selected_paths: set[str] = set()
        self._updates: dict[int, installer.ItemUpdate] = {}
        self._checking_updates = False

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.append(self.stack)

        self.empty_page = Adw.StatusPage(
            title=tr("Aucun élément trouvé"),
            description=tr(EMPTY_DESCRIPTION),
            icon_name="folder-download-symbolic",
        )
        browse_button = make_button("Parcourir les thèmes", "system-search-symbolic", css=("pill", "suggested-action"))
        browse_button.set_halign(Gtk.Align.CENTER)
        browse_button.connect("clicked", lambda *_: self.window.view_stack.set_visible_child_name("browse"))
        self.empty_page.set_child(browse_button)
        self.stack.add_named(self.empty_page, "empty")

        # Page avec barre latérale des catégories + liste à droite
        page_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        page_box.set_vexpand(True)
        page_box.set_hexpand(True)

        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sidebar.add_css_class("config-sidebar")
        sidebar.add_css_class("installed-sidebar")
        sidebar.set_size_request(228, -1)

        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        titles.set_margin_top(18)
        titles.set_margin_bottom(10)
        titles.set_margin_start(16)
        titles.set_margin_end(12)
        titles.append(make_label("Installés", css=("title-1",)))
        self.summary_label = make_label("", css=("dim-label", "caption"), wrap=True)
        titles.append(self.summary_label)
        sidebar.append(titles)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(str(tr("Rechercher un élément installé…")))
        self.search_entry.set_margin_start(10)
        self.search_entry.set_margin_end(10)
        self.search_entry.set_margin_bottom(8)
        self.search_entry.connect("search-changed", self._on_search_changed)
        sidebar.append(self.search_entry)

        self.nav_list = Gtk.ListBox()
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.nav_list.add_css_class("config-nav")
        self.nav_list.connect("row-selected", self._on_nav_selected)
        sidebar.append(self.nav_list)
        page_box.append(sidebar)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
        clamp.set_margin_top(20)
        clamp.set_margin_bottom(28)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        clamp.set_child(self.list_box)
        scroller.set_child(clamp)
        page_box.append(scroller)

        self.data_dir_label = make_label(
            f"Dossier de données : {self.window.paths.data_dir}", css=("dim-label", "caption"), wrap=True, selectable=True
        )
        self.data_dir_label.set_margin_start(14)
        self.data_dir_label.set_margin_end(10)
        self.data_dir_label.set_margin_bottom(12)
        sidebar.append(self.data_dir_label)

        self.stack.add_named(page_box, "list")
        self.refresh()

    # -- recherche ----------------------------------------------------------
    def _on_search_changed(self, entry) -> None:
        text = entry.get_text().strip()
        if text == self._search_text:
            return
        self._search_text = text
        self._rebuild_content()

    # -- navigation ---------------------------------------------------------
    def _ordered_kinds(self, items: list[FoundItem]) -> list[str]:
        order = [c.key for c in CATEGORIES]
        present = {it.kind for it in items}
        return [k for k in order if k in present] + sorted(k for k in present if k not in order)

    def _make_nav_row(self, key: str, title: str, icon_name: str, count: int) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.kind = key  # type: ignore[attr-defined]
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_top(9)
        box.set_margin_bottom(9)
        box.set_margin_start(12)
        box.set_margin_end(10)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_valign(Gtk.Align.CENTER)
        box.append(icon)
        label = make_label(title, css=("nav-label",), ellipsize="end")
        label.set_hexpand(True)
        box.append(label)
        badge = make_label(str(count), css=("count-pill", "caption"))
        badge.set_valign(Gtk.Align.CENTER)
        box.append(badge)
        row.set_child(box)
        return row

    def _rebuild_nav(self) -> None:
        self._updating_nav = True
        try:
            while True:
                child = self.nav_list.get_first_child()
                if child is None:
                    break
                self.nav_list.remove(child)
            self._nav_rows.clear()
            kinds = self._ordered_kinds(self._items)
            if self._filter != "all" and self._filter not in kinds:
                self._filter = "all"
            entries: list[tuple[str, str, str, int]] = [
                ("all", str(tr("Tout")), "folder-symbolic", len(self._items))
            ]
            for kind in kinds:
                count = sum(1 for it in self._items if it.kind == kind)
                entries.append((kind, str(tr(KIND_LABELS.get(kind, kind))), KIND_ICONS.get(kind, "folder-symbolic"), count))
            for key, title, icon_name, count in entries:
                row = self._make_nav_row(key, title, icon_name, count)
                self.nav_list.append(row)
                self._nav_rows[key] = row
            target = self._nav_rows.get(self._filter) or self._nav_rows.get("all")
            if target is not None:
                self.nav_list.select_row(target)
        finally:
            self._updating_nav = False

    def _on_nav_selected(self, _listbox, row: Gtk.ListBoxRow | None) -> None:
        if self._updating_nav or row is None:
            return
        key = getattr(row, "kind", "all")
        if key == self._filter:
            return
        self._filter = key
        self._rebuild_content()

    # -- données ------------------------------------------------------------
    def refresh(self) -> None:
        self._items = scan_installed(self.window.paths, self.window.manifest)
        installed_ids = {it.entry_id for it in self._items if it.entry_id is not None}
        self._updates = {k: v for k, v in self._updates.items() if k in installed_ids}
        existing_paths = {it.path for it in self._items}
        self._selected_paths = {p for p in self._selected_paths if p in existing_paths}
        if not self._items:
            self.summary_label.set_text("")
            self.stack.set_visible_child_name("empty")
            return
        self.stack.set_visible_child_name("list")
        self._rebuild()

    def _matches_filter(self, item: FoundItem) -> bool:
        if self._filter != "all" and item.kind != self._filter:
            return False
        if self._search_text:
            needle = self._search_text.lower()
            haystack = " ".join(
                [item.name, item.path, KIND_LABELS.get(item.kind, item.kind), item.detail or ""]
            ).lower()
            if needle not in haystack:
                return False
        return True

    def _rebuild(self) -> None:
        items = self._items
        managed = sum(1 for it in items if it.managed)
        detected = len(items) - managed
        parts = [f"{len(items)} élément(s)"]
        if managed:
            parts.append(f"{managed} installé(s) par l'application")
        if detected:
            parts.append(f"{detected} détecté(s) sur le système")
        self.summary_label.set_text(" · ".join(parts))
        self._rebuild_nav()
        self._rebuild_content()

    def _rebuild_content(self) -> None:
        while True:
            child = self.list_box.get_first_child()
            if child is None:
                break
            self.list_box.remove(child)

        self.list_box.append(self._make_bulk_bar())
        visible = [it for it in self._items if self._matches_filter(it)]
        if not visible:
            if self._search_text:
                text = f"Aucun élément ne correspond à « {self._search_text} »."
            else:
                text = "Aucun élément pour cette catégorie." if self._filter != "all" else "Aucun élément."
            empty = make_label(text, css=("dim-label",), wrap=True)
            empty.set_margin_top(12)
            self.list_box.append(empty)
            return

        order = self._ordered_kinds(self._items)
        grouped: dict[str, list[FoundItem]] = {}
        for item in visible:
            grouped.setdefault(item.kind, []).append(item)
        for kind in order:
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

    def _make_bulk_bar(self) -> Gtk.Widget:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar.add_css_class("installed-toolbar")
        self.select_all_check = Gtk.CheckButton(label=str(tr("Tout sélectionner")))
        self.select_all_check.set_active(False)
        self.select_all_check.connect("toggled", self._on_select_all)
        bar.append(self.select_all_check)
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        bar.append(spacer)
        self.update_check_button = make_button("Vérifier les mises à jour", "software-update-available-symbolic", css=("pill",))
        self.update_check_button.set_tooltip_text(
            tr("Comparer les éléments installés avec gnome-look.org et extensions.gnome.org")
        )
        self.update_check_button.set_sensitive(not self._checking_updates)
        self.update_check_button.connect("clicked", self._check_updates)
        bar.append(self.update_check_button)
        self.bulk_remove_button = make_button("Supprimer la sélection", "user-trash-symbolic", css=("destructive-action", "pill"))
        self.bulk_remove_button.set_sensitive(bool(self._selected_paths))
        self.bulk_remove_button.connect("clicked", self._ask_remove_selected)
        bar.append(self.bulk_remove_button)
        self._update_bulk_label()
        return bar

    def _update_bulk_label(self) -> None:
        count = len(self._selected_paths)
        button = getattr(self, "bulk_remove_button", None)
        if button is not None:
            set_button_label(button, f"Supprimer la sélection ({count})" if count else "Supprimer la sélection")
            button.set_sensitive(count > 0)

    def _visible_selectable(self) -> list[FoundItem]:
        return [it for it in self._items if self._matches_filter(it)]

    def _on_select_all(self, check) -> None:
        visible = self._visible_selectable()
        if check.get_active():
            self._selected_paths.update(it.path for it in visible)
        else:
            for it in visible:
                self._selected_paths.discard(it.path)
        # Reconstruit la liste après le signal (évite de détruire la case en cours d'émission).
        GLib.idle_add(self._rebuild_content_deferred)

    def _rebuild_content_deferred(self) -> bool:
        self._rebuild_content()
        return False

    def _on_row_toggled(self, check, item: FoundItem) -> None:
        if check.get_active():
            self._selected_paths.add(item.path)
        else:
            self._selected_paths.discard(item.path)
        self._update_bulk_label()

    # -- mises à jour des éléments installés --------------------------------
    def _check_updates(self, *_args) -> None:
        if self._checking_updates:
            return
        if not any(it.managed for it in self._items):
            self.window.toast("Aucun élément installé par l'application à vérifier.")
            return
        self._checking_updates = True
        if hasattr(self, "update_check_button"):
            self.update_check_button.set_sensitive(False)
        self.window.journal.append("Vérification des mises à jour des éléments installés…")
        paths = self.window.paths
        manifest = self.window.manifest

        def work():
            return installer.check_item_updates(
                paths, manifest, ocs_client=self.window.client, ego_client=self.window.ego_client
            )

        def done(updates: list[installer.ItemUpdate]) -> None:
            self._checking_updates = False
            self._updates = {u.entry.id: u for u in updates}
            if updates:
                message = f"{len(updates)} mise(s) à jour disponible(s) pour vos éléments installés."
            else:
                message = "Tous les éléments installés sont à jour."
            self.window.journal.append(message)
            self.window.toast(message)
            self._rebuild()

        def error(exc: Exception) -> None:
            self._checking_updates = False
            message = str(exc) or "Vérification impossible."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            self._rebuild()

        run_async(work, done, error)

    def _update_item(self, update: installer.ItemUpdate, button: Gtk.Button) -> None:
        button.set_sensitive(False)
        name = update.entry.name
        self.window.journal.append(f"Mise à jour de « {name} » ({update.reason})…")
        paths = self.window.paths
        manifest = self.window.manifest

        def work():
            return installer.install_item(update.item, paths=paths, manifest=manifest, download=update.download)

        def done(entry) -> None:
            self._updates.pop(update.entry.id, None)
            self.window.journal.append(f"« {entry.name} » mis à jour ({entry.version or 'dernière version'}).")
            self.window.toast(f"« {entry.name} » mis à jour")
            self.window.on_item_changed()

        def error(exc: Exception) -> None:
            message = str(exc) or "Mise à jour impossible."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            button.set_sensitive(True)

        run_async(work, done, error)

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
        row.set_title(str(tr(item.name)))
        row.set_title_lines(2)
        kind_label = str(tr(KIND_LABELS.get(item.kind, item.kind)))
        update = self._updates.get(item.entry_id) if item.entry_id is not None else None
        if item.managed and item.installed_at:
            line1 = f"{kind_label} · {tr('Installé le')} {_format_date(item.installed_at)} · {item.file_count} {tr('fichier(s)')}"
        else:
            line1 = f"{kind_label} · {tr('Détecté sur le système')} · {item.file_count} {tr('fichier(s)')}"
        if update is not None:
            line1 = f"Mise à jour disponible ({update.reason}) · {line1}"
        row.set_subtitle(f"{line1}\n{item.path}")
        row.set_subtitle_lines(2)
        row.set_subtitle_selectable(True)
        row.set_tooltip_text(item.path)

        prefix = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        check = Gtk.CheckButton()
        check.set_active(item.path in self._selected_paths)
        check.set_valign(Gtk.Align.CENTER)
        check.set_tooltip_text(tr("Sélectionner pour une action groupée"))
        check.connect("toggled", self._on_row_toggled, item)
        prefix.append(check)
        icon_box = Gtk.CenterBox()
        icon_box.set_size_request(36, 36)
        icon_box.add_css_class("installed-icon")
        icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(item.kind, "folder-symbolic"))
        icon.set_pixel_size(18)
        icon_box.set_center_widget(icon)
        icon_box.set_valign(Gtk.Align.CENTER)
        prefix.append(icon_box)
        row.add_prefix(prefix)

        if update is not None:
            update_button = make_button("Mettre à jour", "folder-download-symbolic", css=("suggested-action", "pill"))
            update_button.set_valign(Gtk.Align.CENTER)
            update_button.set_tooltip_text(f"{update.reason} (version installée : {update.entry.version or 'inconnue'})")
            update_button.connect("clicked", lambda *_, u=update, b=update_button: self._update_item(u, b))
            row.add_suffix(update_button)

        badge = make_label(
            "Application" if item.managed else "Système",
            css=("badge-installed" if item.managed else "badge-system", "caption"),
        )
        badge.set_valign(Gtk.Align.CENTER)
        badge.set_tooltip_text(
            "Installé par Fedora Theme Studio" if item.managed else "Détecté sur le système"
        )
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
    def _ask_remove(self, item: FoundItem, button: Gtk.Button | None = None) -> None:
        if item.managed:
            body = "Les fichiers installés par Fedora Theme Studio seront supprimés de votre dossier personnel. L'archive conservée reste disponible."
        else:
            body = (
                f"Ce dossier a été détecté sur votre système (non installé par l'application) :\n{item.path}\n\n"
                "Il sera envoyé à la corbeille (suppression définitive si la corbeille refuse l'élément)."
            )
        dialog = Adw.AlertDialog(heading=f"Supprimer « {item.name} » ?", body=body)
        dialog.add_response("cancel", tr("Annuler"))
        dialog.add_response("remove", tr("Supprimer"))
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")

        def on_response(_dialog, response: str) -> None:
            if response == "remove":
                self._remove(item, button)

        dialog.connect("response", on_response)
        dialog.present(self.get_root())

    def _remove(self, item: FoundItem, button: Gtk.Button | None = None) -> None:
        if button is not None:
            button.set_sensitive(False)
        self.window.journal.append(f"Suppression de « {item.name} » ({item.path})…")
        paths = self.window.paths
        manifest = self.window.manifest

        def work():
            if item.managed and item.entry_id is not None:
                return installer.uninstall_entry(item.entry_id, paths=paths, manifest=manifest)
            remove_unmanaged(item.path, paths, trash=True)
            return None

        def done(result) -> None:
            self._selected_paths.discard(item.path)
            self.window.journal.append(f"« {item.name} » supprimé.")
            self.window.toast(f"« {item.name} » supprimé")
            self.window.on_item_changed()

        def error(exc: Exception) -> None:
            message = str(exc) or "Erreur pendant la suppression."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            if button is not None:
                button.set_sensitive(True)

        run_async(work, done, error)

    # -- suppression groupée ------------------------------------------------
    def _ask_remove_selected(self, *_args) -> None:
        selected = [it for it in self._items if it.path in self._selected_paths]
        if not selected:
            return
        dialog = Adw.AlertDialog(
            heading=str(tr("Supprimer {count} élément(s) ?")).format(count=len(selected)),
            body=(
                "Les éléments sélectionnés seront supprimés de vos dossiers GNOME. "
                "Les éléments détectés sur le système sont envoyés à la corbeille. "
                "Les archives conservées restent dans le dossier de l'application."
            ),
        )
        dialog.add_response("cancel", str(tr("Annuler")))
        dialog.add_response("remove", str(tr("Supprimer")))
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")

        def on_response(_dialog, response: str) -> None:
            if response == "remove":
                self._remove_selected(selected)

        dialog.connect("response", on_response)
        dialog.present(self.get_root())

    def _remove_selected(self, selected: list[FoundItem]) -> None:
        paths = self.window.paths
        manifest = self.window.manifest
        self.window.journal.append(f"Suppression de {len(selected)} élément(s)…")

        def work() -> tuple[int, list[str]]:
            removed = 0
            errors: list[str] = []
            for item in selected:
                try:
                    if item.managed and item.entry_id is not None:
                        installer.uninstall_entry(item.entry_id, paths=paths, manifest=manifest)
                    else:
                        remove_unmanaged(item.path, paths, trash=True)
                    removed += 1
                except Exception as exc:  # noqa: BLE001 - continue avec les autres
                    errors.append(f"{item.name} : {exc}")
            return removed, errors

        def done(result) -> None:
            removed, errors = result
            self._selected_paths.clear()
            for error in errors:
                self.window.journal.append(f"ERREUR : {error}")
            message = f"{removed} élément(s) supprimé(s)" + (f", {len(errors)} échec(s)" if errors else "")
            self.window.journal.append(message + ".")
            self.window.toast(message)
            self.window.on_item_changed()

        def error(exc: Exception) -> None:
            message = str(exc) or "Erreur pendant la suppression."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)

        run_async(work, done, error)
