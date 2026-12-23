"""Page « Parcourir » : catégories, recherche, tri et grille de cartes avec aperçus."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..api import format_downloads, item_id, item_previews, item_summary  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..config import CATEGORIES, KIND_LABELS, PAGE_SIZE, SORTS, detect_kind  # noqa: E402
from .widgets import RemotePicture, make_button, make_label, run_async  # noqa: E402


class ItemCard(Gtk.Button):
    """Carte cliquable d'un élément gnome-look.org."""

    def __init__(self, page: "BrowsePage", item: dict[str, Any], kind: str) -> None:
        super().__init__()
        self.page = page
        self.item = item
        self.kind = kind
        self.cid = item_id(item)
        self.add_css_class("card")
        self.add_css_class("item-card")
        self.set_halign(Gtk.Align.FILL)
        self.set_valign(Gtk.Align.START)
        self.set_hexpand(True)
        self.set_tooltip_text(f"Voir « {item.get('name')} »")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        previews = item_previews(item)
        self.picture = RemotePicture(page.paths, previews[0] if previews else "", width=260, height=146)
        box.append(self.picture)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        info.set_margin_top(10)
        info.set_margin_bottom(12)
        info.set_margin_start(12)
        info.set_margin_end(12)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_label = make_label(str(item.get("name") or "Sans nom"), css=("heading",), ellipsize="end")
        name_label.set_hexpand(True)
        title_row.append(name_label)
        self.badge = make_label("Installé", css=("badge-installed", "caption"))
        self.badge.set_valign(Gtk.Align.CENTER)
        self.badge.set_visible(page.manifest.is_installed(self.cid))
        title_row.append(self.badge)
        info.append(title_row)

        subtitle_parts = [KIND_LABELS.get(kind, kind)]
        downloads = item.get("downloads")
        if downloads:
            subtitle_parts.append(f"{format_downloads(downloads)} téléch.")
        info.append(make_label("  ·  ".join(subtitle_parts), css=("dim-label", "caption"), ellipsize="end"))

        summary = item_summary(item)
        if summary:
            summary_label = make_label(summary, css=("dim-label", "caption"), ellipsize="end")
            info.append(summary_label)

        box.append(info)
        self.set_child(box)
        self.connect("clicked", self._on_clicked)

    def _on_clicked(self, *_args) -> None:
        self.page.open_item(self.item, self.kind)


class BrowsePage(Gtk.Box):
    def __init__(self, window: Any) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.paths = window.paths
        self.client = window.client
        self.manifest = window.manifest

        self._category_index = 0
        self._sort_index = 0
        self._search_text = ""
        self._page = 0
        self._total = 0
        self._loaded = 0
        self._loading = False
        self._request_id = 0
        self._search_source = 0
        self._cards: list[ItemCard] = []
        self._has_more = False

        # Barre de contrôles
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        controls.set_margin_top(10)
        controls.set_margin_bottom(6)
        controls.set_margin_start(12)
        controls.set_margin_end(12)

        self.category_dropdown = Gtk.DropDown.new_from_strings([str(tr(c.title)) for c in CATEGORIES])
        self.category_dropdown.set_tooltip_text(tr("Catégorie"))
        self.category_dropdown.connect("notify::selected", self._on_category_changed)
        controls.append(self.category_dropdown)

        self.search_entry = Gtk.SearchEntry()
        self._update_search_placeholder()
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        controls.append(self.search_entry)

        self.sort_dropdown = Gtk.DropDown.new_from_strings([str(tr(label)) for _key, label in SORTS])
        self.sort_dropdown.set_tooltip_text(tr("Trier par"))
        self.sort_dropdown.connect("notify::selected", self._on_sort_changed)
        controls.append(self.sort_dropdown)

        self.refresh_button = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        self.refresh_button.set_tooltip_text(tr("Actualiser"))
        self.refresh_button.connect("clicked", lambda *_: self.reload())
        controls.append(self.refresh_button)
        self.local_button = make_button("Fichier local…", "document-open-symbolic", css=("pill",))
        self.local_button.set_tooltip_text(tr("Installer un thème ou une extension depuis une archive téléchargée sur votre ordinateur"))
        self.local_button.connect("clicked", lambda *_: self.window.install_local_file_dialog())
        controls.append(self.local_button)
        self.append(controls)

        # Zone de résultats
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(1180)
        clamp.set_margin_top(4)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(12)
        clamp.set_margin_end(12)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        self.info_label = make_label("Chargement…", css=("dim-label", "caption"))
        content.append(self.info_label)

        self.flowbox = Gtk.FlowBox()
        self.flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flowbox.set_homogeneous(True)
        self.flowbox.set_max_children_per_line(4)
        self.flowbox.set_min_children_per_line(2)
        self.flowbox.set_row_spacing(12)
        self.flowbox.set_column_spacing(12)
        self.flowbox.set_valign(Gtk.Align.START)
        self.flowbox.set_halign(Gtk.Align.FILL)
        content.append(self.flowbox)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_halign(Gtk.Align.CENTER)
        footer.set_margin_top(6)
        footer.set_margin_bottom(6)
        self.spinner = Gtk.Spinner()
        self._show_spinner(False)
        footer.append(self.spinner)
        self.more_button = make_button("Charger plus", "go-down-symbolic", css=("pill",))
        self.more_button.set_visible(False)
        self.more_button.connect("clicked", lambda *_: self.load_more())
        footer.append(self.more_button)
        content.append(footer)

        clamp.set_child(content)
        scroller.set_child(clamp)
        self.append(scroller)

        try:
            vadj = scroller.get_vadjustment()
            vadj.connect("value-changed", self._on_scroll)
        except Exception:  # noqa: BLE001
            pass

        self.reload()

    # -- contrôles ----------------------------------------------------------
    @property
    def category(self):
        index = min(max(self._category_index, 0), len(CATEGORIES) - 1)
        return CATEGORIES[index]

    @property
    def sortmode(self) -> str:
        index = min(max(self._sort_index, 0), len(SORTS) - 1)
        return SORTS[index][0]

    def _on_category_changed(self, dropdown, _pspec) -> None:
        self._category_index = max(0, dropdown.get_selected())
        self._update_search_placeholder()
        self.reload()

    def _update_search_placeholder(self) -> None:
        site = "extensions.gnome.org" if getattr(self.category, "source", "ocs") == "ego" else "gnome-look.org"
        self.search_entry.set_placeholder_text(str(tr("Rechercher sur {site}…")).format(site=site))

    def _on_sort_changed(self, dropdown, _pspec) -> None:
        self._sort_index = max(0, dropdown.get_selected())
        self.reload()

    def _on_search_changed(self, entry) -> None:
        text = entry.get_text().strip()
        if self._search_source:
            GLib.source_remove(self._search_source)
        self._search_source = GLib.timeout_add(400, self._apply_search, text)

    def _apply_search(self, text: str) -> bool:
        self._search_source = 0
        if text != self._search_text:
            self._search_text = text
            self.reload()
        return False

    def _on_scroll(self, adjustment) -> None:
        remaining = adjustment.get_upper() - adjustment.get_value() - adjustment.get_page_size()
        if remaining < 350 and self._has_more and not self._loading:
            self.load_more()

    # -- chargement ---------------------------------------------------------
    def _clear_cards(self) -> None:
        while True:
            child = self.flowbox.get_first_child()
            if child is None:
                break
            self.flowbox.remove(child)
        self._cards.clear()

    def reload(self) -> None:
        if self._loading:
            self._request_id += 1
        self._clear_cards()
        self._page = 0
        self._total = 0
        self._loaded = 0
        self._has_more = False
        self._loading = False
        self.more_button.set_visible(False)
        self._show_spinner(True)
        self.info_label.set_text(str(tr("Chargement…")))
        self._fetch_page(0)

    def load_more(self) -> None:
        if self._loading or not self._has_more:
            return
        self._fetch_page(self._page + 1)

    def _fetch_page(self, page: int) -> None:
        self._loading = True
        self._request_id += 1
        rid = self._request_id
        self._show_spinner(True)
        self.more_button.set_sensitive(False)
        category = self.category
        search = self._search_text
        sortmode = self.sortmode
        client = self.window.client_for(category)

        def work():
            return client.list_content(
                category.api_ids,
                search=search,
                sortmode=sortmode,
                page=page,
                pagesize=PAGE_SIZE,
            )

        run_async(
            work,
            lambda result: self._on_results(rid, page, category, result),
            lambda error: self._on_error(rid, error),
        )

    def _on_results(self, rid: int, page: int, category, result) -> None:
        if rid != self._request_id:
            return
        items, total = result
        self._loading = False
        self._show_spinner(False)
        self.more_button.set_sensitive(True)
        self._page = page
        self._total = total
        self._loaded += len(items)
        for item in items:
            if not item_id(item):
                continue
            kind = detect_kind(item, category.default_kind)
            card = ItemCard(self, item, kind)
            self._cards.append(card)
            self.flowbox.append(card)
        self._has_more = len(items) >= PAGE_SIZE and (total <= 0 or self._loaded < total)
        self.more_button.set_visible(self._has_more)
        shown = len(self._cards)
        if shown == 0:
            self.info_label.set_text("Aucun élément trouvé pour cette recherche.")
        elif total > 0:
            self.info_label.set_text(str(tr("{shown} élément(s) affiché(s) sur {total} · {title}")).format(shown=shown, total=total, title=tr(category.title)))
        else:
            self.info_label.set_text(str(tr("{shown} élément(s) · {title}")).format(shown=shown, title=tr(category.title)))

    def _on_error(self, rid: int, error: Exception) -> None:
        if rid != self._request_id:
            return
        self._loading = False
        self._show_spinner(False)
        self.more_button.set_sensitive(True)
        message = str(error) or "Erreur réseau."
        self.info_label.set_text(f"Erreur : {message}")
        self.window.journal.append(f"Erreur de chargement : {message}")

    def _show_spinner(self, visible: bool) -> None:
        self.spinner.set_visible(visible)
        if visible:
            self.spinner.start()
        else:
            self.spinner.stop()

    # -- actions ------------------------------------------------------------
    def open_item(self, item: dict[str, Any], kind: str) -> None:
        self.window.open_item_detail(item, kind)

    def update_installed_state(self) -> None:
        for card in self._cards:
            card.badge.set_visible(self.manifest.is_installed(card.cid))
