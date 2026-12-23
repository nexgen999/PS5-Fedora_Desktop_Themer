"""Boîtes de dialogue : détail d'un élément, changelog, à propos, confirmation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from .. import __app_name__, __version__, diagnostics, installer  # noqa: E402
from ..api import format_downloads, format_size, item_downloads, item_previews, item_summary  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..config import GITHUB_REPO, KIND_LABELS, WEBSITE  # noqa: E402
from ..updater import read_changelog  # noqa: E402
from .widgets import (  # noqa: E402
    PreviewGallery,
    changelog_to_about_markup,
    html_to_text,
    make_button,
    make_label,
    parse_changelog_blocks,
    run_async,
    set_button_label,
)


def confirm_uninstall(parent: Gtk.Widget, item_name: str, on_confirm: Callable[[], None]) -> None:
    dialog = Adw.AlertDialog(
        heading=f"Désinstaller « {item_name} » ?",
        body=tr("Les fichiers installés par Fedora Theme Studio seront supprimés de votre dossier personnel."),
    )
    dialog.add_response("cancel", "Annuler")
    dialog.add_response("uninstall", "Désinstaller")
    dialog.set_response_appearance("uninstall", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_close_response("cancel")
    dialog.set_default_response("cancel")

    def on_response(_dialog, response: str) -> None:
        if response == "uninstall":
            on_confirm()

    dialog.connect("response", on_response)
    dialog.present(parent)


def _md_to_pango(text: str) -> str:
    """Convertit le markdown simple du changelog (**gras**, *italique*, `code`) en balisage Pango."""
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    import re as _re

    escaped = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = _re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", escaped)
    escaped = _re.sub(r"`(.+?)`", r"<tt>\1</tt>", escaped)
    return escaped


def _markdown_label(text: str, **kwargs) -> Gtk.Label:
    label = make_label("", **kwargs)
    label.set_markup(_md_to_pango(text))
    return label


def build_changelog_content() -> Gtk.Widget:
    """Contenu défilant du journal des modifications (affiché dans la fenêtre principale)."""
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    scroller.set_hexpand(True)
    clamp = Adw.Clamp()
    clamp.set_maximum_size(760)
    clamp.set_margin_top(20)
    clamp.set_margin_bottom(28)
    clamp.set_margin_start(18)
    clamp.set_margin_end(18)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    for kind, text in parse_changelog_blocks(read_changelog()):
        if kind == "version":
            label = _markdown_label(text, css=("title-2",))
            label.set_margin_top(12)
            box.append(label)
        elif kind == "date":
            box.append(make_label(text, css=("dim-label", "caption")))
        elif kind == "section":
            label = _markdown_label(text, css=("heading",))
            label.set_margin_top(8)
            box.append(label)
        elif kind == "item":
            label = _markdown_label(f"•  {text}", wrap=True)
            label.set_margin_start(6)
            box.append(label)
        else:
            box.append(_markdown_label(text, wrap=True, css=("dim-label",)))
    if box.get_first_child() is None:
        box.append(make_label("Aucune entrée dans le changelog.", css=("dim-label",)))
    clamp.set_child(box)
    scroller.set_child(clamp)
    return scroller


def build_about_content() -> Gtk.Widget:
    """Contenu de la page « À propos » (affichée dans la fenêtre principale)."""
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    scroller.set_hexpand(True)
    clamp = Adw.Clamp()
    clamp.set_maximum_size(560)
    clamp.set_margin_top(28)
    clamp.set_margin_bottom(28)
    clamp.set_margin_start(18)
    clamp.set_margin_end(18)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

    icon_path = next(
        (
            parent / "data" / "io.github.nexgen999.FedoraThemeStudio.png"
            for parent in Path(__file__).resolve().parents
            if (parent / "data" / "io.github.nexgen999.FedoraThemeStudio.png").is_file()
        ),
        Path(""),
    )
    if icon_path.is_file():
        # Gtk.Image + pixel_size force exactement 64 px (50 % de l'ancien logo de 128 px).
        icon = Gtk.Image.new_from_file(str(icon_path))
        icon.set_pixel_size(64)
        icon.set_halign(Gtk.Align.CENTER)
        icon.set_valign(Gtk.Align.CENTER)
        icon.set_margin_top(4)
        icon.set_margin_bottom(4)
        box.append(icon)
    else:
        icon = Gtk.Image.new_from_icon_name("applications-graphics-symbolic")
        icon.set_pixel_size(96)
        icon.set_halign(Gtk.Align.CENTER)
        box.append(icon)

    title = make_label(__app_name__, css=("title-1",))
    title.set_halign(Gtk.Align.CENTER)
    box.append(title)
    version = make_label(f"Version {__version__}", css=("dim-label",))
    version.set_halign(Gtk.Align.CENTER)
    box.append(version)
    box.append(
        make_label(
            "Téléchargez et installez des thèmes GTK, GNOME Shell, des icônes, des curseurs, "
            "des fonds d'écran et des extensions depuis gnome-look.org, avec aperçus, terminal "
            "intégré, barres de progression et mises à jour automatiques.",
            wrap=True,
            css=("body",),
            justify="center",
            xalign=0.5,
        )
    )

    links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    links.set_halign(Gtk.Align.CENTER)
    links.set_margin_top(6)
    for label, uri in (
        ("Dépôt GitHub", f"https://github.com/{GITHUB_REPO}"),
        ("Signaler un problème", f"https://github.com/{GITHUB_REPO}/issues"),
    ):
        link = Gtk.LinkButton(uri=uri)
        link.set_label(label)
        link.add_css_class("pill")
        links.append(link)
    box.append(links)

    credits = make_label(
        "Développé par nexgen999 · Licence MIT · Interface GTK 4 et Libadwaita pour Fedora 45 sous GNOME.",
        css=("dim-label", "caption"),
        wrap=True,
        justify="center",
        xalign=0.5,
    )
    credits.set_margin_top(6)
    box.append(credits)

    clamp.set_child(box)
    scroller.set_child(clamp)
    return scroller


class ItemView(Adw.Bin):
    """Fiche détaillée avec aperçu visuel, installation et barre de progression.

    S'affiche dans la fenêtre principale (avec bouton Retour) ou dans un Adw.Dialog.
    """

    def __init__(
        self,
        window: Any,
        item: dict[str, Any],
        kind: str,
        on_back: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.window = window
        self.item = dict(item)
        self.full_item: dict[str, Any] | None = None
        self.kind = kind
        self.entry = window.manifest.get(item.get("id"))
        self._busy = False
        self._alive = True
        self._closed = False
        self._uninstall_armed = False
        self._downloads: list[dict[str, Any]] = []
        self.client = window.client_for_item(item)

        name = str(item.get("name") or "Sans nom")
        cid = item.get("id")

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        if on_back is not None:
            back_button = make_button("Retour", "go-previous-symbolic", css=("flat",))
            back_button.set_tooltip_text(tr("Retour à la liste"))
            back_button.connect("clicked", lambda *_: on_back())
            header.pack_start(back_button)
        self.title_widget = Adw.WindowTitle(
            title=name, subtitle=f"{KIND_LABELS.get(kind, 'Élément')} · {item.get('typename') or ''}".strip(" ·")
        )
        header.set_title_widget(self.title_widget)
        toolbar.add_top_bar(header)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(700)
        clamp.set_margin_top(16)
        clamp.set_margin_bottom(20)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)

        # Aperçu visuel
        self.gallery = PreviewGallery(window.paths, item_previews(item))
        body.append(self.gallery)

        # Métadonnées
        self.meta_label = make_label(self._meta_text(item), css=("dim-label", "caption"), wrap=True)
        body.append(self.meta_label)

        # Compatibilité GNOME Shell (thèmes Shell et extensions)
        self.compat_label = make_label("", css=("dim-label", "caption"), wrap=True)
        self.compat_label.set_visible(False)
        body.append(self.compat_label)
        self._update_compatibility(item, kind)

        summary = item_summary(item)
        self._summary_text = summary

        # Onglets Description / Téléchargement
        self.tab_stack = Adw.ViewStack()
        try:
            self.tab_stack.set_hhomogeneous(False)
            self.tab_stack.set_vhomogeneous(False)
        except AttributeError:
            pass

        # -- onglet Description ------------------------------------------------
        desc_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.summary_label = make_label(summary, wrap=True, selectable=True, css=("summary-text",))
        self.summary_label.set_visible(bool(summary))
        desc_page.append(self.summary_label)
        self.desc_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.desc_card.add_css_class("detail-card")
        self.desc_label = make_label(html_to_text(str(item.get("description") or "")), wrap=True, selectable=True)
        self.desc_label.add_css_class("description-text")
        self.desc_card.append(self.desc_label)
        self.desc_empty = make_label("Aucune description fournie pour cet élément.", css=("dim-label",), wrap=True)
        self.desc_empty.set_visible(not bool(str(item.get("description") or "").strip()))
        self.desc_card.append(self.desc_empty)
        desc_page.append(self.desc_card)
        self.tab_stack.add_titled_with_icon(desc_page, "description", "Description", "text-x-generic-symbolic")

        # -- onglet Téléchargement ---------------------------------------------
        download_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.downloads_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.downloads_box.add_css_class("detail-card")
        self.downloads_box.append(make_label("Choisir un fichier", css=("heading",)))
        self.downloads_hint = make_label(
            "Ce thème propose plusieurs fichiers : choisissez la variante à installer.", css=("dim-label", "caption"), wrap=True
        )
        self.downloads_box.append(self.downloads_hint)
        self.downloads_dropdown = Gtk.DropDown.new_from_strings(["Aucun fichier"])
        self.downloads_dropdown.connect("notify::selected", self._on_download_changed)
        self.downloads_box.append(self.downloads_dropdown)
        self.downloads_detail = make_label("", css=("dim-label", "caption"), wrap=True)
        self.downloads_box.append(self.downloads_detail)
        self.downloads_box.set_visible(False)
        download_page.append(self.downloads_box)
        self.downloads_empty = make_label(
            "Aucun fichier à télécharger pour cet élément (fichiers payants ou non fournis par le site).",
            css=("dim-label",),
            wrap=True,
        )
        download_page.append(self.downloads_empty)
        self.tab_stack.add_titled_with_icon(download_page, "download", "Téléchargement", "folder-download-symbolic")

        switcher = Adw.ViewSwitcher()
        switcher.set_stack(self.tab_stack)
        switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        switcher.set_halign(Gtk.Align.CENTER)
        switcher.add_css_class("item-tabs")
        tabs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tabs_box.append(switcher)
        tabs_box.append(self.tab_stack)
        body.append(tabs_box)

        # Barre de progression
        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.progress_box.set_visible(False)
        self.progress_status = make_label("", css=("caption",), wrap=True)
        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(True)
        self.progress_bar.set_text("0 %")
        self.progress_box.append(self.progress_status)
        self.progress_box.append(self.progress_bar)
        body.append(self.progress_box)

        self.error_label = make_label("", css=("error",), wrap=True)
        self.error_label.set_visible(False)
        body.append(self.error_label)

        # Boutons d'action
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        actions.set_margin_top(4)
        self.install_button = make_button("Installer", "folder-download-symbolic", css=("suggested-action", "pill"))
        self.install_button.connect("clicked", self._on_install)
        self.uninstall_button = make_button(
            "Désinstaller", "user-trash-symbolic", css=("destructive-action", "pill")
        )
        self.uninstall_button.connect("clicked", self._on_uninstall_clicked)
        actions.append(self.install_button)
        actions.append(self.uninstall_button)
        self.configure_button = make_button("Configurer", "emblem-system-symbolic", css=("pill",))
        self.configure_button.set_tooltip_text(tr("Ouvrir la page Configurer pour cet élément"))
        self.configure_button.connect("clicked", self._on_configure)
        self.configure_button.set_visible(self.kind in {"gtk", "shell", "icons", "cursors", "wallpapers", "extensions"})
        actions.append(self.configure_button)
        self.queue_button = make_button("Ajouter à la file", "list-add-symbolic", css=("pill",))
        self.queue_button.set_tooltip_text(tr("Télécharger plus tard depuis la page Téléchargements"))
        self.queue_button.connect("clicked", self._on_add_to_queue)
        actions.append(self.queue_button)
        self._refresh_queue_button()

        page_url = str(item.get("detailpage") or f"{WEBSITE}/p/{cid}")
        link = Gtk.LinkButton(uri=page_url)
        is_ego = item.get("_source") == "ego"
        link.set_label("Voir sur extensions.gnome.org" if is_ego else "Voir sur gnome-look.org")
        link.set_halign(Gtk.Align.CENTER)
        link.set_valign(Gtk.Align.CENTER)
        link.add_css_class("pill")
        link.add_css_class("flat")
        actions.append(link)
        body.append(actions)

        # Emplacement / état
        self.state_label = make_label("", css=("dim-label", "caption"), wrap=True, selectable=True)
        body.append(self.state_label)
        self._refresh_state()
        self._populate_downloads()

        clamp.set_child(body)
        scroller.set_child(clamp)
        toolbar.set_content(scroller)
        self.set_child(toolbar)

        # Charge les informations complètes (liens de téléchargement frais, description)
        run_async(self._load_full_item, self._on_full_loaded, self._on_full_error)

    def _content_key(self) -> Any:
        if self.item.get("_source") == "ego":
            return self.item.get("_uuid") or ""
        return self.item.get("id")

    # -- compatibilité GNOME Shell ------------------------------------------
    def _update_compatibility(self, item: dict[str, Any], kind: str) -> None:
        if kind not in {"shell", "extensions"}:
            self.compat_label.set_visible(False)
            return
        try:
            version = self.window.gnome_shell_version()
            status, message = diagnostics.compatibility(item, kind, version)
        except Exception:  # noqa: BLE001 - facultatif
            self.compat_label.set_visible(False)
            return
        if status == "unknown" or not message:
            self.compat_label.set_visible(False)
            return
        self.compat_label.set_text(message)
        self.compat_label.set_visible(True)
        self.compat_label.remove_css_class("compat-ok")
        self.compat_label.remove_css_class("compat-warning")
        self.compat_label.remove_css_class("dim-label")
        self.compat_label.add_css_class("compat-warning" if status == "incompatible" else "compat-ok")

    # -- file de téléchargement ---------------------------------------------
    def _refresh_queue_button(self) -> None:
        try:
            queued = self.window.download_manager.is_queued(self.item.get("id"))
        except Exception:  # noqa: BLE001
            queued = False
        self.queue_button.set_sensitive(not queued and not self._busy)
        set_button_label(self.queue_button, "Dans la file" if queued else "Ajouter à la file")

    def _on_add_to_queue(self, *_args) -> None:
        if self._busy:
            return
        download = self._selected_download()
        source_item = dict(self.full_item or self.item)
        try:
            task = self.window.download_manager.add(source_item, self.kind, download, start=False)
        except Exception as exc:  # noqa: BLE001 - message à l'utilisateur
            message = str(exc) or "Ajout impossible à la file."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            return
        name = str(source_item.get("name") or "élément")
        dl_name = task.download_name or (str(download.get("name") or "") if download else "") or name
        self.window.journal.append(f"« {name} » ajouté à la file de téléchargement ({dl_name}).")
        self.window.toast(f"« {name} » ajouté à la file")
        self._refresh_queue_button()
        self.window.downloads_page.refresh()

    def _load_full_item(self) -> dict[str, Any]:
        return self.client.content(self._content_key())

    # -- téléchargements ----------------------------------------------------
    def _populate_downloads(self) -> None:
        downloads = item_downloads(self.item)
        self._downloads = downloads
        if not downloads:
            self.downloads_box.set_visible(False)
            self.downloads_empty.set_visible(True)
            return
        labels = []
        for dl in downloads:
            parts = [str(dl.get("name") or "fichier")]
            size = format_size(dl.get("size_kb"))
            if "taille inconnue" not in size:
                parts.append(size)
            if str(dl.get("version") or ""):
                parts.append(f"v{dl['version']}")
            if str(dl.get("price") or "0") not in {"0", ""}:
                parts.append("payant")
            labels.append(" · ".join(parts))
        default_index = 0
        for index, dl in enumerate(downloads):
            if str(dl.get("price") or "0") in {"0", ""}:
                default_index = index
                break
        self.downloads_box.set_visible(True)
        self.downloads_empty.set_visible(False)
        self.downloads_hint.set_visible(len(downloads) > 1)
        self.downloads_dropdown.set_model(Gtk.StringList.new(labels))
        self.downloads_dropdown.set_selected(default_index)
        self._on_download_changed(self.downloads_dropdown, None)

    def _on_download_changed(self, dropdown, _pspec) -> None:
        download = self._selected_download()
        if download is None:
            self.downloads_detail.set_text("")
            return
        parts = [str(download.get("name") or "")]
        if str(download.get("version") or ""):
            parts.append(f"version {download['version']}")
        parts.append(f"taille : {format_size(download.get('size_kb'))}")
        if str(download.get("price") or "0") not in {"0", ""}:
            parts.append("fichier payant : téléchargement manuel sur le site")
        self.downloads_detail.set_text("  ·  ".join(parts))

    def _selected_download(self) -> dict[str, Any] | None:
        if not self._downloads:
            return None
        index = self.downloads_dropdown.get_selected()
        if index < 0 or index >= len(self._downloads):
            return None
        return self._downloads[index]

    # -- état ---------------------------------------------------------------
    def _meta_text(self, item: dict[str, Any]) -> str:
        parts = [f"{format_downloads(item.get('downloads'))} téléchargements"]
        downloads = [item.get(f"downloadsize{i}") for i in range(1, 4) if item.get(f"downloadsize{i}")]
        if downloads:
            parts.append(f"Taille : {format_size(downloads[0])}")
        if item.get("personid"):
            parts.append(f"Auteur : {item['personid']}")
        if item.get("version"):
            parts.append(f"Version : {item['version']}")
        if item.get("changed"):
            parts.append(f"Mis à jour : {str(item['changed'])[:10]}")
        return "  ·  ".join(parts)

    def _refresh_state(self) -> None:
        entry = self.window.manifest.get(self.item.get("id"))
        self.entry = entry
        installed = entry is not None
        self.install_button.set_visible(not installed)
        self.uninstall_button.set_visible(installed)
        self.install_button.set_sensitive(not self._busy)
        self.uninstall_button.set_sensitive(not self._busy)
        if installed and entry is not None:
            set_button_label(self.install_button, "Réinstaller")
            if self._busy:
                return
            paths = "\n".join(entry.paths)
            archive = f"\nArchive conservée : {entry.archive}" if entry.archive else ""
            self.state_label.set_text(f"Installé dans :\n{paths}{archive}")
            self.state_label.set_visible(True)
        else:
            set_button_label(self.install_button, "Installer")
            if self._busy:
                return
            self.state_label.set_text("")
            self.state_label.set_visible(False)
        self._refresh_queue_button()

    def _on_configure(self, *_args) -> None:
        entry = self.window.manifest.get(self.item.get("id"))
        if entry is not None and entry.paths:
            target = entry.paths[0] if self.kind == "wallpapers" else entry.paths[0]
        elif self.kind == "extensions":
            target = str(self.item.get("name") or "")
        else:
            target = str(self.item.get("name") or "")
        self.window.open_config_for(self.kind, target)

    def _on_full_loaded(self, full: dict[str, Any]) -> None:
        if not isinstance(full, dict):
            return
        self.full_item = full
        self.item = {**self.item, **full}
        description = html_to_text(str(full.get("description") or ""))
        self.desc_label.set_text(description)
        self.desc_empty.set_visible(not bool(description.strip()))
        summary = item_summary(self.item)
        if summary:
            self.summary_label.set_text(summary)
            self.summary_label.set_visible(True)
        self.meta_label.set_text(self._meta_text(self.item))
        self._update_compatibility(self.item, self.kind)
        self._populate_downloads()
        if full.get("name"):
            self.title_widget.set_title(str(full["name"]))
        # Complète l'aperçu si la liste n'avait pas d'image
        if not item_previews(self.item) and hasattr(self, "gallery"):
            pass

    def _on_full_error(self, _error: Exception) -> None:
        # On garde les données de la liste ; l'installation refera la requête.
        pass

    # -- progression --------------------------------------------------------
    def _set_progress(self, fraction: float, message: str) -> None:
        if not self._alive:
            return
        self.progress_box.set_visible(True)
        if fraction is None or fraction < 0:
            self.progress_bar.pulse()
            self.progress_bar.set_text(message or "En cours…")
        else:
            clamped = max(0.0, min(1.0, float(fraction)))
            self.progress_bar.set_fraction(clamped)
            self.progress_bar.set_text(f"{int(round(clamped * 100))} %")
        self.progress_status.set_text(message)

    def _progress_from_thread(self, fraction: float, message: str) -> None:
        if self._alive and not self._closed:
            GLib.idle_add(self._set_progress, fraction, message)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.install_button.set_sensitive(not busy)
        self.uninstall_button.set_sensitive(not busy)
        self.progress_box.set_visible(busy or self.progress_box.get_visible())
        if busy:
            self.error_label.set_visible(False)

    def _show_error(self, message: str) -> None:
        if not self._alive:
            return
        self.error_label.set_text(message)
        self.error_label.set_visible(True)
        self.progress_box.set_visible(False)
        self.window.journal.append(f"ERREUR : {message}")
        self.window.toast(message)

    # -- installation -------------------------------------------------------
    def _on_install(self, *_args) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self._set_progress(0.0, "Préparation de l'installation…")
        name = str(self.item.get("name") or "élément")
        self.window.journal.append(f"Installation de « {name} » ({KIND_LABELS.get(self.kind, self.kind)})…")
        paths = self.window.paths
        manifest = self.window.manifest
        client = self.client
        chosen = self._selected_download()

        def work() -> tuple[dict[str, Any], installer.InstalledEntry]:
            full = self.full_item or client.content(self._content_key())
            progress = self._progress_from_thread

            def on_progress(fraction: float, message: str) -> None:
                progress(0.0 if fraction < 0 else fraction, message)

            entry = installer.install_item(
                full, paths=paths, manifest=manifest, progress=on_progress, download=chosen
            )
            return full, entry

        run_async(work, self._on_installed, self._on_install_error)

    def _on_installed(self, result: tuple[dict[str, Any], installer.InstalledEntry]) -> None:
        full, entry = result
        self._busy = False
        if full and isinstance(full, dict):
            self.full_item = full
            self.item = {**self.item, **full}
        self._set_progress(1.0, "Installation terminée")
        archive_info = f" · archive : {entry.archive}" if entry.archive else ""
        self.window.journal.append(
            f"« {entry.name} » installé ({entry.file_count} fichiers) : {', '.join(entry.paths)}{archive_info}"
        )
        self.window.toast(f"« {entry.name} » installé")
        self.window.on_item_changed()
        self.window.downloads_page.refresh()
        self.error_label.set_visible(False)
        self._refresh_state()
        self._refresh_queue_button()
        if self._alive:
            self.gallery.set_visible(True)

    def _on_install_error(self, error: Exception) -> None:
        self._busy = False
        message = str(error) or "Erreur inconnue pendant l'installation."
        self._refresh_state()
        self._show_error(message)

    # -- désinstallation ----------------------------------------------------
    def _on_uninstall_clicked(self, *_args) -> None:
        if self._busy:
            return
        name = str(self.item.get("name") or "cet élément")
        confirm_uninstall(self, name, self._start_uninstall)

    def _start_uninstall(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self._set_progress(0.0, "Désinstallation…")
        self.window.journal.append(f"Désinstallation de « {self.item.get('name')} »…")
        paths = self.window.paths
        manifest = self.window.manifest
        cid = self.item.get("id")

        def work():
            return installer.uninstall_entry(cid, paths=paths, manifest=manifest, progress=self._progress_from_thread)

        run_async(work, self._on_uninstalled, self._on_uninstall_error)

    def _on_uninstalled(self, entry: installer.InstalledEntry | None) -> None:
        self._busy = False
        name = entry.name if entry else str(self.item.get("name"))
        if self._alive:
            self.progress_box.set_visible(False)
        self.window.journal.append(f"« {name} » désinstallé.")
        self.window.toast(f"« {name} » désinstallé")
        self.window.on_item_changed()
        self._refresh_state()

    def _on_uninstall_error(self, error: Exception) -> None:
        self._busy = False
        self._refresh_state()
        self._show_error(str(error) or "Erreur inconnue pendant la désinstallation.")


class ItemDialog(Adw.Dialog):
    """Version popup de la fiche détaillée (option « popup » dans les paramètres)."""

    def __init__(self, window: Any, item: dict[str, Any], kind: str) -> None:
        super().__init__()
        self.set_title(str(item.get("name") or "Sans nom"))
        self.set_content_width(780)
        self.set_content_height(720)
        self.view = ItemView(window, item, kind)
        self.set_child(self.view)


