"""Page « Téléchargements » : file d'attente, barres de progression et archives conservées."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..api import format_size  # noqa: E402
from ..config import KIND_ICONS, KIND_LABELS  # noqa: E402
from ..downloads import DownloadManager, DownloadTask  # noqa: E402
from ..i18n import tr  # noqa: E402
from .widgets import make_button, make_label, run_async, set_button_label  # noqa: E402


def _size_text(size_kb: Any) -> str:
    try:
        value = int(size_kb or 0)
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        return ""
    text = format_size(value)
    return "" if "inconnue" in text else text


def _bytes_text(size: Any) -> str:
    """Formate un nombre exact d'octets (évite « taille inconnue » pour les petits fichiers)."""
    try:
        value = int(size or 0)
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        return "0 o"
    if value >= 1024 ** 3:
        return f"{value / 1024 ** 3:.1f} Go"
    if value >= 1024 ** 2:
        return f"{value / 1024 ** 2:.1f} Mo"
    if value >= 1024:
        return f"{value / 1024:.1f} Ko"
    return f"{value} o"


class _TaskRow(Gtk.ListBoxRow):
    """Ligne d'un élément dans la file de téléchargement (nom, fichier, barre, actions)."""

    def __init__(self, page: "DownloadsPage", task: DownloadTask) -> None:
        super().__init__()
        self.page = page
        self.key = task.key
        self.set_activatable(False)
        self.set_selectable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(12)
        box.set_margin_end(12)

        self.icon_box = Gtk.CenterBox()
        self.icon_box.set_size_request(40, 40)
        self.icon_box.add_css_class("installed-icon")
        self.icon_box.set_valign(Gtk.Align.CENTER)
        self.icon = Gtk.Image.new_from_icon_name(KIND_ICONS.get(task.kind, "folder-download-symbolic"))
        self.icon.set_pixel_size(20)
        self.icon_box.set_center_widget(self.icon)
        box.append(self.icon_box)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        texts.set_hexpand(True)
        texts.set_valign(Gtk.Align.CENTER)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.name_label = make_label(task.name, css=("config-row-title",), ellipsize="end")
        self.name_label.set_hexpand(True)
        head.append(self.name_label)
        self.status_badge = make_label("", css=("count-pill", "caption"))
        self.status_badge.set_valign(Gtk.Align.CENTER)
        head.append(self.status_badge)
        texts.append(head)

        self.detail_label = make_label("", css=("dim-label", "caption"), ellipsize="end")
        texts.append(self.detail_label)

        self.progress = Gtk.ProgressBar()
        self.progress.set_show_text(True)
        self.progress.set_hexpand(True)
        self.progress.add_css_class("download-progress")
        texts.append(self.progress)
        box.append(texts)

        self.install_button = make_button("Installer", "folder-download-symbolic", css=("suggested-action", "pill"))
        self.install_button.set_valign(Gtk.Align.CENTER)
        self.install_button.connect("clicked", lambda *_: self.page.install_task(self.key))
        box.append(self.install_button)

        self.retry_button = make_button("", "view-refresh-symbolic", css=("flat",))
        self.retry_button.set_tooltip_text(tr("Réessayer le téléchargement"))
        self.retry_button.set_valign(Gtk.Align.CENTER)
        self.retry_button.connect("clicked", lambda *_: self.page.retry_task(self.key))
        box.append(self.retry_button)

        self.remove_button = make_button("", "user-trash-symbolic", css=("flat",))
        self.remove_button.set_tooltip_text(tr("Retirer de la file"))
        self.remove_button.set_valign(Gtk.Align.CENTER)
        self.remove_button.connect("clicked", lambda *_: self.page.remove_task(self.key))
        box.append(self.remove_button)

        self.set_child(box)
        self.update(task)

    def update(self, task: DownloadTask) -> None:
        self.icon.set_from_icon_name(KIND_ICONS.get(task.kind, "folder-download-symbolic"))
        self.name_label.set_text(task.name)
        parts: list[str] = [str(tr(KIND_LABELS.get(task.kind, task.kind)))]
        if task.download_name:
            parts.append(task.download_name)
        size = _size_text(task.size_kb)
        if size:
            parts.append(size)
        if task.installed:
            parts.append("Installé")
        self.detail_label.set_text("  ·  ".join(parts))
        self.detail_label.set_tooltip_text(task.archive or task.message or "")

        status = task.status
        if status == "queued":
            badge = "En attente"
            self.progress.set_fraction(0.0)
            self.progress.set_text(task.message or "En attente")
            self.progress.remove_css_class("dl-error")
            self.progress.remove_css_class("dl-done")
        elif status == "downloading":
            badge = "Téléchargement"
            fraction = max(0.0, min(1.0, task.progress))
            self.progress.set_fraction(fraction)
            self.progress.set_text(f"{int(round(fraction * 100))} %")
            self.progress.remove_css_class("dl-error")
            self.progress.remove_css_class("dl-done")
        elif status == "done":
            badge = "Installé" if task.installed else "Téléchargé"
            self.progress.set_fraction(1.0)
            self.progress.set_text("Installé" if task.installed else "100 % — Téléchargé")
            self.progress.remove_css_class("dl-error")
            self.progress.add_css_class("dl-done")
        else:
            badge = "Erreur"
            self.progress.set_fraction(1.0)
            self.progress.set_text(task.message or "Échec du téléchargement")
            self.progress.add_css_class("dl-error")
            self.progress.remove_css_class("dl-done")
        self.status_badge.set_text(str(tr(badge)) if badge in {"En attente", "Installé"} else badge)

        can_install = status == "done" and not task.installed
        self.install_button.set_visible(can_install)
        self.install_button.set_sensitive(can_install and not self.page._busy_keys.get(self.key, False))
        self.install_button.set_tooltip_text("Installer depuis l'archive conservée")
        self.retry_button.set_visible(status == "error")
        self.remove_button.set_sensitive(status != "downloading")
        self.remove_button.set_tooltip_text(
            "Téléchargement en cours : attendez la fin" if status == "downloading" else tr("Retirer de la file")
        )


class DownloadsPage(Gtk.Box):
    """File d'attente de téléchargement avec progression visuelle et archives par catégorie."""

    def __init__(self, window: Any) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.window = window
        self.manager: DownloadManager = window.download_manager
        self._rows: dict[str, _TaskRow] = {}
        self._busy_keys: dict[str, bool] = {}
        self._refresh_source = 0
        self._alive = True
        self.connect("destroy", self._on_destroy)
        self.manager.add_listener(self._listener_from_thread)
        self._auto_install_syncing = False

        # Barre supérieure : titre + actions de la file
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top.set_margin_top(12)
        top.set_margin_bottom(8)
        top.set_margin_start(14)
        top.set_margin_end(14)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_hexpand(True)
        titles.append(make_label("Téléchargements", css=("title-2",)))
        self.summary_label = make_label("", css=("dim-label", "caption"), wrap=True)
        titles.append(self.summary_label)
        top.append(titles)
        self.start_all_button = make_button("Tout télécharger", "folder-download-symbolic", css=("suggested-action", "pill"))
        self.start_all_button.set_valign(Gtk.Align.CENTER)
        self.start_all_button.connect("clicked", lambda *_: self.start_all())
        top.append(self.start_all_button)
        self.install_all_button = make_button("Installer les téléchargés", "emblem-ok-symbolic", css=("pill",))
        self.install_all_button.set_valign(Gtk.Align.CENTER)
        self.install_all_button.connect("clicked", lambda *_: self.install_all())
        top.append(self.install_all_button)
        self.clear_button = make_button("Retirer les terminés", "edit-clear-symbolic", css=("flat",))
        self.clear_button.set_valign(Gtk.Align.CENTER)
        self.clear_button.connect("clicked", lambda *_: self.clear_finished())
        top.append(self.clear_button)
        self.append(top)

        # Réglages de téléchargement et d'archivage
        options = Gtk.ListBox()
        options.set_selection_mode(Gtk.SelectionMode.NONE)
        options.add_css_class("boxed-list")
        options.set_margin_start(14)
        options.set_margin_end(14)
        options.set_margin_bottom(8)
        self.auto_install_row = Adw.SwitchRow()
        self.auto_install_row.set_title(str(tr("Installer automatiquement après téléchargement")))
        self.auto_install_row.set_subtitle(
            str(tr("Les éléments téléchargés sont installés dès que leur téléchargement est terminé."))
        )
        self.auto_install_row.connect("notify::active", self._on_auto_install_changed)
        options.append(self.auto_install_row)
        archives_row = Adw.ActionRow()
        archives_row.set_title(str(tr("Archives conservées par catégorie")))
        archives_row.set_subtitle("")
        archives_row.set_subtitle_selectable(True)
        self.archives_row = archives_row
        open_archives = make_button("Ouvrir le dossier", "folder-open-symbolic", css=("pill",))
        open_archives.set_valign(Gtk.Align.CENTER)
        open_archives.connect("clicked", lambda *_: self.window.open_path(self.window.paths.archives_dir))
        archives_row.add_suffix(open_archives)
        options.append(archives_row)
        self.append(options)

        # File d'attente
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(900)
        clamp.set_margin_top(6)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(14)
        clamp.set_margin_end(14)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        content.append(make_label("File d'attente", css=("heading",)))
        self.empty_label = make_label(
            "Aucun élément dans la file. Ouvrez la fiche d'un thème et cliquez sur « Ajouter à la file » pour télécharger plusieurs fichiers d'affilée.",
            css=("dim-label",),
            wrap=True,
        )
        content.append(self.empty_label)
        self.queue_list = Gtk.ListBox()
        self.queue_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.queue_list.add_css_class("boxed-list")
        self.queue_list.add_css_class("downloads-list")
        content.append(self.queue_list)

        # Archives conservées
        content.append(make_label("Archives conservées", css=("heading",)))
        self.archives_empty = make_label(
            "Aucune archive conservée pour le moment. Les archives téléchargées sont rangées ici par catégorie pour être réinstallées ou sauvegardées.",
            css=("dim-label",),
            wrap=True,
        )
        content.append(self.archives_empty)
        self.archives_list = Gtk.ListBox()
        self.archives_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.archives_list.add_css_class("boxed-list")
        content.append(self.archives_list)

        clamp.set_child(content)
        scroller.set_child(clamp)
        self.append(scroller)

        self._sync_options()
        self.refresh()

    # -- écoute des événements du gestionnaire ------------------------------
    def _on_destroy(self, *_args) -> None:
        self._alive = False

    def _listener_from_thread(self, task: DownloadTask, event: str, _manager: DownloadManager) -> None:
        if not self._alive:
            return
        try:
            GLib.idle_add(self._on_task_event, task.key, event)
        except Exception:  # noqa: BLE001 - page en cours de fermeture
            pass

    def _on_task_event(self, key: str, event: str) -> bool:
        if not self._alive:
            return False
        if event in {"added", "removed", "installed"}:
            self.refresh()
            return False
        task = self.manager.get(key)
        if task is None:
            self.refresh()
            return False
        if event == "updated":
            self.refresh()
            return False
        row = self._rows.get(key)
        if row is None:
            self.refresh()
        else:
            row.update(task)
            self._update_summary()
        if event == "done":
            self.window.on_item_changed()
        return False

    # -- options ------------------------------------------------------------
    def _sync_options(self) -> None:
        self._auto_install_syncing = True
        try:
            self.auto_install_row.set_active(bool(self.window.config.auto_install_downloads))
        finally:
            self._auto_install_syncing = False

    def _on_auto_install_changed(self, row, _pspec) -> None:
        if self._auto_install_syncing:
            return
        self.window.config.auto_install_downloads = bool(row.get_active())
        self.window.save_config()
        state = "activée" if row.get_active() else "désactivée"
        self.window.journal.append(f"Installation automatique après téléchargement : {state}.")
        self.window.toast(f"Installation automatique {state}")

    # -- rafraîchissement ---------------------------------------------------
    def _schedule_refresh(self) -> None:
        if self._refresh_source:
            GLib.source_remove(self._refresh_source)
        self._refresh_source = GLib.timeout_add(120, self._do_refresh)

    def _do_refresh(self) -> bool:
        self._refresh_source = 0
        self.refresh()
        return False

    def refresh(self) -> None:
        self._sync_options()
        tasks = self.manager.tasks()
        counts = self.manager.counts()
        existing = {t.key for t in tasks}

        # Retire les lignes obsolètes ; ajoute ou met à jour les autres.
        for key in list(self._rows):
            if key not in existing:
                row = self._rows.pop(key)
                self.queue_list.remove(row)
        for task in tasks:
            row = self._rows.get(task.key)
            if row is None:
                row = _TaskRow(self, task)
                self._rows[task.key] = row
                self.queue_list.append(row)
            else:
                row.update(task)

        self.empty_label.set_visible(not tasks)
        self.queue_list.set_visible(bool(tasks))
        self._update_summary()
        self._update_archives()

    def _update_summary(self) -> None:
        counts = self.manager.counts()
        total = counts["total"]
        if total == 0:
            self.summary_label.set_text("File vide · archives rangées dans le dossier de l'application")
        else:
            parts = [f"{total} élément(s) dans la file"]
            if counts["queued"]:
                parts.append(f"{counts['queued']} en attente")
            if counts["downloading"]:
                parts.append(f"{counts['downloading']} en téléchargement ({int(round(self.manager.overall_progress() * 100))} %)")
            if counts["done"]:
                parts.append(f"{counts['done']} téléchargé(s)")
            if counts["installed"]:
                parts.append(f"{counts['installed']} installé(s)")
            if counts["error"]:
                parts.append(f"{counts['error']} en erreur")
            self.summary_label.set_text(" · ".join(parts))
        self.start_all_button.set_sensitive(counts["queued"] > 0 and not self.manager.busy)
        self.install_all_button.set_sensitive(any(t.status == "done" and not t.installed for t in self.manager.tasks()))
        self.clear_button.set_sensitive(counts["done"] + counts["error"] > 0)

    def _update_archives(self) -> None:
        archives = self.manager.stored_archives()
        while True:
            child = self.archives_list.get_first_child()
            if child is None:
                break
            self.archives_list.remove(child)
        self.archives_list.set_visible(bool(archives))
        self.archives_empty.set_visible(not archives)
        total_size = sum(int(a.get("size") or 0) for a in archives)
        root = self.manager.paths.archives_dir
        try:
            size_text = _bytes_text(total_size)
            self.archives_row.set_subtitle(f"{len(archives)} archive(s) · {size_text} · {root}")
        except Exception:  # noqa: BLE001
            pass
        if not archives:
            return
        for info in archives[:60]:
            row = Adw.ActionRow()
            row.set_title(str(info.get("name") or ""))
            kind_label = str(tr(KIND_LABELS.get(str(info.get("kind")), str(info.get("kind")))))
            row.set_subtitle(f"{kind_label} · {_bytes_text(info.get('size'))}")
            prefix = Gtk.Image.new_from_icon_name("package-x-generic-symbolic")
            prefix.set_valign(Gtk.Align.CENTER)
            row.add_prefix(prefix)
            open_button = make_button("", "folder-open-symbolic", css=("flat",))
            open_button.set_valign(Gtk.Align.CENTER)
            open_button.set_tooltip_text(str(tr("Ouvrir le dossier des archives")))
            open_button.connect("clicked", lambda *_, p=str(info.get("path") or ""): self.window.open_path(Path(p).parent))
            row.add_suffix(open_button)
            self.archives_list.append(row)

    # -- actions ------------------------------------------------------------
    def start_all(self) -> None:
        counts = self.manager.counts()
        if counts["queued"] == 0 and not self.manager.busy:
            self.window.toast("Aucun téléchargement en attente.")
            return
        self.window.journal.append(f"Téléchargement de {counts['queued']} élément(s) en attente…")
        self.manager.start_all()
        self._update_summary()

    def retry_task(self, key: str) -> None:
        if self.manager.retry(key):
            self.manager.start_one(key)
            self._update_summary()

    def remove_task(self, key: str) -> None:
        if not self.manager.remove(key):
            self.window.toast("Téléchargement en cours : attendez la fin pour le retirer.")
            return
        self.refresh()

    def clear_finished(self) -> None:
        removed = self.manager.clear_finished()
        if removed:
            self.window.toast(f"{removed} élément(s) retiré(s) de la file")
        self.refresh()

    def install_task(self, key: str) -> None:
        if self._busy_keys.get(key):
            return
        task = self.manager.get(key)
        if task is None:
            return
        self._busy_keys[key] = True
        row = self._rows.get(key)
        if row is not None:
            row.install_button.set_sensitive(False)
        self.window.journal.append(f"Installation de « {task.name} » depuis l'archive conservée…")

        def work() -> Any:
            return self.manager.install_task_sync(key)

        def done(entry: Any) -> None:
            self._busy_keys[key] = False
            name = getattr(entry, "name", task.name)
            self.window.journal.append(f"« {name} » installé depuis {getattr(entry, 'archive', '') or 'l’archive conservée'}.")
            self.window.toast(f"« {name} » installé")
            self.window.on_item_changed()
            self.refresh()

        def error(exc: Exception) -> None:
            self._busy_keys[key] = False
            message = str(exc) or "Installation impossible."
            self.window.journal.append(f"ERREUR d'installation : {message}")
            self.window.toast(message)
            self.refresh()

        run_async(work, done, error)

    def install_all(self) -> None:
        pending = [t for t in self.manager.tasks() if t.status == "done" and not t.installed]
        if not pending:
            self.window.toast("Aucun élément téléchargé à installer.")
            return
        for task in pending:
            self._busy_keys[task.key] = True
        self.window.journal.append(f"Installation de {len(pending)} élément(s) téléchargé(s)…")

        def work():
            return self.manager.install_done()

        def done(results: list[tuple[str, bool, str]]) -> None:
            for key, _ok, _msg in results:
                self._busy_keys[key] = False
            ok = sum(1 for _k, success, _m in results if success)
            fail = len(results) - ok
            message = f"{ok} élément(s) installé(s)" + (f", {fail} échec(s)" if fail else "")
            for _key, success, detail in results:
                if not success:
                    self.window.journal.append(f"ERREUR : {detail}")
            self.window.journal.append(f"Installation terminée : {message}.")
            self.window.toast(message)
            self.window.on_item_changed()
            self.refresh()

        def error(exc: Exception) -> None:
            for task in pending:
                self._busy_keys[task.key] = False
            message = str(exc) or "Installation impossible."
            self.window.journal.append(f"ERREUR : {message}")
            self.window.toast(message)
            self.refresh()

        run_async(work, done, error)
