"""Page « Configurer » : choisir et appliquer thèmes, icônes, curseurs, fonds et extensions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from .. import system_config  # noqa: E402
from ..config import KIND_ICONS  # noqa: E402
from ..scanner import FoundItem, default_items, scan_installed  # noqa: E402
from .widgets import make_button, make_label, run_async, set_button_label  # noqa: E402

INVALID_LIST_POSITION = getattr(Gtk, "INVALID_LIST_POSITION", 4294967295)


def item_value(item: FoundItem) -> str:
    """Valeur à envoyer à GNOME (nom de dossier, ou valeur par défaut comme « Adwaita »)."""
    if item.is_default or item.value:
        return item.value
    return Path(item.path).name


def _set_picture(picture: Gtk.Picture, path: str) -> bool:
    if not path or not Path(path).is_file():
        return False
    try:
        picture.set_filename(path)
        return True
    except GLib.Error:
        return False


class ChoiceSection(Gtk.Box):
    """Section pour choisir un thème (GTK, Shell, icônes, curseurs) et l'appliquer."""

    def __init__(self, page: "ConfigPage", kind: str, title: str, hint: str, icon_name: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.page = page
        self.kind = kind
        self._items: list[FoundItem] = []
        self._current_value = ""
        self._updating = False

        self.add_css_class("config-card")
        self.set_margin_top(2)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_valign(Gtk.Align.CENTER)
        header.append(icon)
        title_label = make_label(title, css=("heading",))
        title_label.set_valign(Gtk.Align.CENTER)
        header.append(title_label)
        self.current_label = make_label("Actuel : …", css=("dim-label", "caption"), ellipsize="end")
        self.current_label.set_hexpand(True)
        self.current_label.set_valign(Gtk.Align.CENTER)
        self.current_label.set_xalign(1.0)
        header.append(self.current_label)
        self.append(header)

        self.append(make_label(hint, css=("dim-label", "caption"), wrap=True))

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_hexpand(True)
        self.dropdown = Gtk.DropDown.new_from_strings(["Aucun élément trouvé"])
        self.dropdown.set_sensitive(False)
        self.dropdown.connect("notify::selected", self._on_selected)
        left.append(self.dropdown)
        action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.apply_button = make_button("Appliquer", "emblem-ok-symbolic", css=("suggested-action", "pill"))
        self.apply_button.set_sensitive(False)
        self.apply_button.connect("clicked", self._on_apply)
        action_row.append(self.apply_button)
        self.status_label = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.status_label.set_hexpand(True)
        self.status_label.set_valign(Gtk.Align.CENTER)
        action_row.append(self.status_label)
        left.append(action_row)
        controls.append(left)

        self.preview = Gtk.Picture()
        self.preview.set_content_fit(Gtk.ContentFit.COVER)
        self.preview.set_can_shrink(True)
        self.preview.set_size_request(190, 108)
        self.preview.add_css_class("preview-picture")
        self.preview.set_visible(False)
        controls.append(self.preview)
        self.append(controls)
        self._items_map: list[FoundItem] = []

    # -- données ------------------------------------------------------------
    def update(self, items: list[FoundItem], current: str) -> None:
        self._items = items
        self._current_value = current or ""
        self.current_label.set_text(f"Actuel : {current or 'inconnu'}")
        self._updating = True
        try:
            if not items:
                self._items_map = []
                self.dropdown.set_model(Gtk.StringList.new(["Aucun élément trouvé"]))
                self.dropdown.set_sensitive(False)
                self.dropdown.set_selected(0)
                self.apply_button.set_sensitive(False)
                self.preview.set_visible(False)
                return
            labels = [
                f"{item.name}  ({item.detail})" if item.is_default and item.detail else item.name
                for item in items
            ]
            self._items_map = items
            self.dropdown.set_model(Gtk.StringList.new(labels))
            self.dropdown.set_sensitive(True)
            self.apply_button.set_sensitive(True)
            target = 0
            for index, item in enumerate(items):
                if item_value(item) == current:
                    target = index
                    break
            else:
                for index, item in enumerate(items):
                    if item.name == current:
                        target = index
                        break
            self.dropdown.set_selected(target)
            self._update_preview(target)
        finally:
            self._updating = False

    def select_value(self, value: str) -> bool:
        for index, item in enumerate(self._items_map):
            if item_value(item) == value or item.name == value or item.path == value:
                self._updating = True
                try:
                    self.dropdown.set_selected(index)
                finally:
                    self._updating = False
                self._update_preview(index)
                return True
        # « Adwaita » doit aussi trouver « Adwaita (par défaut) ».
        for index, item in enumerate(self._items_map):
            if item.is_default and value.lower().startswith(item_value(item).lower()):
                self._updating = True
                try:
                    self.dropdown.set_selected(index)
                finally:
                    self._updating = False
                self._update_preview(index)
                return True
        return False

    def _update_preview(self, index: int) -> None:
        if 0 <= index < len(self._items_map):
            item = self._items_map[index]
            visible = not item.is_default and _set_picture(self.preview, item.preview)
            self.preview.set_visible(visible)
        else:
            self.preview.set_visible(False)

    def _selected_item(self) -> FoundItem | None:
        index = self.dropdown.get_selected()
        if index == INVALID_LIST_POSITION or index < 0 or index >= len(self._items_map):
            return None
        return self._items_map[index]

    def _on_selected(self, dropdown, _pspec) -> None:
        if self._updating:
            return
        index = dropdown.get_selected()
        if index != INVALID_LIST_POSITION and index >= 0:
            self._update_preview(index)

    def _on_apply(self, *_args) -> None:
        item = self._selected_item()
        if item is None:
            return
        value = item_value(item)
        self.apply_button.set_sensitive(False)
        set_button_label(self.apply_button, "Application…")
        self.status_label.set_text("")
        kind = self.kind
        self.page.window.journal.append(f"Application de « {item.name} » ({item.detail})…")

        def work():
            return system_config.apply_setting(kind, value)

        run_async(work, lambda result: self._on_applied(item, result), self._on_error)

    def _on_applied(self, item: FoundItem, result: system_config.CommandResult) -> None:
        self.apply_button.set_sensitive(True)
        set_button_label(self.apply_button, "Appliquer")
        if result.ok:
            self.status_label.set_text(result.message)
            self.page.window.toast(result.message or f"« {item.name} » appliqué")
            self.page.window.journal.append(f"« {item.name} » appliqué.")
            self.page.refresh_current()
        else:
            self._on_error(Exception(result.message or "Échec de l'application."))

    def _on_error(self, error: Exception) -> None:
        self.apply_button.set_sensitive(True)
        set_button_label(self.apply_button, "Appliquer")
        message = str(error) or "Échec de l'application."
        self.status_label.set_text(message)
        self.page.window.journal.append(f"ERREUR : {message}")
        self.page.window.toast(message)


class WallpaperSection(Gtk.Box):
    """Choix d'un fond d'écran avec vignettes."""

    MAX_WALLPAPERS = 60

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.page = page
        self.add_css_class("config-card")
        self._items: list[FoundItem] = []
        self._selected: FoundItem | None = None
        self._buttons: dict[str, Gtk.Button] = {}

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name("image-x-generic-symbolic")
        icon.set_valign(Gtk.Align.CENTER)
        header.append(icon)
        title = make_label("Fond d'écran", css=("heading",))
        title.set_valign(Gtk.Align.CENTER)
        header.append(title)
        self.current_label = make_label("Actuel : …", css=("dim-label", "caption"), ellipsize="end")
        self.current_label.set_hexpand(True)
        self.current_label.set_xalign(1.0)
        self.current_label.set_valign(Gtk.Align.CENTER)
        header.append(self.current_label)
        self.append(header)
        self.append(
            make_label(
                "Cliquez sur une image puis sur « Appliquer » pour définir le fond d'écran du bureau.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )

        self.flowbox = Gtk.FlowBox()
        self.flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flowbox.set_homogeneous(True)
        self.flowbox.set_max_children_per_line(4)
        self.flowbox.set_min_children_per_line(2)
        self.flowbox.set_row_spacing(8)
        self.flowbox.set_column_spacing(8)
        self.flowbox.set_valign(Gtk.Align.START)
        self.flowbox.set_margin_top(4)
        self.append(self.flowbox)

        self.empty_label = make_label("Aucun fond d'écran trouvé dans ~/.local/share/backgrounds.", css=("dim-label",), wrap=True)
        self.empty_label.set_visible(False)
        self.append(self.empty_label)

        action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.apply_button = make_button("Appliquer le fond d'écran", "emblem-ok-symbolic", css=("suggested-action", "pill"))
        self.apply_button.set_sensitive(False)
        self.apply_button.connect("clicked", self._on_apply)
        action_row.append(self.apply_button)
        self.selected_label = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.selected_label.set_hexpand(True)
        self.selected_label.set_valign(Gtk.Align.CENTER)
        action_row.append(self.selected_label)
        self.append(action_row)

    def update(self, items: list[FoundItem], current: str) -> None:
        self._items = items[: self.MAX_WALLPAPERS]
        self._buttons.clear()
        self._selected = None
        self._selected_uri = ""
        current_path = system_config.preview_uri(current) if current else ""
        self.current_label.set_text(f"Actuel : {Path(current_path).name if current_path else 'inconnu'}")
        while True:
            child = self.flowbox.get_first_child()
            if child is None:
                break
            self.flowbox.remove(child)
        self.empty_label.set_visible(not self._items)
        self.apply_button.set_sensitive(False)
        self.selected_label.set_text("")
        for item in self._items:
            button = Gtk.Button()
            button.add_css_class("flat")
            button.add_css_class("wallpaper-button")
            button.set_tooltip_text(item.name)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            picture = Gtk.Picture()
            picture.set_content_fit(Gtk.ContentFit.COVER)
            picture.set_size_request(170, 100)
            picture.set_hexpand(True)
            picture.add_css_class("preview-picture")
            _set_picture(picture, item.preview or item.path)
            box.append(picture)
            label = make_label(item.name, css=("caption",), ellipsize="end")
            box.append(label)
            button.set_child(box)
            button.connect("clicked", self._on_pick, item, button)
            self._buttons[item.path] = button
            self.flowbox.append(button)
            if current_path and Path(current_path).resolve() == Path(item.path).resolve():
                self._mark_selected(item, button)

    def _mark_selected(self, item: FoundItem, button: Gtk.Button) -> None:
        for other in self._buttons.values():
            other.remove_css_class("selected-wallpaper")
        button.add_css_class("selected-wallpaper")
        self._selected = item
        self._selected_uri = ""
        self.apply_button.set_sensitive(True)
        self.selected_label.set_text(item.name)

    def _on_pick(self, _button, item: FoundItem, button: Gtk.Button) -> None:
        self._mark_selected(item, button)

    def select_value(self, value: str) -> bool:
        for item in self._items:
            if item.path == value or item.name == value:
                button = self._buttons.get(item.path)
                if button is not None:
                    self._mark_selected(item, button)
                    return True
        return False

    def _on_apply(self, *_args) -> None:
        if self._selected is None:
            return
        item = self._selected
        self.apply_button.set_sensitive(False)
        self.page.window.journal.append(f"Application du fond d'écran « {item.name} »…")

        def work():
            return system_config.apply_setting("wallpapers", item.path)

        run_async(work, lambda result: self._on_applied(item, result), self._on_error)

    def _on_applied(self, item: FoundItem, result: system_config.CommandResult) -> None:
        self.apply_button.set_sensitive(True)
        if result.ok:
            self.selected_label.set_text(result.message)
            self.page.window.toast(result.message or "Fond d'écran appliqué")
            self.page.window.journal.append(f"Fond d'écran « {item.name} » appliqué.")
            self.page.refresh_current()
        else:
            self._on_error(Exception(result.message or "Échec de l'application."))

    def _on_error(self, error: Exception) -> None:
        self.apply_button.set_sensitive(True)
        message = str(error) or "Échec de l'application."
        self.page.window.journal.append(f"ERREUR : {message}")
        self.page.window.toast(message)


class ExtensionsSection(Gtk.Box):
    """Activation / désactivation des extensions GNOME Shell installées."""

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.page = page
        self.add_css_class("config-card")
        self._rows: dict[str, tuple[Gtk.Switch, FoundItem]] = {}
        self._updating = False

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name("application-x-addon-symbolic")
        icon.set_valign(Gtk.Align.CENTER)
        header.append(icon)
        title = make_label("Extensions GNOME", css=("heading",))
        title.set_valign(Gtk.Align.CENTER)
        header.append(title)
        self.count_label = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.count_label.set_hexpand(True)
        self.count_label.set_xalign(1.0)
        header.append(self.count_label)
        self.append(header)
        self.append(
            make_label(
                "Activez ou désactivez une extension. Une déconnexion peut être nécessaire pour qu'elle apparaisse.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_top(4)
        self.append(self.listbox)
        self.empty_label = make_label(
            "Aucune extension GNOME trouvée dans ~/.local/share/gnome-shell/extensions.",
            css=("dim-label",),
            wrap=True,
        )
        self.empty_label.set_visible(False)
        self.append(self.empty_label)

    def update(self, items: list[FoundItem], enabled: set[str]) -> None:
        self._updating = True
        try:
            while True:
                child = self.listbox.get_first_child()
                if child is None:
                    break
                self.listbox.remove(child)
            self._rows.clear()
            self.empty_label.set_visible(not items)
            self.count_label.set_text(f"{len(items)} extension(s)" if items else "")
            for item in items:
                row = Adw.ActionRow()
                row.set_title(item.name)
                row.set_subtitle(item.uuid)
                row.set_subtitle_selectable(True)
                prefix = Gtk.Image.new_from_icon_name("application-x-addon-symbolic")
                prefix.set_valign(Gtk.Align.CENTER)
                row.add_prefix(prefix)
                switch = Gtk.Switch()
                switch.set_valign(Gtk.Align.CENTER)
                switch.set_active(item.uuid in enabled)
                switch.set_tooltip_text(f"Activer / désactiver {item.name}")
                switch.connect("notify::active", self._on_switch, item)
                row.add_suffix(switch)
                self.listbox.append(row)
                self._rows[item.uuid] = (switch, item)
        finally:
            self._updating = False

    def select_value(self, value: str) -> bool:
        if value in self._rows:
            return True
        return any(item.name == value or item.uuid == value for _switch, item in self._rows.values())

    def _on_switch(self, switch: Gtk.Switch, _pspec, item: FoundItem) -> None:
        if self._updating:
            return
        enabled = switch.get_active()
        self.page.window.journal.append(f"{'Activation' if enabled else 'Désactivation'} de l'extension « {item.name} »…")

        def work():
            return system_config.set_extension_enabled(item.uuid, enabled)

        def done(result: system_config.CommandResult) -> None:
            if result.ok:
                self.page.window.toast(result.message or "Extension mise à jour")
                self.page.window.journal.append(result.message or f"Extension « {item.name} » mise à jour.")
                self.page.refresh_current()
            else:
                self._revert(switch, not enabled, result.message or "Action impossible.")

        def error(exc: Exception) -> None:
            self._revert(switch, not enabled, str(exc) or "Action impossible.")

        run_async(work, done, error)

    def _revert(self, switch: Gtk.Switch, active: bool, message: str) -> None:
        self._updating = True
        try:
            switch.set_active(active)
        finally:
            self._updating = False
        self.page.window.journal.append(f"ERREUR : {message}")
        self.page.window.toast(message)


class ConfigPage(Gtk.Box):
    """Page de configuration : sélectionner puis appliquer chaque élément à GNOME."""

    SECTIONS = (
        ("gtk", "Thème GTK", "Applique le thème GTK 3 et GTK 4 (Libadwaita) aux applications. Choisissez « Adwaita (par défaut) » pour revenir au thème d'origine.", "applications-graphics-symbolic"),
        ("shell", "Thème GNOME Shell", "Barre supérieure et aperçu des activités (extension « User Themes »). Choisissez « Défaut (sans thème Shell) » pour revenir au thème d'origine.", "preferences-desktop-theme-symbolic"),
        ("icons", "Icônes", "Jeu d'icônes du bureau et des applications.", "emblem-system-symbolic"),
        ("cursors", "Curseurs de souris", "Curseur X11 utilisé par GNOME.", "input-mouse-symbolic"),
    )

    def __init__(self, window: Any) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.paths = window.paths
        self.sections: dict[str, ChoiceSection] = {}
        self.wallpaper_section: WallpaperSection | None = None
        self.extensions_section: ExtensionsSection | None = None
        self._pending_items: list[FoundItem] = []
        self._pending_selection: tuple[str, Any] | None = None

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
        clamp.set_margin_top(16)
        clamp.set_margin_bottom(26)
        clamp.set_margin_start(14)
        clamp.set_margin_end(14)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        titles.set_hexpand(True)
        titles.append(make_label("Configurer le bureau", css=("title-2",)))
        titles.append(
            make_label(
                "Sélectionnez chaque élément puis cliquez sur Appliquer. Les thèmes déjà présents dans "
                "~/.local/share/themes, ~/.local/share/icons, ~/.local/share/backgrounds et "
                "~/.local/share/gnome-shell/extensions sont détectés automatiquement.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        head.append(titles)
        refresh_button = make_button("Actualiser", "view-refresh-symbolic", css=("pill",))
        refresh_button.set_valign(Gtk.Align.CENTER)
        refresh_button.connect("clicked", lambda *_: self.refresh())
        head.append(refresh_button)
        box.append(head)

        for kind, title, hint, icon_name in self.SECTIONS:
            section = ChoiceSection(self, kind, title, hint, icon_name)
            self.sections[kind] = section
            box.append(section)

        self.wallpaper_section = WallpaperSection(self)
        box.append(self.wallpaper_section)
        self.extensions_section = ExtensionsSection(self)
        box.append(self.extensions_section)

        clamp.set_child(box)
        scroller.set_child(clamp)
        self.append(scroller)

    # -- données ------------------------------------------------------------
    def refresh(self) -> None:
        self._pending_items = scan_installed(self.paths, self.window.manifest)
        self.refresh_current()

    def refresh_current(self) -> None:
        run_async(system_config.read_current, self._apply_current, self._on_current_error)

    def _apply_current(self, current: system_config.CurrentSettings) -> None:
        items = self._pending_items or scan_installed(self.paths, self.window.manifest)
        values = {
            "gtk": current.gtk,
            "shell": current.shell,
            "icons": current.icons,
            "cursors": current.cursors,
        }
        defaults = default_items()
        for kind, section in self.sections.items():
            kind_items = defaults.get(kind, []) + [it for it in items if it.kind == kind]
            section.update(kind_items, values.get(kind, ""))
        if self.wallpaper_section is not None:
            self.wallpaper_section.update([it for it in items if it.kind == "wallpapers"], current.wallpaper)
        if self.extensions_section is not None:
            self.extensions_section.update([it for it in items if it.kind == "extensions"], current.enabled_extensions)
        if self._pending_selection is not None:
            kind, target = self._pending_selection
            self._pending_selection = None
            self._apply_pending_selection(kind, target)

    def request_select(self, kind: str, target: Any) -> None:
        self._pending_selection = (kind, target)

    def _apply_pending_selection(self, kind: str, target: Any) -> None:
        if isinstance(target, FoundItem):
            if kind in ("gtk", "shell", "icons", "cursors"):
                value = Path(target.path).name
            elif kind == "wallpapers":
                value = target.path
            else:
                value = target.uuid
        else:
            value = str(target)
        if kind in self.sections:
            section = self.sections[kind]
            if section.select_value(value):
                return
            for index, item in enumerate(section._items_map):
                if str(value).lower() in item.name.lower():
                    section.select_value(item.name)
                    break
        elif kind == "wallpapers" and self.wallpaper_section is not None:
            self.wallpaper_section.select_value(value)
        elif kind == "extensions" and self.extensions_section is not None:
            self.extensions_section.select_value(value)

    def _on_current_error(self, _error: Exception) -> None:
        # gsettings indisponible : on affiche quand même la liste des éléments détectés.
        self._apply_current(system_config.CurrentSettings())

    def select_value(self, kind: str, value: str) -> bool:
        if kind in self.sections:
            return self.sections[kind].select_value(value)
        if kind == "wallpapers" and self.wallpaper_section is not None:
            return self.wallpaper_section.select_value(value)
        if kind == "extensions" and self.extensions_section is not None:
            return self.extensions_section.select_value(value)
        return False
