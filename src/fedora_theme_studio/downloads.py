"""Gestionnaire de téléchargements : file d'attente, progression et archives conservées.

La file est enregistrée dans ``~/.config/fedora-theme-studio/queue.json``. Les archives
sont téléchargées dans le dossier de l'application, par catégorie
(``~/.local/share/fedora-theme-studio/archives/<catégorie>/``), puis installées depuis
ce cache sans nouveau téléchargement.
"""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import installer
from .api import EgoClient, OcsClient, item_downloads, item_id
from .config import AppConfig, AppPaths, detect_kind, sanitize_name

# Champs de l'élément conservés dans la file (données légères et sérialisables).
_KEEP_ITEM_KEYS = (
    "id",
    "name",
    "typeid",
    "xdg_type",
    "typename",
    "version",
    "summary",
    "downloads",
    "personid",
    "detailpage",
    "previewpic1",
    "_source",
    "_uuid",
)

Listener = Callable[["DownloadTask", str, "DownloadManager"], None]


class DownloadError(RuntimeError):
    """Erreur pendant un téléchargement."""


@dataclass
class DownloadTask:
    key: str
    item_id: int
    source: str  # "ocs" ou "ego"
    kind: str
    name: str
    download_name: str = ""
    version: str = ""
    size_kb: int = 0
    md5: str = ""
    status: str = "queued"  # queued, downloading, done, error
    progress: float = 0.0
    message: str = ""
    archive: str = ""
    installed: bool = False
    added_at: str = ""
    item: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.added_at:
            self.added_at = datetime.now(timezone.utc).isoformat(timespec="seconds")


def _public_item(item: dict[str, Any]) -> dict[str, Any]:
    return {key: item[key] for key in _KEEP_ITEM_KEYS if key in item and item[key] is not None}


def _pick_matching_download(downloads: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    for dl in downloads:
        if str(dl.get("name") or "") == name:
            return dl
    return None


class DownloadManager:
    """File d'attente de téléchargements avec archivage par catégorie."""

    def __init__(
        self,
        paths: AppPaths,
        config: AppConfig | None = None,
        *,
        manifest: installer.Manifest | None = None,
        ocs_client: Any = None,
        ego_client: Any = None,
    ) -> None:
        self.paths = paths
        self.config = config or AppConfig()
        self.manifest = manifest or installer.Manifest(paths.manifest_file)
        self.ocs_client = ocs_client or OcsClient()
        self.ego_client = ego_client or EgoClient()
        self.queue_file = paths.config_dir / "queue.json"
        self._tasks: list[DownloadTask] = []
        self._listeners: list[Listener] = []
        self._lock = threading.RLock()
        self._worker: threading.Thread | None = None
        self._stop = False
        self.load()

    # -- écoute -------------------------------------------------------------
    def add_listener(self, listener: Listener) -> None:
        with self._lock:
            self._listeners.append(listener)

    def _emit(self, task: DownloadTask, event: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(task, event, self)
            except Exception:  # noqa: BLE001 - un auditeur ne doit pas casser la file
                pass

    # -- persistance --------------------------------------------------------
    def load(self) -> None:
        with self._lock:
            self._tasks = []
            try:
                raw = json.loads(self.queue_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            for value in raw.get("tasks", []) if isinstance(raw, dict) else []:
                if not isinstance(value, dict):
                    continue
                try:
                    task = DownloadTask(
                        key=str(value["key"]),
                        item_id=int(value.get("item_id") or 0),
                        source=str(value.get("source") or "ocs"),
                        kind=str(value.get("kind") or "gtk"),
                        name=str(value.get("name") or "Élément"),
                        download_name=str(value.get("download_name") or ""),
                        version=str(value.get("version") or ""),
                        size_kb=int(value.get("size_kb") or 0),
                        md5=str(value.get("md5") or ""),
                        status=str(value.get("status") or "queued"),
                        progress=float(value.get("progress") or 0.0),
                        message=str(value.get("message") or ""),
                        archive=str(value.get("archive") or ""),
                        installed=bool(value.get("installed", False)),
                        added_at=str(value.get("added_at") or ""),
                        item=dict(value.get("item") or {}),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                if task.status == "downloading":
                    # Un téléchargement interrompu par la fermeture reprendra au démarrage.
                    task.status = "queued"
                    task.message = "En attente (reprise possible)"
                if task.status == "done" and task.archive and not Path(task.archive).is_file():
                    task.status = "queued"
                    task.progress = 0.0
                    task.archive = ""
                    task.message = "Archive absente : retéléchargement nécessaire"
                self._tasks.append(task)

    def save(self) -> None:
        with self._lock:
            payload = {"version": 1, "tasks": [asdict(task) for task in self._tasks]}
            try:
                self.queue_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.queue_file.with_name(self.queue_file.name + ".tmp")
                tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.queue_file)
            except OSError:
                pass

    # -- lecture ------------------------------------------------------------
    def tasks(self) -> list[DownloadTask]:
        with self._lock:
            return list(self._tasks)

    def get(self, key: str) -> DownloadTask | None:
        with self._lock:
            return next((t for t in self._tasks if t.key == key), None)

    def is_queued(self, item_id_value: int | str) -> bool:
        with self._lock:
            return any(t.item_id == int(item_id_value) for t in self._tasks)

    def counts(self) -> dict[str, int]:
        with self._lock:
            tasks = list(self._tasks)
        return {
            "total": len(tasks),
            "queued": sum(1 for t in tasks if t.status == "queued"),
            "downloading": sum(1 for t in tasks if t.status == "downloading"),
            "done": sum(1 for t in tasks if t.status == "done"),
            "installed": sum(1 for t in tasks if t.installed),
            "error": sum(1 for t in tasks if t.status == "error"),
        }

    def overall_progress(self) -> float:
        with self._lock:
            tasks = list(self._tasks)
        if not tasks:
            return 0.0
        values = [min(max(t.progress, 0.0), 1.0) for t in tasks]
        return sum(values) / len(values)

    @property
    def busy(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    # -- modification de la file ---------------------------------------------
    def _key_for(self, source: str, cid: int, download_name: str) -> str:
        return f"{source}:{cid}:{download_name}"

    def add(
        self,
        item: dict[str, Any],
        kind: str,
        download: dict[str, Any] | None = None,
        *,
        start: bool = False,
    ) -> DownloadTask:
        """Ajoute un élément (et le fichier choisi) à la file de téléchargement."""
        source = "ego" if item.get("_source") == "ego" else "ocs"
        cid = item_id(item)
        if not cid:
            raise DownloadError("Élément invalide (identifiant manquant).")
        download = download or {}
        dl_name = str(download.get("name") or "")
        key = self._key_for(source, cid, dl_name)
        with self._lock:
            existing = next((t for t in self._tasks if t.key == key), None)
            if existing is not None:
                return existing
            if download and str(download.get("price") or "0") not in {"0", ""}:
                raise DownloadError("Ce fichier est payant et ne peut pas être téléchargé automatiquement.")
            kind = detect_kind(item, kind or "gtk")
            task = DownloadTask(
                key=key,
                item_id=cid,
                source=source,
                kind=kind,
                name=str(item.get("name") or "Sans nom"),
                download_name=dl_name,
                version=str(download.get("version") or item.get("version") or ""),
                size_kb=int(download.get("size_kb") or 0),
                md5=str(download.get("md5") or "").strip().lower(),
                item=_public_item(item),
            )
            self._tasks.append(task)
            self.save()
        self._emit(task, "added")
        if start:
            self.start_all()
        return task

    def remove(self, key: str) -> bool:
        with self._lock:
            task = next((t for t in self._tasks if t.key == key), None)
            if task is None:
                return False
            if task.status == "downloading":
                return False
            self._tasks.remove(task)
            self.save()
        self._emit(task, "removed")
        return True

    def clear_finished(self) -> int:
        with self._lock:
            removed = [t for t in self._tasks if t.status in {"done", "error"}]
            self._tasks = [t for t in self._tasks if t.status not in {"done", "error"}]
            self.save()
        for task in removed:
            self._emit(task, "removed")
        return len(removed)

    def clear_all(self) -> int:
        with self._lock:
            if any(t.status == "downloading" for t in self._tasks):
                return 0
            removed = list(self._tasks)
            self._tasks = []
            self.save()
        for task in removed:
            self._emit(task, "removed")
        return len(removed)

    def retry(self, key: str) -> bool:
        with self._lock:
            task = next((t for t in self._tasks if t.key == key), None)
            if task is None or task.status != "error":
                return False
            task.status = "queued"
            task.progress = 0.0
            task.message = "En attente"
            self.save()
        self._emit(task, "updated")
        return True

    # -- résolution de l'élément ---------------------------------------------
    def _resolve(self, task: DownloadTask) -> tuple[dict[str, Any], dict[str, Any]]:
        """Retourne (élément complet, fichier à télécharger) depuis le site source."""
        stored = dict(task.item)
        if task.source == "ego":
            uuid = str(stored.get("_uuid") or (Path(task.archive).name.split(".shell-extension.zip")[0] if task.archive else ""))
            if not uuid:
                raise DownloadError("UUID d'extension introuvable.")
            full = self.ego_client.content(uuid)
        else:
            if not stored.get("downloadlink1"):
                full = self.ocs_client.content(task.item_id)
            else:
                full = stored
        downloads = item_downloads(full)
        if not downloads:
            raise DownloadError("Aucun fichier téléchargeable pour cet élément.")
        download = _pick_matching_download(downloads, task.download_name)
        if download is None:
            download = installer.pick_download(full)
        if download is None:
            raise DownloadError("Aucun fichier gratuit à télécharger.")
        return full, download

    # -- téléchargement -----------------------------------------------------
    def start_all(self) -> None:
        """Lance le téléchargement de tous les éléments en attente (dans l'ordre)."""
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            if not any(t.status == "queued" for t in self._tasks):
                return
            self._stop = False
            self._worker = threading.Thread(target=self._run_queue, name="fts-downloads", daemon=True)
            self._worker.start()

    def start_one(self, key: str) -> None:
        with self._lock:
            task = self.get(key)
            if task is None or task.status not in {"queued", "error"}:
                return
            task.status = "queued"
            task.message = "En attente"
            self.save()
        self.start_all()

    def _next_queued(self) -> DownloadTask | None:
        with self._lock:
            return next((t for t in self._tasks if t.status == "queued"), None)

    def _run_queue(self) -> None:
        while True:
            with self._lock:
                if self._stop:
                    return
            task = self._next_queued()
            if task is None:
                return
            with self._lock:
                task.status = "downloading"
                task.progress = 0.0
                task.message = "Préparation…"
            self._emit(task, "started")
            try:
                self._download_task(task)
            except Exception as exc:  # noqa: BLE001 - affiché dans la file
                with self._lock:
                    task.status = "error"
                    task.message = str(exc) or "Échec du téléchargement."
                self.save()
                self._emit(task, "error")
                continue
            with self._lock:
                task.status = "done"
                task.progress = 1.0
                task.message = "Téléchargé"
            self.save()
            self._emit(task, "done")
            if getattr(self.config, "auto_install_downloads", False):
                try:
                    self.install_task_sync(task.key)
                except Exception:  # noqa: BLE001 - l'erreur est signalée sur la tâche
                    pass

    def _download_task(self, task: DownloadTask) -> None:
        with self._lock:
            snapshot = dict(task.item)
        full, download = self._resolve(task)
        kind = detect_kind(full, task.kind or "gtk")
        cid = item_id(full) or task.item_id
        filename = str(download.get("name") or f"element-{cid}")
        clean = sanitize_name(Path(filename).name, f"element-{cid}")
        dest = installer.archive_path_for(self.paths, kind, cid, clean)
        with self._lock:
            task.kind = kind
            task.name = str(full.get("name") or task.name)
            task.download_name = filename
            task.version = str(download.get("version") or full.get("version") or task.version)
            task.size_kb = int(download.get("size_kb") or task.size_kb)
            task.md5 = str(download.get("md5") or task.md5 or "").strip().lower()
            task.item = _public_item({**snapshot, **full})
            task.message = f"Téléchargement de {filename}…"
            task.progress = 0.0

        def on_progress(fraction: float, message: str) -> None:
            with self._lock:
                task.progress = 0.0 if fraction < 0 else min(max(float(fraction), 0.0), 1.0)
                task.message = message or task.message
            self._emit(task, "progress")

        archive = installer.download_item_archive(full, download, paths=self.paths, progress=on_progress)
        with self._lock:
            task.archive = str(archive)
            task.item = _public_item({**snapshot, **full, "downloadlink1": download.get("url", ""), "downloadname1": filename})

    # -- installation depuis le cache ---------------------------------------
    def install_task_sync(self, key: str) -> installer.InstalledEntry:
        """Installe un élément déjà téléchargé, depuis son archive conservée (sans réseau)."""
        task = self.get(key)
        if task is None:
            raise DownloadError("Élément introuvable dans la file.")
        archive = Path(task.archive) if task.archive else Path()
        if not task.archive or not archive.is_file():
            raise DownloadError("Archive introuvable : téléchargez d'abord l'élément.")
        item = dict(task.item)
        item.setdefault("id", task.item_id)
        item.setdefault("name", task.name)
        item.setdefault("typeid", {"gtk": 135, "shell": 134, "icons": 132, "cursors": 107, "wallpapers": 300, "extensions": 156}.get(task.kind, 135))
        item["xdg_type"] = task.kind
        download = {
            "name": task.download_name or archive.name,
            "version": task.version,
            "url": "",
            "price": "0",
            "md5": task.md5,
            "size_kb": task.size_kb,
        }
        entry = installer.install_archive(
            archive,
            item,
            paths=self.paths,
            manifest=self.manifest,
            download=download,
            archive_path=archive,
        )
        with self._lock:
            task.installed = True
            task.status = "done"
            task.message = "Installé"
            self.save()
        self._emit(task, "installed")
        return entry

    def install_done(self) -> list[tuple[str, bool, str]]:
        """Installe tous les éléments téléchargés qui ne le sont pas encore."""
        results: list[tuple[str, bool, str]] = []
        for task in self.tasks():
            if task.status != "done" or task.installed:
                continue
            try:
                entry = self.install_task_sync(task.key)
                results.append((task.key, True, f"« {entry.name} » installé"))
            except Exception as exc:  # noqa: BLE001 - résultat par élément
                with self._lock:
                    task.message = f"Installation impossible : {exc}"
                self.save()
                self._emit(task, "updated")
                results.append((task.key, False, str(exc) or "Installation impossible"))
        return results

    # -- archives ------------------------------------------------------------
    def stored_archives(self) -> list[dict[str, Any]]:
        """Liste les archives conservées par catégorie (pour la page Téléchargements)."""
        root = self.paths.archives_dir
        found: list[dict[str, Any]] = []
        if not root.is_dir():
            return found
        for kind_dir in sorted(root.iterdir()):
            if not kind_dir.is_dir():
                continue
            for path in sorted(kind_dir.iterdir()):
                if not path.is_file() or path.name.endswith(".part"):
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    size = 0
                found.append(
                    {
                        "kind": kind_dir.name,
                        "name": path.name,
                        "path": str(path),
                        "size": size,
                    }
                )
        return found
