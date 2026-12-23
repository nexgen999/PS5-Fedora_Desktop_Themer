"""Page « Configurer » : barre latérale par catégorie, liste défilante et aperçu."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import diagnostics, presets, system_config  # noqa: E402
from ..i18n import LANGUAGES, get_language, set_language  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..config import KIND_ICONS  # noqa: E402
from ..scanner import FoundItem, default_items, scan_installed, scan_wallpapers  # noqa: E402
from .widgets import make_button, make_label, run_async, set_button_label  # noqa: E402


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


def _make_preview_frame(picture: Gtk.Picture, height: int = 190) -> Gtk.ScrolledWindow:
    """Cadre à hauteur fixe qui coupe l'image d'aperçu (évite qu'elle prenne tout l'écran)."""
    picture.set_content_fit(Gtk.ContentFit.COVER)
    picture.set_can_shrink(True)
    picture.set_hexpand(True)
    picture.set_vexpand(True)
    picture.add_css_class("preview-picture")
    frame = Gtk.ScrolledWindow()
    frame.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
    frame.set_size_request(-1, height)
    frame.set_hexpand(True)
    frame.set_vexpand(False)
    frame.add_css_class("preview-frame")
    frame.set_child(picture)
    return frame


def _make_thumb(item: FoundItem, size: int = 46) -> Gtk.Widget:
    """Petite vignette (image du thème) ou icône de catégorie."""
    if not item.is_default and item.preview and Path(item.preview).is_file():
        picture = Gtk.Picture.new_for_filename(item.preview)
        picture.set_content_fit(Gtk.ContentFit.COVER)
        picture.set_size_request(size, size)
        picture.add_css_class("item-thumb")
        picture.set_valign(Gtk.Align.CENTER)
        return picture
    image = Gtk.Image.new_from_icon_name(KIND_ICONS.get(item.kind, "folder-symbolic"))
    image.set_pixel_size(28)
    image.set_valign(Gtk.Align.CENTER)
    wrapper = Gtk.CenterBox()
    wrapper.set_size_request(size, size)
    wrapper.add_css_class("item-thumb-icon")
    wrapper.set_center_widget(image)
    wrapper.set_valign(Gtk.Align.CENTER)
    return wrapper


class _BasePane(Gtk.Box):
    """En-tête commun : titre, réglage actuel, bouton Appliquer."""

    def __init__(self, page: "ConfigPage", kind: str, title: str, hint: str, icon_name: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.page = page
        self.kind = kind
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        self.set_margin_start(20)
        self.set_margin_end(20)
        self.add_css_class("config-pane")

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head.add_css_class("config-header")
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(24)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("config-pane-icon")
        head.append(icon)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_hexpand(True)
        titles.append(make_label(title, css=("title-2",)))
        titles.append(make_label(hint, css=("dim-label", "caption"), wrap=True))
        head.append(titles)
        self.current_label = make_label("Actuel : …", css=("current-pill",))
        self.current_label.set_valign(Gtk.Align.START)
        self.current_label.set_wrap(False)
        self.current_label.set_tooltip_text(tr("Réglage actuel de GNOME"))
        head.append(self.current_label)
        self.append(head)

    def set_current(self, text: str) -> None:
        self.current_label.set_text(f"Actuel : {text or 'inconnu'}")

    def _action_row(self, apply_label: str = "Appliquer") -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.add_css_class("config-footer")
        self.apply_button = make_button(apply_label, "emblem-ok-symbolic", css=("suggested-action", "pill"))
        self.apply_button.set_sensitive(False)
        row.append(self.apply_button)
        self.status_label = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.status_label.set_hexpand(True)
        self.status_label.set_valign(Gtk.Align.CENTER)
        row.append(self.status_label)
        return row


class ChoicePane(_BasePane):
    """Catégorie à choix unique (thème GTK, Shell, icônes, curseurs) avec aperçu en dessous."""

    def __init__(self, page: "ConfigPage", kind: str, title: str, hint: str, icon_name: str) -> None:
        super().__init__(page, kind, title, hint, icon_name)
        self._items: list[FoundItem] = []
        self._rows: list[Gtk.ListBoxRow] = []
        self._updating = False
        self._selected: FoundItem | None = None

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(str(tr("Rechercher dans cette catégorie…")))
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.append(self.search_entry)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        scroller.set_child(self.listbox)
        scroller.add_css_class("config-list-scroll")
        self.append(scroller)

        self.empty_label = make_label("Aucun élément trouvé.", css=("dim-label",), wrap=True)
        self.empty_label.set_visible(False)
        self.append(self.empty_label)

        self.append(self._action_row())
        self.apply_button.connect("clicked", self._on_apply)

    def set_data(self, items: list[FoundItem], current: str) -> None:
        self._items = items
        self.set_current(current)
        self._updating = True
        try:
            while True:
                child = self.listbox.get_first_child()
                if child is None:
                    break
                self.listbox.remove(child)
            self._rows.clear()
            self.empty_label.set_visible(not items)
            for item in items:
                row = Gtk.ListBoxRow()
                row.item = item  # type: ignore[attr-defined]
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                box.set_margin_top(10)
                box.set_margin_bottom(10)
                box.set_margin_start(12)
                box.set_margin_end(12)
                box.add_css_class("config-row")
                box.append(_make_thumb(item, 42))
                texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
                texts.set_hexpand(True)
                texts.set_valign(Gtk.Align.CENTER)
                texts.append(make_label(item.name, css=("config-row-title",), ellipsize="end"))
                subtitle = item.detail or ("Installé" if item.managed else "Détecté sur le système")
                if not item.is_default and item.path:
                    subtitle = f"{subtitle} · {Path(item.path).name}"
                texts.append(make_label(subtitle, css=("dim-label", "caption"), ellipsize="end"))
                box.append(texts)
                if not item.is_default and item_value(item) == current:
                    badge = make_label("Actuel", css=("badge-current", "caption"))
                    badge.set_valign(Gtk.Align.CENTER)
                    box.append(badge)
                row.set_child(box)
                row.search_text = f"{item.name} {subtitle}".lower()  # type: ignore[attr-defined]
                self.listbox.append(row)
                self._rows.append(row)
            self._apply_search()
            target_row: Gtk.ListBoxRow | None = None
            for row in self._rows:
                item = row.item  # type: ignore[attr-defined]
                if item_value(item) == current or item.name == current:
                    target_row = row
                    break
            if target_row is None and self._rows:
                target_row = self._rows[0]
            if target_row is not None:
                self.listbox.select_row(target_row)
                self._selected = target_row.item  # type: ignore[attr-defined]
                self.apply_button.set_sensitive(True)
            else:
                self._selected = None
                self.apply_button.set_sensitive(False)
        finally:
            self._updating = False

    def _on_search_changed(self, entry) -> None:
        self._apply_search(entry.get_text())

    def _apply_search(self, text: str | None = None) -> None:
        needle = (text if text is not None else self.search_entry.get_text()).strip().lower()
        for row in self._rows:
            haystack = getattr(row, "search_text", "")
            row.set_visible(not needle or needle in haystack)

    def select_value(self, value: str) -> bool:
        for row in self._rows:
            item = row.item  # type: ignore[attr-defined]
            if item_value(item) == value or item.name == value or item.path == value:
                row.set_visible(True)
                self.listbox.select_row(row)
                return True
        for row in self._rows:
            item = row.item  # type: ignore[attr-defined]
            if item.is_default and value.lower().startswith(item_value(item).lower()):
                self.listbox.select_row(row)
                return True
        return False

    def _on_row_selected(self, _listbox, row: Gtk.ListBoxRow | None) -> None:
        if self._updating:
            return
        item = getattr(row, "item", None) if row is not None else None
        self._selected = item
        self.apply_button.set_sensitive(item is not None)
        self.status_label.set_text("")

    def _on_apply(self, *_args) -> None:
        item = self._selected
        if item is None:
            return
        value = item_value(item)
        self.apply_button.set_sensitive(False)
        set_button_label(self.apply_button, "Application…")
        self.status_label.set_text("")
        kind = self.kind
        self.page.window.journal.append(f"Application de « {item.name} » ({item.detail})…")

        def work():
            self.page.window.snapshot_auto(f"application de « {item.name} »")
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


class WallpaperPane(_BasePane):
    """Fonds d'écran : sources (Mes fonds, Mes images, Système), vignettes, aperçu et adaptation à l'écran."""

    SOURCES = (("local", "Mes fonds"), ("pictures", "Mes images"), ("system", "Système"))

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(
            page,
            "wallpapers",
            "Fond d'écran",
            "Choisissez une source, cliquez sur une image, réglez l'adaptation à l'écran puis cliquez sur « Appliquer le fond d'écran ».",
            "image-x-generic-symbolic",
        )
        self._sources: dict[str, list[FoundItem]] = {"local": [], "pictures": [], "system": []}
        self._source = "local"
        self._items: list[FoundItem] = []
        self._selected: FoundItem | None = None
        self._buttons: dict[str, Gtk.Button] = {}
        self._updating_sources = False
        self._current_path = ""

        # Choix de la source
        self.source_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.source_box.add_css_class("category-filters")
        self.source_box.set_halign(Gtk.Align.START)
        self._source_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, label in self.SOURCES:
            button = Gtk.ToggleButton(label=label)
            button.add_css_class("category-chip")
            button.connect("toggled", self._on_source_toggled, key)
            self.source_box.append(button)
            self._source_buttons[key] = button
        self.append(self.source_box)

        self.flowbox = Gtk.FlowBox()
        self.flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flowbox.set_homogeneous(True)
        self.flowbox.set_max_children_per_line(4)
        self.flowbox.set_min_children_per_line(2)
        self.flowbox.set_row_spacing(8)
        self.flowbox.set_column_spacing(8)
        self.flowbox.set_valign(Gtk.Align.START)
        self.flowbox.set_halign(Gtk.Align.FILL)
        self.flowbox.set_margin_top(2)
        self.flowbox.set_margin_bottom(2)
        self.flowbox.set_margin_start(2)
        self.flowbox.set_margin_end(2)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        scroller.set_child(self.flowbox)
        scroller.add_css_class("config-list-scroll")
        self.append(scroller)

        self.empty_label = make_label("Aucun fond d'écran dans cette source.", css=("dim-label",), wrap=True)
        self.empty_label.set_visible(False)
        self.append(self.empty_label)

        self.preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.preview_card.add_css_class("preview-card")
        self.preview_picture = Gtk.Picture()
        self.preview_frame = _make_preview_frame(self.preview_picture, 170)
        self.preview_frame.set_visible(False)
        self.preview_placeholder = make_label(
            "Cliquez sur une vignette pour voir l'aperçu.", css=("dim-label", "caption"), justify="center", xalign=0.5
        )
        self.preview_placeholder.set_size_request(-1, 170)
        self.preview_placeholder.set_valign(Gtk.Align.CENTER)
        self.preview_placeholder.set_vexpand(False)
        self.preview_card.append(self.preview_frame)
        self.preview_card.append(self.preview_placeholder)
        self.preview_caption = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.preview_card.append(self.preview_caption)
        self.append(self.preview_card)

        # Adaptation de l'image à l'écran (gsettings picture-options)
        options_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        options_row.add_css_class("wallpaper-options")
        options_row.append(make_label("Adapter l'image à l'écran", css=("heading",)))
        self.options_keys = [key for key, _label in system_config.WALLPAPER_OPTIONS]
        _option_labels = [label for _key, label in system_config.WALLPAPER_OPTIONS]
        self.options_dropdown = Gtk.DropDown.new_from_strings(_option_labels)
        self.options_dropdown.set_hexpand(True)
        self.options_dropdown.set_halign(Gtk.Align.END)
        self.options_dropdown.set_valign(Gtk.Align.CENTER)
        self.options_dropdown.set_tooltip_text(tr("Mode d'affichage du fond d'écran (zoom, étiré, centré…)"))
        options_row.append(self.options_dropdown)
        self.append(options_row)

        self.append(self._action_row("Appliquer le fond d'écran"))
        self.apply_button.connect("clicked", self._on_apply)

    # -- sources ------------------------------------------------------------
    def _on_source_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if self._updating_sources:
            return
        if not button.get_active():
            if self._source == key:
                button.set_active(True)
            return
        if self._source == key:
            return
        self._source = key
        self._updating_sources = True
        try:
            for other_key, other in self._source_buttons.items():
                if other_key != key and other.get_active():
                    other.set_active(False)
        finally:
            self._updating_sources = False
        self._show_source()

    def _update_source_labels(self) -> None:
        for key, base_label in self.SOURCES:
            button = self._source_buttons.get(key)
            if button is not None:
                button.set_label(f"{base_label} ({len(self._sources.get(key, []))})")

    def _show_source(self) -> None:
        self._updating_sources = True
        try:
            for key, button in self._source_buttons.items():
                button.set_active(key == self._source)
        finally:
            self._updating_sources = False
        self._items = list(self._sources.get(self._source, []))
        self._buttons.clear()
        self._selected = None
        while True:
            child = self.flowbox.get_first_child()
            if child is None:
                break
            self.flowbox.remove(child)
        self.empty_label.set_visible(not self._items)
        self.apply_button.set_sensitive(False)
        self.status_label.set_text("")
        self._update_preview(None)
        for item in self._items:
            button = Gtk.Button()
            button.add_css_class("flat")
            button.add_css_class("wallpaper-button")
            button.set_tooltip_text(f"{item.name} · {item.detail}")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            picture = Gtk.Picture()
            picture.set_content_fit(Gtk.ContentFit.COVER)
            picture.set_size_request(150, 88)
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
            if self._current_path and Path(self._current_path).resolve() == Path(item.path).resolve():
                self._mark_selected(item, button)

    # -- données ------------------------------------------------------------
    def set_data(self, sources: dict[str, list[FoundItem]], current: str, options: str = "") -> None:
        self._sources = {key: list(sources.get(key, [])) for key, _label in self.SOURCES}
        self._current_path = system_config.preview_uri(current) if current else ""
        self.set_current(
            f"{Path(self._current_path).name} ({options})" if self._current_path and options else (Path(self._current_path).name if self._current_path else "inconnu")
        )
        if options in self.options_keys:
            self.options_dropdown.set_selected(self.options_keys.index(options))
        self._update_source_labels()
        # Si le fond actuel est dans une autre source, l'afficher directement
        if self._current_path:
            for key, _label in self.SOURCES:
                if any(Path(it.path).resolve() == Path(self._current_path).resolve() for it in self._sources.get(key, [])):
                    self._source = key
                    break
        self._show_source()

    def _mark_selected(self, item: FoundItem, button: Gtk.Button) -> None:
        for other in self._buttons.values():
            other.remove_css_class("selected-wallpaper")
        button.add_css_class("selected-wallpaper")
        self._selected = item
        self.apply_button.set_sensitive(True)
        self._update_preview(item)

    def _update_preview(self, item: FoundItem | None) -> None:
        if item is None:
            self.preview_frame.set_visible(False)
            self.preview_placeholder.set_visible(True)
            self.preview_placeholder.set_text("Cliquez sur une vignette pour voir l'aperçu.")
            self.preview_caption.set_text("")
            return
        has_picture = _set_picture(self.preview_picture, item.preview or item.path)
        self.preview_frame.set_visible(has_picture)
        self.preview_placeholder.set_visible(not has_picture)
        self.preview_caption.set_text(f"{item.name} · {item.detail}" if item.detail else item.name)

    def _on_pick(self, _button, item: FoundItem, button: Gtk.Button) -> None:
        self.status_label.set_text("")
        self._mark_selected(item, button)

    def select_value(self, value: str) -> bool:
        for key, _label in self.SOURCES:
            for item in self._sources.get(key, []):
                if item.path == value or item.name == value:
                    if key != self._source:
                        self._source = key
                        self._show_source()
                    button = self._buttons.get(item.path)
                    if button is not None:
                        self._mark_selected(item, button)
                        return True
        return False

    def _selected_options(self) -> str:
        index = self.options_dropdown.get_selected()
        if 0 <= index < len(self.options_keys):
            return self.options_keys[index]
        return "zoom"

    def _on_apply(self, *_args) -> None:
        if self._selected is None:
            return
        item = self._selected
        options = self._selected_options()
        self.apply_button.set_sensitive(False)
        self.page.window.journal.append(f"Application du fond d'écran « {item.name} » ({options})…")

        def work():
            self.page.window.snapshot_auto(f"changement de fond d'écran ({item.name})")
            return system_config.apply_wallpaper(item.path, options=options)

        run_async(work, lambda result: self._on_applied(item, result), self._on_error)

    def _on_applied(self, item: FoundItem, result: system_config.CommandResult) -> None:
        self.apply_button.set_sensitive(True)
        if result.ok:
            self.status_label.set_text(result.message)
            self.page.window.toast(result.message or "Fond d'écran appliqué")
            self.page.window.journal.append(f"Fond d'écran « {item.name} » appliqué.")
            self.page.refresh_current()
        else:
            self._on_error(Exception(result.message or "Échec de l'application."))

    def _on_error(self, error: Exception) -> None:
        self.apply_button.set_sensitive(True)
        message = str(error) or "Échec de l'application."
        self.status_label.set_text(message)
        self.page.window.journal.append(f"ERREUR : {message}")
        self.page.window.toast(message)


class ExtensionsPane(_BasePane):
    """Activation / désactivation des extensions GNOME Shell."""

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(
            page,
            "extensions",
            "Extensions GNOME",
            "Activez ou désactivez une extension. Une déconnexion peut être nécessaire pour qu'elle apparaisse.",
            "application-x-addon-symbolic",
        )
        self._rows: dict[str, tuple[Gtk.Switch, FoundItem]] = {}
        self._updating = False

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        scroller.set_child(self.listbox)
        scroller.add_css_class("config-list-scroll")
        self.append(scroller)

        self.empty_label = make_label(
            "Aucune extension GNOME trouvée dans ~/.local/share/gnome-shell/extensions.",
            css=("dim-label",),
            wrap=True,
        )
        self.empty_label.set_visible(False)
        self.append(self.empty_label)

    def set_data(self, items: list[FoundItem], enabled: set[str]) -> None:
        self.set_current(f"{len(enabled)} activée(s)")
        self._updating = True
        try:
            while True:
                child = self.listbox.get_first_child()
                if child is None:
                    break
                self.listbox.remove(child)
            self._rows.clear()
            self.empty_label.set_visible(not items)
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
            self.page.window.snapshot_auto(f"{'activation' if enabled else 'désactivation'} de l'extension {item.name}")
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




class SettingsPane(Gtk.Box):
    """Paramètres de l'application : mode des fiches, boutons de la barre de titre, polices GNOME."""

    FONT_LABELS = (
        ("interface", "Police de l'interface"),
        ("document", "Police des documents"),
        ("monospace", "Police à chasse fixe (terminal)"),
        ("titlebar", "Police des barres de titre"),
    )

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.page = page
        self._updating = False
        self._font_buttons: dict[str, Gtk.Button] = {}
        self._font_rows: dict[str, Adw.ActionRow] = {}
        self._font_values: dict[str, str] = {}

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_top(18)
        content.set_margin_bottom(22)
        content.set_margin_start(20)
        content.set_margin_end(20)

        # Titre
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name("preferences-other-symbolic")
        icon.set_pixel_size(24)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("config-pane-icon")
        head.append(icon)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_hexpand(True)
        titles.append(make_label("Paramètres de l'application", css=("title-2",)))
        titles.append(
            make_label(
                "Choisissez comment ouvrir les fiches, les boutons de la barre de titre et les polices d'écriture de GNOME.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        head.append(titles)
        content.append(head)

        # 0. Langue de l'application
        content.append(make_label(tr("Langue"), css=("heading",)))
        language_list = Gtk.ListBox()
        language_list.set_selection_mode(Gtk.SelectionMode.NONE)
        language_list.add_css_class("boxed-list")
        self.language_row = Adw.ComboRow()
        self.language_row.set_title(str(tr("Langue de l'application")))
        self.language_row.set_subtitle(str(tr("Langue de l'interface. L'application redémarre pour appliquer le changement.")))
        self.language_row.set_model(Gtk.StringList.new([label for _code, label in LANGUAGES]))
        self.language_row.connect("notify::selected", self._on_language_changed)
        language_list.append(self.language_row)
        content.append(language_list)

        # 1. Affichage des fiches
        content.append(make_label("Affichage des fiches", css=("heading",)))
        display_list = Gtk.ListBox()
        display_list.set_selection_mode(Gtk.SelectionMode.NONE)
        display_list.add_css_class("boxed-list")
        self.view_row = Adw.ComboRow()
        self.view_row.set_title(tr("Ouvrir les fiches d'éléments en"))
        self.view_row.set_subtitle(tr("Plein écran dans la fenêtre (avec bouton Retour) ou popup"))
        self.view_row.set_model(Gtk.StringList.new([str(tr("Dans la fenêtre")), str(tr("Popup"))]))
        self.view_row.connect("notify::selected", self._on_view_mode_changed)
        display_list.append(self.view_row)
        content.append(display_list)

        # 2. Barre de titre
        content.append(make_label("Barre de titre", css=("heading",)))
        titlebar_list = Gtk.ListBox()
        titlebar_list.set_selection_mode(Gtk.SelectionMode.NONE)
        titlebar_list.add_css_class("boxed-list")
        self.minimize_row = Adw.SwitchRow()
        self.minimize_row.set_title(tr("Afficher le bouton Réduire"))
        self.minimize_row.connect("notify::active", self._on_titlebar_changed)
        titlebar_list.append(self.minimize_row)
        self.maximize_row = Adw.SwitchRow()
        self.maximize_row.set_title(tr("Afficher le bouton Maximiser"))
        self.maximize_row.connect("notify::active", self._on_titlebar_changed)
        titlebar_list.append(self.maximize_row)
        self.left_row = Adw.SwitchRow()
        self.left_row.set_title(tr("Placer les boutons à gauche"))
        self.left_row.set_subtitle(tr("Désactivé : les boutons sont à droite"))
        self.left_row.connect("notify::active", self._on_titlebar_changed)
        titlebar_list.append(self.left_row)
        content.append(titlebar_list)
        self._sync_app_rows()

        # 3. Polices d'écriture
        content.append(make_label("Polices d'écriture", css=("heading",)))
        content.append(
            make_label(
                "Famille et taille appliquées à GNOME avec gsettings. « Appliquer les polices » enregistre les quatre polices.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        fonts_list = Gtk.ListBox()
        fonts_list.set_selection_mode(Gtk.SelectionMode.NONE)
        fonts_list.add_css_class("boxed-list")
        for kind, label in self.FONT_LABELS:
            row = Adw.ActionRow()
            row.set_title(str(tr(label)))
            row.set_title_lines(1)
            button = make_button("Choisir…", "font-x-generic-symbolic", css=("flat",))
            button.set_valign(Gtk.Align.CENTER)
            button.set_tooltip_text(f"Choisir la police et la taille : {label}")
            button.connect("clicked", lambda _b, k=kind: self._choose_font(k))
            row.add_suffix(button)
            row.set_activatable_widget(button)
            fonts_list.append(row)
            self._font_buttons[kind] = button
            self._font_rows[kind] = row
            self._font_values[kind] = ""
        content.append(fonts_list)

        fonts_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.fonts_apply_button = make_button("Appliquer les polices", "emblem-ok-symbolic", css=("suggested-action", "pill"))
        self.fonts_apply_button.connect("clicked", self._on_fonts_apply)
        fonts_actions.append(self.fonts_apply_button)
        self.fonts_reset_button = make_button("Polices par défaut", "view-refresh-symbolic", css=("pill",))
        self.fonts_reset_button.connect("clicked", self._on_fonts_reset)
        fonts_actions.append(self.fonts_reset_button)
        self.fonts_status = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.fonts_status.set_hexpand(True)
        self.fonts_status.set_valign(Gtk.Align.CENTER)
        fonts_actions.append(self.fonts_status)
        content.append(fonts_actions)

        # 3b. Téléchargements, archives et point de restauration
        content.append(make_label("Téléchargements, archives et restauration", css=("heading",)))
        dl_list = Gtk.ListBox()
        dl_list.set_selection_mode(Gtk.SelectionMode.NONE)
        dl_list.add_css_class("boxed-list")
        self.auto_snapshot_row = Adw.SwitchRow()
        self.auto_snapshot_row.set_title(str(tr("Créer un point de restauration automatique")))
        self.auto_snapshot_row.set_subtitle(
            str(tr("Enregistre l'état du bureau avant chaque modification pour pouvoir revenir en arrière en un clic."))
        )
        self.auto_snapshot_row.connect("notify::active", self._on_auto_snapshot_changed)
        dl_list.append(self.auto_snapshot_row)
        self.auto_install_setting_row = Adw.SwitchRow()
        self.auto_install_setting_row.set_title(str(tr("Installer automatiquement après téléchargement")))
        self.auto_install_setting_row.set_subtitle(
            str(tr("Les éléments de la file sont installés dès que leur téléchargement est terminé."))
        )
        self.auto_install_setting_row.connect("notify::active", self._on_auto_install_changed)
        dl_list.append(self.auto_install_setting_row)
        local_row = Adw.ActionRow()
        local_row.set_title(str(tr("Installer un fichier local")))
        local_row.set_subtitle(str(tr("Installez un thème, des icônes, un curseur, un fond d'écran ou une extension depuis une archive (.zip, .tar, .tar.zst…).")))
        local_row.set_subtitle_lines(2)
        local_button = make_button("Choisir un fichier…", "document-open-symbolic", css=("pill",))
        local_button.set_valign(Gtk.Align.CENTER)
        local_button.connect("clicked", lambda *_: self.page.window.install_local_file_dialog())
        local_row.add_suffix(local_button)
        dl_list.append(local_row)
        content.append(dl_list)

        # 4. Désinstallation
        content.append(make_label(tr("Désinstallation"), css=("heading",)))
        content.append(
            make_label(
                str(
                    tr(
                        "Retire l'application, son lanceur, son icône et son cache. "
                        "Vos thèmes, icônes, curseurs, fonds d'écran et extensions installés sont conservés."
                    )
                ),
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        uninstall_list = Gtk.ListBox()
        uninstall_list.set_selection_mode(Gtk.SelectionMode.NONE)
        uninstall_list.add_css_class("boxed-list")
        uninstall_row = Adw.ActionRow()
        uninstall_row.set_title(str(tr("Désinstaller Fedora Theme Studio")))
        uninstall_row.set_subtitle(str(tr("Vous pouvez aussi supprimer les presets et réglages de l'application.")))
        self.uninstall_button = make_button(
            str(tr("Désinstaller…")), "user-trash-symbolic", css=("destructive-action", "pill")
        )
        self.uninstall_button.set_valign(Gtk.Align.CENTER)
        self.uninstall_button.connect("clicked", lambda *_: self.page.window.confirm_uninstall_application())
        uninstall_row.add_suffix(self.uninstall_button)
        uninstall_list.append(uninstall_row)
        content.append(uninstall_list)

        scroller.set_child(content)
        self.append(scroller)
        self.set_data({})

    # -- application rows ---------------------------------------------------
    def _sync_app_rows(self) -> None:
        config = self.page.window.config
        self._updating = True
        try:
            self.language_row.set_selected(1 if config.language == "en" else 0)
            self.view_row.set_selected(1 if config.detail_view == "popup" else 0)
            self.minimize_row.set_active(bool(config.titlebar_minimize))
            self.maximize_row.set_active(bool(config.titlebar_maximize))
            self.left_row.set_active(bool(config.titlebar_buttons_left))
            if hasattr(self, "auto_snapshot_row"):
                self.auto_snapshot_row.set_active(bool(getattr(config, "auto_snapshot", True)))
                self.auto_install_setting_row.set_active(bool(getattr(config, "auto_install_downloads", False)))
        finally:
            self._updating = False

    def _on_auto_snapshot_changed(self, row, _pspec) -> None:
        if self._updating:
            return
        self.page.window.config.auto_snapshot = bool(row.get_active())
        self.page.window.save_config()
        state = "activés" if row.get_active() else "désactivés"
        self.page.window.journal.append(f"Points de restauration automatiques : {state}.")
        self.page.window.toast(f"Points de restauration {state}")

    def _on_auto_install_changed(self, row, _pspec) -> None:
        if self._updating:
            return
        self.page.window.config.auto_install_downloads = bool(row.get_active())
        self.page.window.save_config()
        if hasattr(self.page.window, "downloads_page"):
            self.page.window.downloads_page._sync_options()
        state = "activée" if row.get_active() else "désactivée"
        self.page.window.journal.append(f"Installation automatique après téléchargement : {state}.")
        self.page.window.toast(f"Installation automatique {state}")

    def _on_language_changed(self, row, _pspec) -> None:
        if self._updating:
            return
        config = self.page.window.config
        language = "en" if row.get_selected() == 1 else "fr"
        if language == config.language:
            return
        config.language = language
        self.page.window.save_config()
        set_language(language)
        dialog = Adw.AlertDialog(
            heading=str(tr("La langue a changé")),
            body=str(tr("Redémarrer maintenant pour appliquer la nouvelle langue ?")),
        )
        dialog.add_response("later", str(tr("Plus tard")))
        dialog.add_response("restart", str(tr("Redémarrer")))
        dialog.set_response_appearance("restart", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_close_response("later")
        dialog.set_default_response("restart")

        def on_response(_dialog, response: str) -> None:
            if response == "restart":
                GLib.timeout_add(150, self.page.window.restart_application)
            else:
                self.page.window.toast(str(tr("La langue sera appliquée au prochain démarrage.")))
                self.page.window.journal.append(
                    "Langue de l'interface : " + ("English" if language == "en" else "Français")
                )

        dialog.connect("response", on_response)
        dialog.present(self.page.window)

    def _on_view_mode_changed(self, row, _pspec) -> None:
        if self._updating:
            return
        config = self.page.window.config
        config.detail_view = "popup" if row.get_selected() == 1 else "page"
        self.page.window.save_config()
        label = "popup" if config.detail_view == "popup" else "plein écran dans la fenêtre"
        self.page.window.toast(f"Fiches ouvertes en {label}")
        self.page.window.journal.append(f"Affichage des fiches : {label}.")

    def _on_titlebar_changed(self, *_args) -> None:
        if self._updating:
            return
        config = self.page.window.config
        config.titlebar_minimize = bool(self.minimize_row.get_active())
        config.titlebar_maximize = bool(self.maximize_row.get_active())
        config.titlebar_buttons_left = bool(self.left_row.get_active())
        self.page.window.save_config()
        side = "gauche" if config.titlebar_buttons_left else "droite"
        self.page.window.journal.append(
            f"Barre de titre : réduire={'oui' if config.titlebar_minimize else 'non'}, "
            f"maximiser={'oui' if config.titlebar_maximize else 'non'}, boutons à {side}."
        )

    # -- polices ------------------------------------------------------------
    def _set_font_value(self, kind: str, value: str) -> None:
        self._font_values[kind] = value
        button = self._font_buttons.get(kind)
        if button is not None:
            set_button_label(button, value or "Choisir…")
            button.set_tooltip_text(f"{value} — cliquer pour modifier")
        row = self._font_rows.get(kind)
        if row is not None:
            row.set_subtitle(value or str(tr("Police non définie")))

    def set_data(self, fonts: dict[str, str]) -> None:
        if not fonts:
            return
        for kind, _label in self.FONT_LABELS:
            value = str(fonts.get(kind) or "")
            if value:
                self._set_font_value(kind, value)

    def _choose_font(self, kind: str) -> None:
        """Ouvre le sélecteur de police GTK (famille + taille)."""
        current = self._font_values.get(kind) or "Cantarell 11"
        try:
            desc = Pango.FontDescription.from_string(current)
        except (TypeError, GLib.Error):
            desc = Pango.FontDescription.from_string("Cantarell 11")
        dialog = Gtk.FontDialog()
        root = self.get_root()

        def on_chosen(source, result, _data=None) -> None:
            try:
                chosen = source.choose_font_finish(result)
            except GLib.Error:
                return
            if chosen is None:
                return
            text = " ".join(chosen.to_string().split())
            if text:
                self._set_font_value(kind, text)

        dialog.choose_font(root, desc, None, on_chosen, None)

    def _on_fonts_apply(self, *_args) -> None:
        fonts: dict[str, str] = {kind: value for kind, value in self._font_values.items() if value}
        if not fonts:
            self.fonts_status.set_text("Choisissez au moins une police.")
            return
        self.fonts_apply_button.set_sensitive(False)
        self.fonts_status.set_text("")
        self.page.window.journal.append("Application des polices d'écriture…")

        def work():
            self.page.window.snapshot_auto("application des polices")
            return system_config.apply_fonts(fonts)

        def done(result: system_config.CommandResult) -> None:
            self.fonts_apply_button.set_sensitive(True)
            if result.ok:
                self.fonts_status.set_text(result.message)
                self.page.window.toast(result.message or "Polices appliquées")
                self.page.window.journal.append(result.message or "Polices appliquées.")
                self.page.refresh_current()
            else:
                self._on_fonts_error(Exception(result.message or "Échec de l'application des polices."))

        run_async(work, done, self._on_fonts_error)

    def _on_fonts_reset(self, *_args) -> None:
        self.fonts_reset_button.set_sensitive(False)
        self.fonts_apply_button.set_sensitive(False)
        self.fonts_status.set_text("")
        self.page.window.journal.append("Restauration des polices GNOME par défaut…")

        def work():
            self.page.window.snapshot_auto("réinitialisation des polices")
            return system_config.reset_fonts()

        def done(result: system_config.CommandResult) -> None:
            self.fonts_reset_button.set_sensitive(True)
            self.fonts_apply_button.set_sensitive(True)
            self.fonts_status.set_text(result.message)
            self.page.window.toast(result.message or "Polices réinitialisées")
            self.page.window.journal.append(result.message or "Polices réinitialisées.")
            self.page.refresh_current()

        def error(exc: Exception) -> None:
            self._on_fonts_error(exc)

        run_async(work, done, error)

    def _on_fonts_error(self, error: Exception) -> None:
        self.fonts_reset_button.set_sensitive(True)
        self.fonts_apply_button.set_sensitive(True)
        message = str(error) or "Échec de l'application des polices."
        self.fonts_status.set_text(message)
        self.page.window.journal.append(f"ERREUR : {message}")
        self.page.window.toast(message)


class PresetsPane(Gtk.Box):
    """Presets de configuration : enregistrer, appliquer, exporter et importer (JSON ou ZIP complet)."""

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.page = page
        self._busy = False

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(18)
        content.set_margin_bottom(22)
        content.set_margin_start(20)
        content.set_margin_end(20)
        content.add_css_class("config-pane")

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head.add_css_class("config-header")
        icon = Gtk.Image.new_from_icon_name("document-save-symbolic")
        icon.set_pixel_size(24)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("config-pane-icon")
        head.append(icon)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_hexpand(True)
        titles.append(make_label("Presets et sauvegardes", css=("title-2",)))
        titles.append(
            make_label(
                "Enregistrez votre configuration complète (thème GTK et Shell, icônes, curseurs, fond d'écran, polices, extensions, réglages de l'application) et restaurez-la plus tard.",
                css=("dim-label", "caption"),
                wrap=True,
            )
        )
        head.append(titles)
        content.append(head)

        # Presets enregistrés
        content.append(make_label("Presets enregistrés", css=("heading",)))
        self.presets_list = Gtk.ListBox()
        self.presets_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.presets_list.add_css_class("boxed-list")
        content.append(self.presets_list)
        self.empty_label = make_label(
            "Aucun preset enregistré. Utilisez « Enregistrer le preset actuel » ci-dessous.", css=("dim-label",), wrap=True
        )
        content.append(self.empty_label)

        # Actions
        content.append(make_label("Sauvegarde et restauration", css=("heading",)))
        actions = Gtk.ListBox()
        actions.set_selection_mode(Gtk.SelectionMode.NONE)
        actions.add_css_class("boxed-list")

        def add_action(title: str, subtitle: str, button_label: str, icon_name: str, callback) -> Gtk.Button:
            row = Adw.ActionRow()
            row.set_title(title)
            row.set_subtitle(subtitle)
            row.set_subtitle_lines(3)
            prefix = Gtk.Image.new_from_icon_name(icon_name)
            prefix.set_valign(Gtk.Align.CENTER)
            row.add_prefix(prefix)
            button = make_button(button_label, None, css=("pill",))
            button.set_valign(Gtk.Align.CENTER)
            button.connect("clicked", lambda *_: callback())
            row.add_suffix(button)
            actions.append(row)
            return button

        self.save_button = add_action(
            "Enregistrer le preset actuel",
            "Capture les réglages GNOME actuels, les polices, les extensions activées et les réglages de l'application.",
            "Enregistrer",
            "document-save-symbolic",
            self._on_save_current,
        )
        self.rollback_button = add_action(
            "Revenir en arrière (dernier état)",
            "Restaure le dernier point de restauration automatique créé avant une modification (thème, fond d'écran, polices, preset…).",
            "Annuler",
            "edit-undo-symbolic",
            self._on_rollback,
        )
        self.export_button = add_action(
            "Exporter le preset (.json)",
            "Enregistre la configuration dans un simple fichier JSON, sans les fichiers des thèmes.",
            "Exporter",
            "document-send-symbolic",
            self._on_export_json,
        )
        self.backup_button = add_action(
            "Sauvegarder le thème complet (.zip)",
            "Archive ZIP avec le preset et tous les fichiers : thèmes, icônes, curseurs, fonds d'écran et extensions installés.",
            "Sauvegarder",
            "package-x-generic-symbolic",
            self._on_backup_zip,
        )
        self.import_button = add_action(
            "Importer un fichier (.json ou .zip)",
            "Applique un preset exporté, ou restaure une sauvegarde complète en recopiant les fichiers manquants.",
            "Importer",
            "document-open-symbolic",
            self._on_import_file,
        )
        content.append(actions)

        self.status_label = make_label("", css=("dim-label", "caption"), wrap=True, selectable=True)
        content.append(self.status_label)
        self.auto_label = make_label("", css=("dim-label", "caption"), wrap=True)
        content.append(self.auto_label)

        scroller.set_child(content)
        self.append(scroller)
        self.refresh()

    # -- liste des presets --------------------------------------------------
    def refresh(self) -> None:
        while True:
            child = self.presets_list.get_first_child()
            if child is None:
                break
            self.presets_list.remove(child)
        saved = presets.list_presets(self.page.paths)
        self.presets_list.set_visible(bool(saved))
        self.empty_label.set_visible(not saved)
        for preset in saved:
            row = Adw.ActionRow()
            row.set_title(str(preset.get("name") or "Preset"))
            row.set_subtitle(presets.preset_summary(preset))
            row.set_subtitle_lines(3)
            prefix = Gtk.Image.new_from_icon_name("document-save-symbolic")
            prefix.set_valign(Gtk.Align.CENTER)
            row.add_prefix(prefix)

            apply_button = make_button("Appliquer", "emblem-ok-symbolic", css=("pill", "suggested-action"))
            apply_button.set_valign(Gtk.Align.CENTER)
            apply_button.connect("clicked", lambda _b, p=preset: self._apply_saved(p, _b))
            row.add_suffix(apply_button)

            export_button = make_button("", "document-send-symbolic", css=("flat",))
            export_button.set_tooltip_text(tr("Exporter ce preset en JSON"))
            export_button.set_valign(Gtk.Align.CENTER)
            export_button.connect("clicked", lambda _b, p=preset: self._export_saved(p))
            row.add_suffix(export_button)

            delete_button = make_button("", "user-trash-symbolic", css=("flat",))
            delete_button.set_tooltip_text(tr("Supprimer ce preset"))
            delete_button.set_valign(Gtk.Align.CENTER)
            delete_button.connect("clicked", lambda _b, p=preset: self._ask_delete(p))
            row.add_suffix(delete_button)
            self.presets_list.append(row)
        latest = presets.latest_auto_snapshot(self.page.paths)
        if latest is not None:
            created = str(latest.get("created_at") or "")[:19].replace("T", " ")
            self.auto_label.set_text(
                f"Dernier point de restauration automatique : {created} "
                f"(avant {latest.get('reason') or 'modification'})."
            )
        else:
            self.auto_label.set_text(
                "Aucun point de restauration automatique. Il s'en crée un avant chaque modification si l'option est activée dans les Paramètres."
            )

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in (self.save_button, self.export_button, self.backup_button, self.import_button):
            button.set_sensitive(not busy)

    def _finish(self, message: str, ok: bool = True) -> None:
        self._set_busy(False)
        self.status_label.set_text(message)
        self.page.window.journal.append(message if ok else f"ERREUR : {message}")
        self.page.window.toast(message)

    # -- application --------------------------------------------------------
    def _apply_worker_done(self, result: system_config.CommandResult) -> None:
        self.page.window.on_item_changed()
        self.page.window.apply_decoration_layout()
        self.page.refresh_current()
        self._finish(result.message or "Preset appliqué.", result.ok)

    def _apply_saved(self, preset: dict[str, Any], button: Gtk.Button | None = None) -> None:
        if self._busy:
            return
        self._set_busy(True)
        if button is not None:
            button.set_sensitive(False)
        self.status_label.set_text(f"Application du preset « {preset.get('name')} »…")
        paths = self.page.paths
        manifest = self.page.window.manifest
        config = self.page.window.config

        def work():
            return presets.apply_preset(preset, paths, manifest, config)

        def error(exc: Exception) -> None:
            if button is not None:
                button.set_sensitive(True)
            self._finish(str(exc) or "Échec de l'application du preset.", ok=False)

        run_async(work, self._apply_worker_done, error)

    def _on_rollback(self) -> None:
        if self._busy:
            return
        latest = presets.latest_auto_snapshot(self.page.paths)
        if latest is None:
            self._finish("Aucun point de restauration automatique disponible.", ok=False)
            return
        self._set_busy(True)
        self.status_label.set_text("Retour en arrière vers le dernier état…")
        self.page.window.rollback_last_change()
        self._set_busy(False)
        self.refresh()

    # -- enregistrer --------------------------------------------------------
    def _on_save_current(self) -> None:
        if self._busy:
            return
        dialog = Adw.AlertDialog(
            heading=tr("Enregistrer le preset"),
            body=tr("Donnez un nom à ce preset. Il sera enregistré dans votre dossier de configuration."),
        )
        entry = Gtk.Entry()
        entry.set_text("Mon thème")
        entry.set_activates_default(True)
        entry.set_margin_top(8)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Annuler")
        dialog.add_response("save", "Enregistrer")
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_close_response("cancel")
        dialog.set_default_response("save")

        def on_response(_dialog, response: str) -> None:
            if response != "save":
                return
            name = entry.get_text().strip() or "Mon thème"
            self._set_busy(True)
            paths = self.page.paths
            manifest = self.page.window.manifest
            config = self.page.window.config

            def work():
                return presets.save_named_preset(paths, manifest, config, name)

            run_async(work, self._on_saved, self._on_error_all)

        dialog.connect("response", on_response)
        dialog.present(self.get_root())
        entry.grab_focus()

    def _on_saved(self, preset: dict[str, Any]) -> None:
        self.refresh()
        self._finish(f"Preset « {preset.get('name')} » enregistré.")

    def _on_error_all(self, exc: Exception) -> None:
        self._finish(str(exc) or "Opération impossible.", ok=False)

    # -- export JSON --------------------------------------------------------
    def _export_saved(self, preset: dict[str, Any]) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Exporter le preset"))
        dialog.set_initial_name(f"{preset.get('name') or 'preset'}.json")
        file_filter = Gtk.FileFilter()
        file_filter.set_name("Preset JSON (*.json)")
        file_filter.add_pattern("*.json")
        dialog.set_default_filter(file_filter)

        def on_done(dlg: Gtk.FileDialog, result) -> None:
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return
            if gfile is None or not gfile.get_path():
                return
            try:
                target = presets.write_preset_file(preset, gfile.get_path())
            except Exception as exc:  # noqa: BLE001
                self._on_error_all(exc)
                return
            self._finish(f"Preset exporté : {target}")

        dialog.save(self.get_root(), None, on_done)

    def _on_export_json(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        paths = self.page.paths
        manifest = self.page.window.manifest
        config = self.page.window.config
        name = f"preset-{GLib.DateTime.new_now_local().format('%Y%m%d-%H%M')}"

        def work():
            return presets.build_preset(paths, manifest, config, name, include_items=True)

        def done(preset: dict[str, Any]) -> None:
            self._set_busy(False)
            self._export_saved(preset)

        run_async(work, done, self._on_error_all)

    # -- sauvegarde ZIP complète --------------------------------------------
    def _on_backup_zip(self) -> None:
        if self._busy:
            return
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Sauvegarder le thème complet"))
        stamp = GLib.DateTime.new_now_local().format("%Y%m%d-%H%M")
        dialog.set_initial_name(f"fedora-theme-studio-backup-{stamp}.zip")
        file_filter = Gtk.FileFilter()
        file_filter.set_name("Sauvegarde ZIP (*.zip)")
        file_filter.add_pattern("*.zip")
        dialog.set_default_filter(file_filter)

        def on_done(dlg: Gtk.FileDialog, result) -> None:
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return
            if gfile is None or not gfile.get_path():
                return
            self._start_backup(gfile.get_path())

        dialog.save(self.get_root(), None, on_done)

    def _start_backup(self, target: str) -> None:
        self._set_busy(True)
        self.status_label.set_text("Création de la sauvegarde complète…")
        paths = self.page.paths
        manifest = self.page.window.manifest
        config = self.page.window.config

        def work():
            items = scan_installed(paths, manifest)
            stamp = GLib.DateTime.new_now_local().format("%d/%m/%Y %H:%M")
            preset = presets.build_preset(paths, manifest, config, f"Sauvegarde {stamp}", include_items=True)
            path = presets.export_backup_zip(preset, items, paths, target)
            return path, len(preset.get("items") or [])

        def done(result) -> None:
            path, count = result
            self.refresh()
            self._finish(f"Sauvegarde complète créée ({count} élément(s)) : {path}")

        run_async(work, done, self._on_error_all)

    # -- import JSON ou ZIP -------------------------------------------------
    def _on_import_file(self) -> None:
        if self._busy:
            return
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("Importer un preset ou une sauvegarde"))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        all_filter = Gtk.FileFilter()
        all_filter.set_name("Presets et sauvegardes (*.json, *.zip)")
        all_filter.add_pattern("*.json")
        all_filter.add_pattern("*.zip")
        zip_filter = Gtk.FileFilter()
        zip_filter.set_name("Sauvegarde complète (*.zip)")
        zip_filter.add_pattern("*.zip")
        json_filter = Gtk.FileFilter()
        json_filter.set_name("Preset JSON (*.json)")
        json_filter.add_pattern("*.json")
        filters.append(all_filter)
        filters.append(zip_filter)
        filters.append(json_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(all_filter)

        def on_done(dlg: Gtk.FileDialog, result) -> None:
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return
            if gfile is None or not gfile.get_path():
                return
            self._start_import(gfile.get_path())

        dialog.open(self.get_root(), None, on_done)

    def _start_import(self, path: str) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self.status_label.set_text("Import en cours…")
        paths = self.page.paths
        manifest = self.page.window.manifest
        config = self.page.window.config

        def work():
            if path.lower().endswith(".zip"):
                return presets.import_backup_zip(path, paths, config, manifest)
            preset = presets.load_preset_file(path)
            result = presets.apply_preset(preset, paths, manifest, config)
            if not result.ok:
                raise presets.PresetError(result.message or "Échec de l'application du preset.")
            return preset, 0

        def done(result) -> None:
            preset, copied = result
            extra = f" ({copied} fichier(s) restauré(s))" if copied else ""
            self.page.window.on_item_changed()
            self.page.window.apply_decoration_layout()
            self.page.refresh_current()
            self.refresh()
            self._finish(f"Preset « {preset.get('name') or Path(path).name} » importé et appliqué{extra}.")

        run_async(work, done, self._on_error_all)

    # -- suppression --------------------------------------------------------
    def _ask_delete(self, preset: dict[str, Any]) -> None:
        dialog = Adw.AlertDialog(
            heading=f"Supprimer le preset « {preset.get('name')} » ?",
            body=tr("Le fichier de ce preset sera supprimé de votre dossier de configuration."),
        )
        dialog.add_response("cancel", "Annuler")
        dialog.add_response("delete", "Supprimer")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")

        def on_response(_dialog, response: str) -> None:
            if response != "delete":
                return
            try:
                presets.delete_preset_file(str(preset.get("_path") or ""))
            except OSError as exc:
                self._on_error_all(exc)
                return
            self.refresh()
            self._finish(f"Preset « {preset.get('name')} » supprimé.")

        dialog.connect("response", on_response)
        dialog.present(self.get_root())


class DiagnosticsPane(Gtk.Box):
    """Page « État du bureau » : vérifications GNOME, gsettings, GTK 4, terminal et archives."""

    STATUS_ICONS = {
        "ok": ("emblem-ok-symbolic", "status-ok"),
        "warn": ("dialog-warning-symbolic", "status-warn"),
        "error": ("dialog-error-symbolic", "status-error"),
    }

    def __init__(self, page: "ConfigPage") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.page = page
        self._loading = False

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(18)
        content.set_margin_bottom(22)
        content.set_margin_start(20)
        content.set_margin_end(20)
        content.add_css_class("config-pane")

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head.add_css_class("config-header")
        icon = Gtk.Image.new_from_icon_name("utilities-system-monitor-symbolic")
        icon.set_pixel_size(24)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("config-pane-icon")
        head.append(icon)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_hexpand(True)
        titles.append(make_label("État du bureau", css=("title-2",)))
        self.summary_label = make_label(
            "Vérifie GNOME, gsettings, l'extension User Themes, le thème GTK 4, le terminal, les archives conservées et le dossier de l'application.",
            css=("dim-label", "caption"),
            wrap=True,
        )
        titles.append(self.summary_label)
        head.append(titles)
        self.refresh_button = make_button("Actualiser", "view-refresh-symbolic", css=("pill",))
        self.refresh_button.set_valign(Gtk.Align.CENTER)
        self.refresh_button.connect("clicked", lambda *_: self.refresh())
        head.append(self.refresh_button)
        content.append(head)

        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list_box.add_css_class("boxed-list")
        content.append(self.list_box)

        self.loading_label = make_label("Vérification en cours…", css=("dim-label",), wrap=True)
        content.append(self.loading_label)

        scroller.set_child(content)
        self.append(scroller)

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.refresh_button.set_sensitive(False)
        self.loading_label.set_visible(True)
        self.loading_label.set_text("Vérification en cours…")
        paths = self.page.paths

        def work():
            return diagnostics.desktop_state(paths)

        def done(state: diagnostics.DesktopState) -> None:
            self._loading = False
            self.refresh_button.set_sensitive(True)
            self.loading_label.set_visible(False)
            self._render(state)

        def error(exc: Exception) -> None:
            self._loading = False
            self.refresh_button.set_sensitive(True)
            self.loading_label.set_text(f"Diagnostic impossible : {exc}")

        run_async(work, done, error)

    def _render(self, state: diagnostics.DesktopState) -> None:
        while True:
            child = self.list_box.get_first_child()
            if child is None:
                break
            self.list_box.remove(child)
        self.summary_label.set_text(state.summary or "Diagnostic terminé.")
        for check in state.checks:
            icon_name, css_class = self.STATUS_ICONS.get(check.status, self.STATUS_ICONS["warn"])
            row = Adw.ActionRow()
            row.set_title(check.label)
            row.set_subtitle(check.detail or "")
            row.set_subtitle_lines(3)
            row.set_subtitle_selectable(True)
            row.add_css_class(f"diagnostic-{check.status}")
            prefix = Gtk.Image.new_from_icon_name(icon_name)
            prefix.set_valign(Gtk.Align.CENTER)
            prefix.add_css_class(css_class)
            row.add_prefix(prefix)
            self.list_box.append(row)


class _ConfigSidebar(Gtk.Box):
    """Barre latérale gauche avec une entrée par catégorie."""

    def __init__(self, page: "ConfigPage", entries: list[tuple[str, str, str]]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.page = page
        self.add_css_class("config-sidebar")
        self.set_size_request(228, -1)
        self._updating = False
        self._rows: dict[str, Gtk.ListBoxRow] = {}

        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        titles.set_margin_top(18)
        titles.set_margin_bottom(10)
        titles.set_margin_start(16)
        titles.set_margin_end(12)
        titles.append(make_label("Configurer", css=("title-1",)))
        titles.append(make_label("Apparence du bureau GNOME", css=("dim-label", "caption")))
        self.append(titles)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("config-nav")
        self.listbox.connect("row-selected", self._on_row_selected)
        for kind, title, icon_name in entries:
            row = Gtk.ListBoxRow()
            row.kind = kind  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box.set_margin_top(9)
            box.set_margin_bottom(9)
            box.set_margin_start(12)
            box.set_margin_end(10)
            icon = Gtk.Image.new_from_icon_name(icon_name)
            icon.set_valign(Gtk.Align.CENTER)
            box.append(icon)
            box.append(make_label(title, css=("nav-label",)))
            row.set_child(box)
            self.listbox.append(row)
            self._rows[kind] = row
        self.append(self.listbox)

        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        footer.set_margin_start(10)
        footer.set_margin_end(10)
        footer.set_margin_bottom(12)
        footer.set_margin_top(6)
        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        separator.set_margin_bottom(6)
        footer.append(separator)
        self.folder_button = make_button("Ouvrir le dossier", "folder-open-symbolic", css=("flat",))
        self.folder_button.set_halign(Gtk.Align.FILL)
        self.folder_button.set_tooltip_text(tr("Ouvrir le dossier GNOME de la catégorie dans le gestionnaire de fichiers"))
        self.folder_button.connect("clicked", lambda *_: page.open_current_folder())
        footer.append(self.folder_button)
        refresh_button = make_button("Actualiser", "view-refresh-symbolic", css=("flat",))
        refresh_button.set_halign(Gtk.Align.FILL)
        refresh_button.connect("clicked", lambda *_: page.refresh())
        footer.append(refresh_button)
        self.append(footer)
        self.set_folder_kind("gtk")

    FOLDER_LABELS = {
        "gtk": "Ouvrir le dossier des thèmes",
        "shell": "Ouvrir le dossier des thèmes",
        "icons": "Ouvrir le dossier des icônes",
        "cursors": "Ouvrir le dossier des curseurs",
        "wallpapers": "Ouvrir le dossier des fonds d'écran",
        "extensions": "Ouvrir le dossier des extensions",
    }

    def set_folder_kind(self, kind: str) -> None:
        has_folder = kind in self.FOLDER_LABELS
        self.folder_button.set_visible(has_folder)
        self.folder_button.set_sensitive(has_folder)
        if has_folder:
            self.folder_button.set_tooltip_text(self.FOLDER_LABELS[kind])

    def select_kind(self, kind: str) -> None:
        row = self._rows.get(kind)
        if row is None:
            return
        self._updating = True
        try:
            self.listbox.select_row(row)
        finally:
            self._updating = False

    def _on_row_selected(self, _listbox, row: Gtk.ListBoxRow | None) -> None:
        if self._updating or row is None:
            return
        kind = getattr(row, "kind", None)
        if kind:
            self.page.show_kind(kind)


class ConfigPage(Gtk.Box):
    """Page de configuration : barre latérale à gauche, liste et aperçu à droite."""

    SECTIONS = (
        ("gtk", "Thème GTK", "Applique le thème GTK 3 et relie ~/.config/gtk-4.0 pour les applications GTK 4 / Libadwaita. Choisissez « Adwaita (par défaut) » pour revenir au thème d'origine.", "applications-graphics-symbolic"),
        ("shell", "Thème GNOME Shell", "Barre supérieure et aperçu des activités (extension « User Themes »). Choisissez « Défaut (sans thème Shell) » pour revenir au thème d'origine.", "preferences-desktop-theme-symbolic"),
        ("icons", "Icônes", "Jeu d'icônes du bureau et des applications.", "emblem-system-symbolic"),
        ("cursors", "Curseurs de souris", "Curseur X11 utilisé par GNOME.", "input-mouse-symbolic"),
        ("wallpapers", "Fond d'écran", "Fond d'écran du bureau et de l'écran de verrouillage.", "image-x-generic-symbolic"),
        ("extensions", "Extensions GNOME", "Activez ou désactivez les extensions GNOME Shell installées.", "application-x-addon-symbolic"),
        ("diagnostics", "État du bureau", "Vérifiez GNOME, gsettings, l'extension User Themes, le thème GTK 4, le terminal et les archives conservées.", "utilities-system-monitor-symbolic"),
        ("settings", "Paramètres", "Fiches en pleine page ou popup, boutons de la barre de titre et polices d'écriture GNOME.", "preferences-other-symbolic"),
        ("presets", "Presets et sauvegardes", "Enregistrez, exportez et restaurez votre configuration complète (JSON ou sauvegarde ZIP).", "document-save-symbolic"),
    )

    def __init__(self, window: Any) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.window = window
        self.paths = window.paths
        self.panes: dict[str, Any] = {}
        self.choice_panes: dict[str, ChoicePane] = {}
        self.wallpaper_pane: WallpaperPane | None = None
        self.extensions_pane: ExtensionsPane | None = None
        self.settings_pane: SettingsPane | None = None
        self.presets_pane: PresetsPane | None = None
        self.diagnostics_pane: DiagnosticsPane | None = None
        self._pending_items: list[FoundItem] = []
        self._pending_selection: tuple[str, Any] | None = None
        self._current_kind = "gtk"

        sidebar_entries = [(kind, str(tr(title)), icon) for kind, title, _hint, icon in self.SECTIONS]
        self.sidebar = _ConfigSidebar(self, sidebar_entries)
        self.append(self.sidebar)

        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)

        for kind, raw_title, raw_hint, icon_name in self.SECTIONS:
            title, hint = str(tr(raw_title)), str(tr(raw_hint))
            if kind == "wallpapers":
                pane: Any = WallpaperPane(self)
                self.wallpaper_pane = pane
            elif kind == "extensions":
                pane = ExtensionsPane(self)
                self.extensions_pane = pane
            elif kind == "settings":
                pane = SettingsPane(self)
                self.settings_pane = pane
            elif kind == "presets":
                pane = PresetsPane(self)
                self.presets_pane = pane
            elif kind == "diagnostics":
                pane = DiagnosticsPane(self)
                self.diagnostics_pane = pane
            else:
                pane = ChoicePane(self, kind, title, hint, icon_name)
                self.choice_panes[kind] = pane
            self.panes[kind] = pane
            self.stack.add_named(pane, kind)

        self.append(self.stack)
        self.show_kind("gtk")

    # -- navigation ---------------------------------------------------------
    def show_kind(self, kind: str) -> None:
        if kind not in self.panes:
            return
        self._current_kind = kind
        self.stack.set_visible_child_name(kind)
        self.sidebar.select_kind(kind)
        self.sidebar.set_folder_kind(kind)
        if kind == "diagnostics" and self.diagnostics_pane is not None:
            self.diagnostics_pane.refresh()

    def open_current_folder(self) -> None:
        self.window.open_folder(self._current_kind)

    def current_kind(self) -> str:
        return self._current_kind

    # -- données ------------------------------------------------------------
    def refresh(self) -> None:
        self._pending_items = scan_installed(self.paths, self.window.manifest)
        if self.presets_pane is not None:
            self.presets_pane.refresh()
        if self._current_kind == "diagnostics" and self.diagnostics_pane is not None:
            self.diagnostics_pane.refresh()
        self.refresh_current()

    def refresh_current(self) -> None:
        run_async(system_config.read_current, self._apply_current, self._on_current_error)

    def _apply_current(self, current: system_config.CurrentSettings) -> None:
        items = self._pending_items or scan_installed(self.paths, self.window.manifest)
        defaults = default_items()
        values = {
            "gtk": current.gtk,
            "shell": current.shell,
            "icons": current.icons,
            "cursors": current.cursors,
        }
        for kind, pane in self.choice_panes.items():
            pane.set_data(defaults.get(kind, []) + [it for it in items if it.kind == kind], values.get(kind, ""))
        if self.wallpaper_pane is not None:
            self.wallpaper_pane.set_data(
                scan_wallpapers(self.paths), current.wallpaper, current.wallpaper_options or "zoom"
            )
        if self.extensions_pane is not None:
            self.extensions_pane.set_data([it for it in items if it.kind == "extensions"], current.enabled_extensions)
        if self.settings_pane is not None:
            self.settings_pane.set_data(current.fonts)
        if self._pending_selection is not None:
            kind, target = self._pending_selection
            self._pending_selection = None
            self._apply_pending_selection(kind, target)

    def request_select(self, kind: str, target: Any) -> None:
        self._pending_selection = (kind, target)
        self.show_kind(kind)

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
        if kind in self.choice_panes:
            pane = self.choice_panes[kind]
            if pane.select_value(value):
                return
            for row in pane._rows:
                item = row.item  # type: ignore[attr-defined]
                if str(value).lower() in item.name.lower():
                    pane.select_value(item.name)
                    break
        elif kind == "wallpapers" and self.wallpaper_pane is not None:
            self.wallpaper_pane.select_value(value)
        elif kind == "extensions" and self.extensions_pane is not None:
            self.extensions_pane.select_value(value)

    def _on_current_error(self, _error: Exception) -> None:
        # gsettings indisponible : on affiche quand même la liste des éléments détectés.
        self._apply_current(system_config.CurrentSettings())

    def select_value(self, kind: str, value: str) -> bool:
        self.show_kind(kind)
        if kind in self.choice_panes:
            return self.choice_panes[kind].select_value(value)
        if kind == "wallpapers" and self.wallpaper_pane is not None:
            return self.wallpaper_pane.select_value(value)
        if kind == "extensions" and self.extensions_pane is not None:
            return self.extensions_pane.select_value(value)
        return False
