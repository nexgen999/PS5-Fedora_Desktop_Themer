"""Fenêtre principale de Fedora Theme Studio."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gio, Gtk  # noqa: E402

from .. import __app_name__, __version__, api, installer, presets, updater  # noqa: E402
from ..api import EgoClient, OcsClient  # noqa: E402
from ..i18n import tr  # noqa: E402
from ..config import AppConfig, AppPaths, GITHUB_REPO  # noqa: E402
from ..i18n import set_language  # noqa: E402
from ..installer import Manifest  # noqa: E402
from ..downloads import DownloadManager  # noqa: E402
from ..terminal import JournalView, TerminalWidget  # noqa: E402
from .browse import BrowsePage  # noqa: E402
from .config_page import ConfigPage  # noqa: E402
from .dialogs import ItemDialog, ItemView, build_about_content, build_changelog_content  # noqa: E402
from .downloads import DownloadsPage  # noqa: E402
from .installed import InstalledPage  # noqa: E402
from .widgets import make_button, make_label, run_async, set_button_label  # noqa: E402

AUTO_CHECK_DELAY_MS = 2500
CHECK_INTERVAL_SECONDS = 6 * 3600


class StudioWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app, title=__app_name__)
        self.app = app
        self.paths = AppPaths.default()
        self.client = OcsClient()
        self.ego_client = EgoClient()
        self.manifest = Manifest(self.paths.manifest_file)
        self.config = AppConfig.load(self.paths)
        set_language(self.config.language)
        self.download_manager = DownloadManager(
            self.paths,
            self.config,
            manifest=self.manifest,
            ocs_client=self.client,
            ego_client=self.ego_client,
        )

        self.set_default_size(1180, 800)
        self.set_size_request(720, 520)

        self._checking_update = False
        self._updating = False
        self._pending_release: updater.ReleaseInfo | None = None
        self._restart_root: Path | None = None
        self._update_error = ""
        self._auto_check_done = False
        self._gnome_version: str | None = None

        self._load_css()
        self.apply_decoration_layout()

        # Pages
        self.browse_page = BrowsePage(self)
        self.installed_page = InstalledPage(self)
        self.config_page = ConfigPage(self)
        self.downloads_page = DownloadsPage(self)
        self.terminal_page, self.journal, self.terminal = self._build_terminal_page()

        self.view_stack = Adw.ViewStack()
        self.view_stack.set_vexpand(True)
        self.view_stack.set_hexpand(True)
        self.view_stack.add_titled_with_icon(self.browse_page, "browse", str(tr("Parcourir")), "system-search-symbolic")
        self.view_stack.add_titled_with_icon(self.installed_page, "installed", str(tr("Installés")), "folder-download-symbolic")
        self.view_stack.add_titled_with_icon(self.config_page, "config", str(tr("Configurer")), "emblem-system-symbolic")
        self.view_stack.add_titled_with_icon(self.downloads_page, "downloads", str(tr("Téléchargements")), "folder-download-symbolic")
        self.view_stack.add_titled_with_icon(self.terminal_page, "terminal", str(tr("Terminal")), "utilities-terminal-symbolic")
        self.view_stack.connect("notify::visible-child-name", self._on_view_changed)

        # En-tête
        header = Adw.HeaderBar()
        header.pack_start(self._build_menu_button())
        switcher = Adw.ViewSwitcher()
        switcher.set_stack(self.view_stack)
        # NARROW : libellés complets si la place le permet, icônes seules sinon (évite de couper « Terminal »).
        switcher.set_policy(Adw.ViewSwitcherPolicy.NARROW)
        header.set_title_widget(switcher)

        # Icône de mise à jour + version en haut à droite
        self.update_icon_button = Gtk.Button.new_from_icon_name("software-update-available-symbolic")
        self.update_icon_button.set_tooltip_text(f"Rechercher des mises à jour — version {__version__}")
        self.update_icon_button.add_css_class("flat")
        self.update_icon_button.add_css_class("update-icon-button")
        self.update_icon_button.connect("clicked", self._on_update_icon_clicked)
        header.pack_end(self.update_icon_button)
        self.version_label = make_label(f"v{__version__}", css=("version-label",))
        self.version_label.set_valign(Gtk.Align.CENTER)
        self.version_label.set_tooltip_text(f"{__app_name__} {__version__}")
        header.pack_end(self.version_label)

        # Bandeau de mise à jour
        self.update_bar = self._build_update_bar()
        self.update_revealer = Gtk.Revealer()
        self.update_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.update_revealer.set_child(self.update_bar)
        self.update_revealer.set_reveal_child(False)

        self.toast_overlay = Adw.ToastOverlay()
        self.toast_overlay.set_child(self.view_stack)

        self.main_toolbar = Adw.ToolbarView()
        self.main_toolbar.add_top_bar(header)
        self.main_toolbar.add_top_bar(self.update_revealer)
        self.main_toolbar.set_content(self.toast_overlay)

        # Pile principale : onglets, journal des modifications et à propos dans la même fenêtre
        self.content_stack = Gtk.Stack()
        self.content_stack.set_vexpand(True)
        self.content_stack.set_hexpand(True)
        self.content_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.content_stack.set_transition_duration(140)
        self.content_stack.add_named(self.main_toolbar, "main")
        self.content_stack.add_named(self._build_changelog_page(), "changelog")
        self.content_stack.add_named(self._build_about_page(), "about")
        self.item_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.item_container.set_vexpand(True)
        self.item_container.set_hexpand(True)
        self.content_stack.add_named(self.item_container, "item")
        self.set_content(self.content_stack)

        self.connect("close-request", self._on_close_request)

        # Mise à jour automatique au démarrage
        GLib.timeout_add(AUTO_CHECK_DELAY_MS, self._auto_check_updates)
        GLib.timeout_add_seconds(CHECK_INTERVAL_SECONDS, self._periodic_check)

        self.journal.append(f"{__app_name__} {__version__} démarré.")
        self.journal.append(f"Dossier d'installation : {self.paths.data_dir}")

    # -- construction de l'interface ---------------------------------------
    def client_for(self, category: Any) -> Any:
        """Client réseau adapté à la source de la catégorie (gnome-look.org ou extensions.gnome.org)."""
        return self.ego_client if getattr(category, "source", "ocs") == "ego" else self.client

    def client_for_item(self, item: dict[str, Any]) -> Any:
        return self.ego_client if item.get("_source") == "ego" else self.client

    def gnome_shell_version(self) -> str:
        """Version majeure de GNOME Shell (chaîne vide si inconnue)."""
        if self._gnome_version is None:
            try:
                self._gnome_version = api.detect_gnome_shell_version()
            except Exception:  # noqa: BLE001 - version facultative
                self._gnome_version = ""
        return self._gnome_version

    def _load_css(self) -> None:
        css_path = Path(__file__).resolve().parent.parent / "style.css"
        if not css_path.is_file():
            return
        try:
            provider = Gtk.CssProvider()
            provider.load_from_path(str(css_path))
            display = Gdk.Display.get_default()
            if display is not None:
                Gtk.StyleContext.add_provider_for_display(
                    display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
        except GLib.Error:
            pass

    def _build_menu_button(self) -> Gtk.MenuButton:
        menu = Gio.Menu()
        section1 = Gio.Menu()
        section1.append(str(tr("Rechercher des mises à jour")), "app.check-updates")
        section1.append(str(tr("Mises à jour automatiques")), "app.auto-update")
        section1.append(str(tr("Redémarrer automatiquement")), "app.auto-restart")
        menu.append_section(None, section1)
        section2 = Gio.Menu()
        section2.append(str(tr("Installer un fichier local…")), "app.install-local")
        section2.append(str(tr("Paramètres")), "app.settings")
        section2.append(str(tr("Journal des modifications")), "app.changelog")
        section2.append(str(tr("À propos")), "app.about")
        section2.append(str(tr("Désinstaller l'application…")), "app.uninstall")
        section2.append(str(tr("Quitter")), "app.quit")
        menu.append_section(None, section2)
        button = Gtk.MenuButton()
        button.set_icon_name("open-menu-symbolic")
        button.set_menu_model(menu)
        button.set_tooltip_text(tr("Menu principal"))
        button.add_css_class("flat")
        return button

    def _build_subpage(self, title: str, content: Gtk.Widget) -> Adw.ToolbarView:
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        back_button = make_button("Retour", "go-previous-symbolic", css=("flat",))
        back_button.set_tooltip_text(tr("Retour à l'application"))
        back_button.connect("clicked", lambda *_: self.show_main_page())
        header.pack_start(back_button)
        header.set_title_widget(Adw.WindowTitle(title=title, subtitle=f"{__app_name__} {__version__}"))
        toolbar.add_top_bar(header)
        toolbar.set_content(content)
        return toolbar

    def _build_changelog_page(self) -> Adw.ToolbarView:
        return self._build_subpage("Journal des modifications", build_changelog_content())

    def _build_about_page(self) -> Adw.ToolbarView:
        return self._build_subpage("À propos", build_about_content())

    def show_main_page(self) -> None:
        self.content_stack.set_visible_child_name("main")

    def _build_update_bar(self) -> Gtk.Box:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        bar.add_css_class("update-bar")
        bar.set_margin_top(8)
        bar.set_margin_bottom(8)
        bar.set_margin_start(14)
        bar.set_margin_end(14)
        icon = Gtk.Image.new_from_icon_name("software-update-available-symbolic")
        icon.set_valign(Gtk.Align.CENTER)
        bar.append(icon)
        self.update_label = make_label("", css=("heading",), ellipsize="end")
        self.update_label.set_hexpand(True)
        self.update_label.set_valign(Gtk.Align.CENTER)
        bar.append(self.update_label)
        self.update_progress = Gtk.ProgressBar()
        self.update_progress.set_size_request(170, -1)
        self.update_progress.set_valign(Gtk.Align.CENTER)
        self.update_progress.set_visible(False)
        bar.append(self.update_progress)
        self.update_spinner = Gtk.Spinner()
        self.update_spinner.set_valign(Gtk.Align.CENTER)
        self.update_spinner.set_visible(False)
        bar.append(self.update_spinner)
        self.update_button = make_button("Installer", "folder-download-symbolic", css=("suggested-action", "pill"))
        self.update_button.set_valign(Gtk.Align.CENTER)
        self.update_button.connect("clicked", self._on_update_button_clicked)
        self.update_button.set_visible(False)
        bar.append(self.update_button)
        return bar

    def _build_terminal_page(self) -> tuple[Gtk.Box, JournalView, TerminalWidget]:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.add_css_class("terminal-page")

        # En-tête du journal des opérations
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar.set_margin_top(10)
        bar.set_margin_bottom(6)
        bar.set_margin_start(12)
        bar.set_margin_end(12)
        title = make_label("Journal des opérations", css=("heading",))
        bar.append(title)
        self.journal_filter = Gtk.SearchEntry()
        self.journal_filter.set_placeholder_text(str(tr("Filtrer le journal…")))
        self.journal_filter.set_hexpand(True)
        self.journal_filter.set_tooltip_text(str(tr("Afficher seulement les lignes qui contiennent ce texte")))
        bar.append(self.journal_filter)
        copy_button = make_button("Copier", "edit-copy-symbolic", css=("flat",))
        copy_button.set_tooltip_text(str(tr("Copier tout le journal dans le presse-papiers")))
        bar.append(copy_button)
        clear_button = make_button("Effacer", "edit-clear-symbolic", css=("flat",))
        clear_button.set_tooltip_text(str(tr("Effacer le journal")))
        bar.append(clear_button)
        box.append(bar)

        journal = JournalView()
        journal.set_vexpand(False)
        journal.set_min_content_height(150)
        journal.set_max_content_height(-1)
        self.journal_filter.connect("search-changed", lambda entry: journal.set_filter(entry.get_text()))

        def on_copy(*_args) -> None:
            if journal.copy_all():
                self.toast("Journal copié dans le presse-papiers")
            else:
                self.toast("Copie impossible")

        copy_button.connect("clicked", on_copy)
        clear_button.connect("clicked", lambda *_: journal.clear())

        # En-tête du terminal
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tbar.add_css_class("terminal-header")
        tbar.set_margin_top(8)
        tbar.set_margin_bottom(8)
        tbar.set_margin_start(12)
        tbar.set_margin_end(12)
        tlabel = make_label("Terminal intégré", css=("heading",))
        tbar.append(tlabel)
        self.terminal_hint = make_label("", css=("dim-label", "caption"), ellipsize="end")
        self.terminal_hint.set_hexpand(True)
        self.terminal_hint.set_valign(Gtk.Align.CENTER)
        tbar.append(self.terminal_hint)
        clear_terminal_button = make_button("Effacer", "edit-clear-symbolic", css=("flat",))
        clear_terminal_button.set_tooltip_text(str(tr("Effacer l'écran du terminal")))
        tbar.append(clear_terminal_button)
        restart_button = make_button("Relancer le shell", "view-refresh-symbolic", css=("flat",))
        restart_button.set_tooltip_text(str(tr("Fermer et relancer le shell dans ce terminal")))
        tbar.append(restart_button)

        terminal = TerminalWidget()
        clear_terminal_button.connect("clicked", lambda *_: terminal.clear())
        restart_button.connect("clicked", lambda *_: self.restart_terminal())
        self.terminal_hint.set_text(
            f"Shell : {terminal.shell_name} · "
            + ("VTE (couleurs et sélection complètes)" if terminal.using_vte else "terminal de secours PTY (installez vte291-gtk4 pour VTE)")
        )
        terminal_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        terminal_box.set_vexpand(True)
        terminal_box.set_hexpand(True)
        terminal_box.append(tbar)
        terminal_box.append(terminal)

        paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        paned.set_vexpand(True)
        paned.set_hexpand(True)
        paned.set_wide_handle(True)
        paned.set_start_child(journal)
        paned.set_end_child(terminal_box)
        paned.set_resize_start_child(False)
        paned.set_resize_end_child(True)
        paned.set_shrink_start_child(False)
        paned.set_shrink_end_child(False)
        paned.set_position(230)
        box.append(paned)
        return box, journal, terminal

    def restart_terminal(self) -> None:
        """Relance le shell du terminal intégré."""
        try:
            self.terminal.restart()
            self.journal.append(f"Terminal relancé ({self.terminal.shell_name}).")
        except Exception as exc:  # noqa: BLE001 - message à l'utilisateur
            self.toast(str(exc) or "Relance du terminal impossible.")

    def append_command(self, command: str) -> None:
        """Ajoute une ligne de commande (préfixée « $ ») au journal."""
        if hasattr(self.journal, "append_command"):
            self.journal.append_command(command)
        else:  # pragma: no cover - ancien JournalView
            self.journal.append(f"$ {command}")

    # -- interactions -------------------------------------------------------
    def _on_view_changed(self, *_args) -> None:
        name = self.view_stack.get_visible_child_name()
        if name == "installed":
            self.installed_page.refresh()
        elif name == "config":
            self.config_page.refresh()
        elif name == "downloads":
            self.downloads_page.refresh()
        elif name == "terminal":
            self.terminal.grab_focus_terminal()

    def _on_close_request(self, *_args) -> bool:
        self.terminal.close()
        return False

    def toast(self, message: str) -> None:
        toast = Adw.Toast(title=message)
        toast.set_timeout(4)
        self.toast_overlay.add_toast(toast)

    def on_item_changed(self) -> None:
        self.installed_page.refresh()
        self.config_page.refresh()
        self.browse_page.update_installed_state()

    def restart_application(self) -> bool:
        """Relance l'application (utilisé après un changement de langue ou une mise à jour)."""
        try:
            from .. import updater

            updater.restart_app(self._restart_root)
        except Exception as exc:  # noqa: BLE001 - message à l'utilisateur
            self.toast(str(exc) or "Redémarrage impossible.")
        return False

    # -- points de restauration automatiques --------------------------------
    def snapshot_auto(self, reason: str, *, include_items: bool = False) -> str:
        """Crée un point de restauration automatique (synchrone, utilisable dans un thread)."""
        if not self.config.auto_snapshot:
            return ""
        try:
            path = presets.save_auto_snapshot(self.paths, self.manifest, self.config, reason, include_items=include_items)
            GLib.idle_add(self.journal.append, f"Point de restauration créé avant : {reason}.")
            return str(path)
        except Exception as exc:  # noqa: BLE001 - facultatif
            GLib.idle_add(self.journal.append, f"Point de restauration impossible : {exc}")
            return ""

    def say(self, message: str) -> None:
        """Ajoute une ligne au journal depuis n'importe quel thread."""
        GLib.idle_add(self.journal.append, message)

    def rollback_last_change(self) -> None:
        """Restaure le dernier point de restauration automatique (annulation en un clic)."""
        snapshot = presets.latest_auto_snapshot(self.paths)
        if snapshot is None:
            self.toast("Aucun point de restauration disponible.")
            return
        self.journal.append(
            f"Retour en arrière vers l'état du {str(snapshot.get('created_at') or '')[:19].replace('T', ' ')} "
            f"({snapshot.get('reason') or 'modification'})…"
        )
        paths = self.paths
        manifest = self.manifest
        config = self.config

        def work():
            return presets.restore_auto_snapshot(paths, manifest, config, snapshot.get("_path"))

        def done(result):
            ok = getattr(result, "ok", True)
            message = getattr(result, "message", "") or "État précédent restauré."
            self.on_item_changed()
            self.apply_decoration_layout()
            self.config_page.refresh_current()
            self.journal.append(message if ok else f"ERREUR : {message}")
            self.toast(message)

        def error(exc: Exception):
            message = str(exc) or "Retour en arrière impossible."
            self.journal.append(f"ERREUR : {message}")
            self.toast(message)

        run_async(work, done, error)

    # -- installation locale -------------------------------------------------
    def install_local_file_dialog(self) -> None:
        """Demande une archive locale (.zip, .tar, .tar.zst…) puis l'installe."""
        dialog = Gtk.FileDialog()
        dialog.set_title(str(tr("Installer un fichier local")))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        all_filter = Gtk.FileFilter()
        all_filter.set_name("Archives de thèmes (*.zip, *.tar.xz, *.tar.gz, *.tar.zst)")
        for pattern in ("*.zip", "*.tar", "*.tar.xz", "*.txz", "*.tar.gz", "*.tgz", "*.tar.bz2", "*.tar.zst", "*.tzst"):
            all_filter.add_pattern(pattern)
        filters.append(all_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(all_filter)

        def on_done(dlg, result) -> None:
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return
            if gfile is None or not gfile.get_path():
                return
            self.install_local_archive(gfile.get_path())

        dialog.open(self, None, on_done)

    def install_local_archive(self, path: str, kind: str = "") -> None:
        """Installe une archive locale et crée un point de restauration avant."""
        self.journal.append(f"Installation du fichier local {path}…")
        paths = self.paths
        manifest = self.manifest

        def work():
            if self.config.auto_snapshot:
                try:
                    presets.save_auto_snapshot(paths, manifest, self.config, "installation d'un fichier local")
                except Exception:  # noqa: BLE001 - facultatif
                    pass
            return installer.install_local_file(path, paths=paths, manifest=manifest, kind=kind)

        def done(entry):
            self.journal.append(
                f"« {entry.name} » installé depuis un fichier local ({entry.file_count} fichiers) : {', '.join(entry.paths)}"
            )
            self.toast(f"« {entry.name} » installé")
            self.on_item_changed()
            self.downloads_page.refresh()

        def error(exc: Exception):
            message = str(exc) or "Installation impossible."
            self.journal.append(f"ERREUR : {message}")
            self.toast(message)

        run_async(work, done, error)

    def open_folder(self, kind: str) -> None:
        """Ouvre le dossier de destination GNOME correspondant à la catégorie."""
        try:
            target = self.paths.target_dir(kind)
        except ValueError:
            return
        self.open_path(target)

    def open_path(self, target: Path) -> None:
        try:
            target.mkdir(parents=True, exist_ok=True)
            uri = target.resolve().as_uri()
            try:
                Gio.AppInfo.launch_default_for_uri(uri, None)
            except GLib.Error:
                subprocess.Popen(["xdg-open", str(target)])
            self.journal.append(f"Dossier ouvert : {target}")
        except Exception as exc:  # noqa: BLE001 - message à l'utilisateur
            message = f"Impossible d'ouvrir le dossier : {exc}"
            self.journal.append(f"ERREUR : {message}")
            self.toast(message)

    def open_config_for(self, kind: str, target: Any) -> None:
        """Ouvre la page Configurer et sélectionne l'élément demandé (FoundItem, nom ou chemin)."""
        self.show_main_page()
        self.config_page.refresh()
        self.config_page.request_select(kind, target)
        self.view_stack.set_visible_child_name("config")

    # -- fiche détaillée (pleine page ou popup) -----------------------------
    def open_item_detail(self, item: dict[str, Any], kind: str) -> None:
        """Ouvre la fiche d'un élément selon le mode choisi dans les paramètres."""
        if self.config.detail_view == "popup":
            dialog = ItemDialog(self, item, kind)
            dialog.present(self)
            return
        self._clear_item_page()
        view = ItemView(self, item, kind, on_back=self.show_main_page)
        self.item_container.append(view)
        self.content_stack.set_visible_child_name("item")

    def _clear_item_page(self) -> None:
        while True:
            child = self.item_container.get_first_child()
            if child is None:
                break
            self.item_container.remove(child)

    # -- apparence de l'application ----------------------------------------
    def apply_decoration_layout(self) -> None:
        """Applique les boutons de la barre de titre choisis dans les paramètres."""
        settings = Gtk.Settings.get_default()
        if settings is None:
            return
        try:
            settings.set_property("gtk-decoration-layout", self.config.decoration_layout())
        except (TypeError, GLib.Error):
            pass

    def save_config(self) -> None:
        self.config.save(self.paths)
        self.apply_decoration_layout()

    def set_auto_update(self, enabled: bool) -> None:
        self.config.auto_update = enabled
        self.config.save(self.paths)
        self.journal.append(f"Mises à jour automatiques : {'activées' if enabled else 'désactivées'}.")
        self.toast(f"Mises à jour automatiques {'activées' if enabled else 'désactivées'}")

    def set_auto_restart(self, enabled: bool) -> None:
        self.config.auto_restart = enabled
        self.config.save(self.paths)
        self.journal.append(f"Redémarrage automatique : {'activé' if enabled else 'désactivé'}.")
        self.toast(f"Redémarrage automatique {'activé' if enabled else 'désactivé'}")

    def open_settings(self) -> None:
        self.show_main_page()
        self.view_stack.set_visible_child_name("config")
        self.config_page.show_kind("settings")

    def open_changelog(self) -> None:
        self.content_stack.set_visible_child_name("changelog")

    def confirm_uninstall_application(self) -> None:
        """Demande confirmation puis désinstalle proprement l'application."""
        dialog = Adw.AlertDialog(
            heading=str(tr("Désinstaller Fedora Theme Studio ?")),
            body=str(
                tr(
                    "L'application, son lanceur, son icône et ses fichiers seront supprimés. "
                    "Vos thèmes, icônes, curseurs, fonds d'écran et extensions installés sont conservés."
                )
            ),
        )
        dialog.add_response("cancel", str(tr("Annuler")))
        dialog.add_response("uninstall", str(tr("Désinstaller")))
        dialog.set_response_appearance("uninstall", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")
        remove_config = Gtk.CheckButton(label=str(tr("Supprimer aussi les presets et réglages de l'application")))
        remove_config.set_margin_top(8)
        dialog.set_extra_child(remove_config)

        def on_response(_dialog, response: str) -> None:
            if response != "uninstall":
                return
            self._uninstall_application(remove_config=remove_config.get_active())

        dialog.connect("response", on_response)
        dialog.present(self)

    def _uninstall_application(self, *, remove_config: bool = False) -> None:
        running_installed = False
        root = updater.current_app_root()
        if root is not None:
            try:
                running_installed = root.resolve() == updater.default_install_root().resolve()
            except OSError:
                running_installed = False
        try:
            removed = updater.uninstall_application(remove_config=remove_config)
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or "Échec de la désinstallation."
            self.journal.append(f"ERREUR de désinstallation : {message}")
            self.toast(f"Échec de la désinstallation : {message}")
            return
        for path in removed:
            self.journal.append(f"Supprimé : {path}")
        self.journal.append("Fedora Theme Studio désinstallé. Vos thèmes et réglages GNOME sont conservés.")
        self.toast(str(tr("Fedora Theme Studio est désinstallé.")))
        if running_installed:
            GLib.timeout_add(700, self._quit_after_uninstall)

    def _quit_after_uninstall(self) -> bool:
        self.app.quit()
        return False

    def open_about(self) -> None:
        self.content_stack.set_visible_child_name("about")

    def _on_update_icon_clicked(self, *_args) -> None:
        if self._updating:
            return
        if self._restart_root is not None:
            self._restart_now(self._restart_root)
            return
        if self._pending_release is not None:
            self.start_update(self._pending_release)
            return
        self.check_updates(manual=True)

    # -- mises à jour -------------------------------------------------------
    def _auto_check_updates(self) -> bool:
        if self._auto_check_done:
            return False
        self._auto_check_done = True
        self.check_updates(manual=False)
        return False

    def _periodic_check(self) -> bool:
        if not self._updating:
            self.check_updates(manual=False)
        return True

    def check_updates(self, manual: bool = False) -> None:
        if self._checking_update or self._updating:
            return
        self._checking_update = True
        if manual:
            self.toast("Recherche de mises à jour…")
            self.journal.append(f"Recherche de mises à jour sur GitHub ({GITHUB_REPO})…")

        def work():
            return updater.check_for_update(cache_dir=self.paths.cache_dir, use_cache=not manual)

        run_async(work, lambda info: self._on_update_checked(info, manual), lambda exc: self._on_update_check_error(exc, manual))

    def _on_update_checked(self, info: updater.ReleaseInfo | None, manual: bool) -> None:
        self._checking_update = False
        if info is None:
            self.update_icon_button.remove_css_class("update-available")
            self.update_icon_button.set_tooltip_text(f"Aucune mise à jour — version {__version__}")
            if manual:
                self.toast(f"Vous utilisez la dernière version ({__version__}).")
                self.journal.append(f"Aucune mise à jour disponible (version {__version__}).")
            return
        self.journal.append(f"Mise à jour {info.version} disponible (version actuelle {__version__}).")
        if self.config.auto_update:
            self.start_update(info)
        else:
            self._show_update_available(info)

    def _on_update_check_error(self, error: Exception, manual: bool) -> None:
        self._checking_update = False
        message = str(error) or "Recherche de mise à jour impossible."
        self.journal.append(f"Mise à jour : {message}")
        if manual:
            self.toast(message)

    def _show_update_available(self, info: updater.ReleaseInfo) -> None:
        self._pending_release = info
        self._update_error = ""
        self.update_icon_button.add_css_class("update-available")
        self.update_icon_button.set_tooltip_text(f"Mettre à jour vers {info.version}")
        self.update_label.set_text(f"Mise à jour {info.version} disponible")
        self._show_spinner(False)
        self.update_progress.set_visible(False)
        set_button_label(self.update_button, "Installer la mise à jour")
        self.update_button.set_sensitive(True)
        self.update_button.set_visible(True)
        self.update_revealer.set_reveal_child(True)

    def _on_update_button_clicked(self, *_args) -> None:
        if self._updating:
            return
        if self._restart_root is not None:
            self._restart_now(self._restart_root)
            return
        if self._pending_release is not None:
            self.start_update(self._pending_release)

    def start_update(self, info: updater.ReleaseInfo) -> None:
        if self._updating:
            return
        self._updating = True
        self._pending_release = info
        self._restart_root = None
        self._update_error = ""
        self.update_icon_button.add_css_class("update-available")
        self.update_icon_button.set_tooltip_text(f"Installation de la mise à jour {info.version}…")
        self.update_label.set_text(f"Installation de la mise à jour {info.version}…")
        self.update_button.set_visible(False)
        self.update_progress.set_fraction(0.0)
        self.update_progress.set_visible(True)
        self._show_spinner(True)
        self.update_revealer.set_reveal_child(True)
        updates_dir = self.paths.cache_dir / "updates"

        def report(fraction: float, message: str) -> None:
            GLib.idle_add(self._set_update_progress, fraction, message)

        if updater.is_rpm_install():
            # Installation par paquet RPM système : dnf (ou rpm-ostree sur système immuable).
            rpm_label = info.rpm_name or f"fedora-theme-studio-{info.version}.rpm"
            self.journal.append(f"Téléchargement du paquet RPM de la mise à jour {info.version} ({rpm_label})…")

            def work_rpm() -> tuple[str, Path]:
                rpm_file = updater.download_rpm_update(info, updates_dir, progress=report)
                report(0.0, "Installation du paquet RPM (autorisation requise)…")
                mode = updater.install_rpm_update(rpm_file, progress=report)
                return mode, rpm_file

            run_async(work_rpm, self._on_rpm_update_installed, self._on_update_failed)
            return

        self.journal.append(f"Téléchargement de la mise à jour {info.version} ({info.asset_name})…")
        install_root = updater.default_install_root()

        def work() -> Path:
            archive = updater.download_update(info, updates_dir, progress=report)
            report(0.0, "Extraction et installation…")
            return updater.apply_update(archive, install_root, progress=report)

        run_async(work, self._on_update_installed, self._on_update_failed)

    def _on_rpm_update_installed(self, result: tuple[str, Path]) -> None:
        mode, rpm_file = result
        version = self._pending_release.version if self._pending_release else ""
        if mode == "reboot":
            self._updating = False
            self._show_spinner(False)
            self.update_progress.set_fraction(1.0)
            self.update_label.set_text("Mise à jour installée — redémarrez le système")
            self.update_icon_button.remove_css_class("update-available")
            self.update_icon_button.set_tooltip_text(f"Mise à jour {version} installée — redémarrage du système requis")
            self.update_button.set_visible(False)
            self._pending_release = None
            self._restart_root = None
            self.journal.append(
                f"Paquet RPM {rpm_file.name} installé par rpm-ostree. Redémarrez le système pour utiliser la version {version}."
            )
            self.toast("Mise à jour installée. Redémarrez le système.")
            return
        self.journal.append(f"Paquet RPM {rpm_file.name} installé par dnf.")
        root = updater.current_app_root() or updater.RPM_INSTALL_ROOT
        self._on_update_installed(root)

    def _show_spinner(self, visible: bool) -> None:
        self.update_spinner.set_visible(visible)
        if visible:
            self.update_spinner.start()
        else:
            self.update_spinner.stop()

    def _set_update_progress(self, fraction: float, message: str) -> bool:
        if message:
            self.update_label.set_text(message)
        if fraction is not None and fraction >= 0:
            self.update_progress.set_fraction(max(0.0, min(1.0, fraction)))
        return False

    def _on_update_installed(self, root: Path) -> None:
        self._updating = False
        self._show_spinner(False)
        self.update_progress.set_fraction(1.0)
        self.update_label.set_text("Mise à jour installée")
        self.update_icon_button.set_tooltip_text(tr("Mise à jour installée — redémarrage"))
        self.journal.append(f"Mise à jour {self._pending_release.version if self._pending_release else ''} installée dans {root}.")
        if self.config.auto_restart:
            self.update_label.set_text("Mise à jour installée — redémarrage…")
            self.journal.append("Redémarrage automatique de l'application…")
            GLib.timeout_add(500, self._restart_now, root)
        else:
            set_button_label(self.update_button, "Redémarrer")
            self.update_button.set_sensitive(True)
            self.update_button.set_visible(True)
            self._pending_release = None
            self._restart_root = root
            self.toast("Mise à jour installée. Redémarrage requis.")

    def _restart_now(self, root: Path) -> bool:
        try:
            updater.restart_app(root)
        except Exception as exc:  # noqa: BLE001
            self._on_update_failed(exc)
        return False

    def _on_update_failed(self, error: Exception) -> None:
        self._updating = False
        message = str(error) or "Échec de la mise à jour."
        self._update_error = message
        self.update_icon_button.remove_css_class("update-available")
        self.update_icon_button.set_tooltip_text(f"Rechercher des mises à jour — version {__version__}")
        self._show_spinner(False)
        self.update_progress.set_visible(False)
        self.update_label.set_text(f"Échec de la mise à jour : {message}")
        set_button_label(self.update_button, "Réessayer")
        self.update_button.set_sensitive(True)
        self.update_button.set_visible(True)
        self._restart_root = None
        self.update_revealer.set_reveal_child(True)
        self.journal.append(f"ERREUR de mise à jour : {message}")
        self.toast(f"Échec de la mise à jour : {message}")
