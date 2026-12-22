"""Installation, désinstallation et manifeste des éléments gnome-look.org."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tarfile
import tempfile
import threading
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .api import ApiError, download_file, item_downloads, item_id, item_previews
from .config import (
    AppPaths,
    IMAGE_EXTENSIONS,
    WALLPAPER_EXTENSIONS,
    detect_kind,
    sanitize_name,
)

Progress = Callable[[float, str], None]


class InstallError(RuntimeError):
    """Erreur pendant une installation ou une désinstallation."""


@dataclass
class InstalledEntry:
    id: int
    name: str
    kind: str
    version: str = ""
    installed_at: str = ""
    paths: list[str] = field(default_factory=list)
    source_url: str = ""
    page_url: str = ""
    download_name: str = ""
    preview: str = ""
    file_count: int = 0

    def __post_init__(self) -> None:
        if not self.installed_at:
            self.installed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")


class Manifest:
    """Liste persistante des éléments installés par l'application."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._items: dict[int, InstalledEntry] = {}
        self._lock = threading.RLock()
        self.load()

    def load(self) -> None:
        with self._lock:
            self._items = {}
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            items = raw.get("items", {}) if isinstance(raw, dict) else {}
            if isinstance(items, dict):
                values = items.values()
            elif isinstance(items, list):
                values = items
            else:
                values = []
            for value in values:
                if not isinstance(value, dict):
                    continue
                try:
                    entry = InstalledEntry(
                        id=int(value["id"]),
                        name=str(value.get("name") or "Sans nom"),
                        kind=str(value.get("kind") or "gtk"),
                        version=str(value.get("version") or ""),
                        installed_at=str(value.get("installed_at") or ""),
                        paths=[str(p) for p in value.get("paths") or []],
                        source_url=str(value.get("source_url") or ""),
                        page_url=str(value.get("page_url") or ""),
                        download_name=str(value.get("download_name") or ""),
                        preview=str(value.get("preview") or ""),
                        file_count=int(value.get("file_count") or 0),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                self._items[entry.id] = entry

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "items": {str(k): asdict(v) for k, v in self._items.items()}}
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)

    def add(self, entry: InstalledEntry) -> None:
        with self._lock:
            self._items[entry.id] = entry
            self.save()

    def remove(self, entry_id: int) -> InstalledEntry | None:
        with self._lock:
            entry = self._items.pop(int(entry_id), None)
            if entry is not None:
                self.save()
            return entry

    def get(self, entry_id: int | str) -> InstalledEntry | None:
        try:
            return self._items.get(int(entry_id))
        except (TypeError, ValueError):
            return None

    def all(self) -> list[InstalledEntry]:
        with self._lock:
            return sorted(self._items.values(), key=lambda e: e.installed_at, reverse=True)

    def is_installed(self, entry_id: int | str) -> bool:
        return self.get(entry_id) is not None


# --------------------------------------------------------------------------
# Extraction d'archives
# --------------------------------------------------------------------------
def _safe_member_path(dest: Path, name: str) -> Path:
    target = (dest / name).resolve()
    root = dest.resolve()
    if target != root and root not in target.parents:
        raise InstallError(f"Archive dangereuse : chemin hors du dossier ({name!r}).")
    return target


def _extract_tar(archive: Path, dest: Path) -> None:
    try:
        with tarfile.open(archive, "r:*") as tar:
            members = tar.getmembers()
            for member in members:
                _safe_member_path(dest, member.name)
                if member.issym() or member.islnk():
                    link = member.linkname
                    if os.path.isabs(link):
                        raise InstallError(f"Lien symbolique absolu refusé ({member.name}).")
                    resolved = (dest / Path(member.name).parent / link).resolve()
                    root = dest.resolve()
                    if resolved != root and root not in resolved.parents:
                        raise InstallError(f"Lien symbolique hors dossier refusé ({member.name}).")
            tar.extractall(dest, members=members, filter="data")
    except tarfile.TarError as exc:
        raise InstallError(f"Archive tar illisible : {exc}") from exc


def _extract_zst(archive: Path, dest: Path) -> None:
    """Fallback pour les archives .tar.zst (Python < 3.14 ne les lit pas)."""
    result = subprocess.run(
        ["tar", "--zstd", "-xf", str(archive), "-C", str(dest)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise InstallError(f"Extraction zstd impossible : {result.stderr.strip() or 'tar a échoué'}")


def _extract_zip(archive: Path, dest: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                _safe_member_path(dest, info.filename)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    # Lien symbolique stocké comme texte : accepté seulement s'il reste dans le dossier.
                    link = zf.read(info).decode("utf-8", errors="ignore").strip()
                    if not link or os.path.isabs(link):
                        raise InstallError(f"Lien symbolique absolu refusé dans le zip ({info.filename}).")
                    resolved = (dest / Path(info.filename).parent / link).resolve()
                    root = dest.resolve()
                    if resolved != root and root not in resolved.parents:
                        raise InstallError(f"Lien symbolique hors dossier refusé ({info.filename}).")
            zf.extractall(dest)
    except zipfile.BadZipFile as exc:
        raise InstallError(f"Archive zip illisible : {exc}") from exc


def archive_kind(archive: Path) -> str:
    name = archive.name.lower()
    if name.endswith(".zip"):
        return "zip"
    if name.endswith((".tar.xz", ".txz", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar")):
        return "tar"
    if name.endswith((".tar.zst", ".tzst")):
        return "zst"
    with archive.open("rb") as fh:
        magic = fh.read(6)
    if magic[:2] == b"PK":
        return "zip"
    if magic[:6] == b"\x28\xb5\x2f\xfd\x00\x00" or magic[:4] == b"\x28\xb5\x2f\xfd":
        return "zst"
    return "tar"


def extract_archive(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    kind = archive_kind(archive)
    if kind == "zip":
        _extract_zip(archive, dest)
    elif kind == "zst":
        _extract_zst(archive, dest)
    else:
        _extract_tar(archive, dest)


# --------------------------------------------------------------------------
# Détection des dossiers à installer
# --------------------------------------------------------------------------
def _child_dirs(root: Path) -> list[Path]:
    try:
        return sorted(p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and p.name != "__MACOSX")
    except OSError:
        return []


def _has_theme_index(directory: Path) -> bool:
    index = directory / "index.theme"
    if not index.is_file():
        return False
    try:
        text = index.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return "Name=" in text or "IconTheme" in text or "X-GNOME-Metatheme" in text or (
        directory / "gtk-3.0"
    ).is_dir() or (directory / "gtk-4.0").is_dir() or (directory / "cursors").is_dir()


def _is_gtk_root(directory: Path) -> bool:
    return any((directory / sub).is_dir() for sub in ("gtk-3.0", "gtk-4.0", "gtk-2.0")) or _has_theme_index(
        directory
    )


def _is_shell_root(directory: Path) -> bool:
    shell = directory / "gnome-shell"
    return shell.is_dir() and (shell / "gnome-shell.css").is_file()


def _is_icon_root(directory: Path) -> bool:
    return _has_theme_index(directory) or (directory / "cursors").is_dir() or (directory / "cursor.theme").is_file()


def _is_cursor_root(directory: Path) -> bool:
    return (directory / "cursors").is_dir() or (directory / "cursor.theme").is_file() or _has_theme_index(directory)


def _is_extension_root(directory: Path) -> bool:
    return (directory / "metadata.json").is_file()


def _find_matching_dirs(root: Path, predicate: Callable[[Path], bool], max_depth: int = 5) -> list[Path]:
    matches: list[Path] = []

    def visit(directory: Path, depth: int) -> None:
        if depth > max_depth:
            return
        for child in _child_dirs(directory):
            if predicate(child):
                matches.append(child)
                # Un thème peut contenir des sous-dossiers, on ne descend pas dedans.
                continue
            visit(child, depth + 1)

    visit(root, 1)
    # Supprime les correspondances imbriquées dans une autre.
    result: list[Path] = []
    for path in matches:
        if any(parent in path.parents for parent in result):
            continue
        result.append(path)
    return result


def _top_level_dirs(root: Path) -> list[Path]:
    return _child_dirs(root)


def find_install_roots(extracted: Path, kind: str) -> list[Path]:
    """Trouve les dossiers source à copier selon le type de personnalisation."""
    if kind == "gtk":
        found = _find_matching_dirs(extracted, _is_gtk_root)
    elif kind == "shell":
        found = _find_matching_dirs(extracted, _is_shell_root)
        if not found and _is_shell_root(extracted):
            found = [extracted]
        if not found:
            found = _find_matching_dirs(extracted, _is_gtk_root)
    elif kind == "icons":
        found = _find_matching_dirs(extracted, _is_icon_root)
    elif kind == "cursors":
        found = _find_matching_dirs(extracted, _is_cursor_root)
    elif kind == "extensions":
        if _is_extension_root(extracted):
            return [extracted]
        found = _find_matching_dirs(extracted, _is_extension_root)
        if not found:
            raise InstallError("Extension invalide : fichier metadata.json introuvable.")
        return found
    else:
        found = []
    found = [p for p in found if p.name != "__MACOSX"]
    if not found:
        found = [p for p in _top_level_dirs(extracted) if p.name != "__MACOSX"]
    return found


def _wallpaper_files(extracted: Path) -> list[tuple[Path, Path]]:
    """Retourne (fichier source, chemin relatif sûr) pour chaque image."""
    raw: list[tuple[Path, Path]] = []
    for path in sorted(extracted.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix.lower() not in WALLPAPER_EXTENSIONS:
            continue
        rel = path.relative_to(extracted)
        if any(part.startswith(".") or part == "__MACOSX" for part in rel.parts):
            continue
        raw.append((path, rel))
    # Retire un dossier racine commun (ex. "BigSur-Wallpapers/1.jpg").
    first_parts = {rel.parts[0] for _p, rel in raw if len(rel.parts) > 1}
    strip_top = len(raw) > 0 and len(first_parts) == 1 and all(len(rel.parts) > 1 for _p, rel in raw)
    files: list[tuple[Path, Path]] = []
    for path, rel in raw:
        if strip_top:
            rel = Path(*rel.parts[1:])
        safe_rel = Path(*[sanitize_name(part, "image") for part in rel.parts])
        files.append((path, safe_rel))
    return files


def _extension_uuid(directory: Path) -> str:
    try:
        meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8", errors="ignore"))
    except (OSError, ValueError) as exc:
        raise InstallError(f"metadata.json illisible dans {directory.name}.") from exc
    uuid = str(meta.get("uuid") or "").strip()
    if not uuid or "/" in uuid or "\\" in uuid or uuid in {".", ".."} or ".." in uuid:
        raise InstallError(f"UUID d'extension invalide : {uuid!r}.")
    return uuid


def _copy_tree(src: Path, dest: Path) -> int:
    count = 0
    for root, dirs, files in os.walk(src, followlinks=False):
        rel = Path(root).relative_to(src)
        target_dir = dest / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for d in dirs:
            source_d = Path(root) / d
            if source_d.is_symlink():
                target = target_dir / d
                try:
                    target.symlink_to(os.readlink(source_d))
                except OSError:
                    pass
        for f in files:
            source_f = Path(root) / f
            target_f = target_dir / f
            if target_f.exists() or target_f.is_symlink():
                target_f.unlink()
            if source_f.is_symlink():
                try:
                    target_f.symlink_to(os.readlink(source_f))
                except OSError:
                    pass
            else:
                import shutil

                shutil.copy2(source_f, target_f)
                count += 1
    return count


def _is_within(path: Path, root: Path) -> bool:
    try:
        p = path.resolve()
        r = root.resolve()
    except OSError:
        return False
    return p != r and r in p.parents


def _remove_path(path: Path) -> None:
    import shutil

    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():
        shutil.rmtree(path, ignore_errors=False)


# --------------------------------------------------------------------------
# Installation
# --------------------------------------------------------------------------
def pick_download(item: dict[str, Any]) -> dict[str, Any]:
    downloads = item_downloads(item)
    if not downloads:
        raise InstallError("Cet élément n'a aucun fichier téléchargeable sur gnome-look.org.")
    free = [d for d in downloads if str(d.get("price") or "0") in {"0", ""}]
    if not free:
        raise InstallError("Ce fichier est payant et ne peut pas être téléchargé automatiquement.")
    return free[0]


def install_archive(
    archive: Path,
    item: dict[str, Any],
    *,
    paths: AppPaths,
    manifest: Manifest,
    progress: Progress | None = None,
    download: dict[str, Any] | None = None,
) -> InstalledEntry:
    """Installe une archive déjà téléchargée dans les bons dossiers GNOME."""
    report = progress or (lambda _f, _m: None)
    kind = detect_kind(item, "gtk")
    cid = item_id(item)
    item_name = sanitize_name(str(item.get("name") or archive.stem), "element")
    if download is not None:
        download_info = download
    else:
        download_info = pick_download(item) if item_downloads(item) else {"name": archive.name, "version": ""}

    report(0.05, "Extraction de l'archive…")
    paths.download_cache.mkdir(parents=True, exist_ok=True)
    extract_dir = Path(tempfile.mkdtemp(prefix=f"extract-{cid}-", dir=str(paths.download_cache)))
    try:
        extract_archive(archive, extract_dir)
        installed_paths: list[str] = []
        file_count = 0
        target_root = paths.target_dir(kind)

        if kind == "wallpapers":
            images = _wallpaper_files(extract_dir)
            if not images:
                raise InstallError("Aucune image de fond d'écran trouvée dans l'archive.")
            target_dir = target_root / item_name
            if target_dir.exists():
                _remove_path(target_dir)
            target_dir.mkdir(parents=True, exist_ok=True)
            total = len(images)
            for index, (source, rel) in enumerate(images, start=1):
                dest_file = target_dir / rel
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                dest_file.write_bytes(source.read_bytes())
                file_count += 1
                if index % 5 == 0 or index == total:
                    report(0.1 + 0.85 * index / total, f"Copie des fonds d'écran… {index}/{total}")
            installed_paths.append(str(target_dir))
        else:
            roots = find_install_roots(extract_dir, kind)
            if not roots:
                raise InstallError("Aucun dossier installable trouvé dans l'archive.")
            target_root.mkdir(parents=True, exist_ok=True)
            total_roots = len(roots)
            for index, source in enumerate(roots, start=1):
                if kind == "extensions":
                    name = _extension_uuid(source)
                else:
                    name = sanitize_name(source.name, item_name)
                    if source == extract_dir:
                        name = item_name
                if kind == "shell" and not name.lower().endswith("shell") and "shell" not in name.lower():
                    # Le thème shell porte le nom de son dossier, utilisé par GNOME.
                    pass
                dest = target_root / name
                if not _is_within(dest, target_root):
                    raise InstallError(f"Nom de dossier refusé : {name!r}.")
                if dest.exists() or dest.is_symlink():
                    _remove_path(dest)
                file_count += _copy_tree(source, dest)
                installed_paths.append(str(dest))
                report(0.1 + 0.85 * index / total_roots, f"Installation de {name}…")

        entry = InstalledEntry(
            id=cid,
            name=str(item.get("name") or item_name),
            kind=kind,
            version=str(download_info.get("version") or item.get("version") or ""),
            paths=installed_paths,
            source_url=str(download_info.get("url") or ""),
            page_url=str(item.get("detailpage") or f"https://www.gnome-look.org/p/{cid}"),
            download_name=str(download_info.get("name") or archive.name),
            preview=(item_previews(item) or [""])[0],
            file_count=file_count,
        )
        manifest.add(entry)
        report(1.0, "Installation terminée")
        return entry
    except Exception:
        # En cas d'échec, retire ce qui a déjà été copié pour cet élément.
        for leftover in locals().get("installed_paths", []):
            try:
                p = Path(leftover)
                if any(_is_within(p, root) for root in paths.allowed_roots()):
                    _remove_path(p)
            except OSError:
                pass
        raise
    finally:
        import shutil

        shutil.rmtree(extract_dir, ignore_errors=True)


def install_item(
    item: dict[str, Any],
    *,
    paths: AppPaths,
    manifest: Manifest,
    progress: Progress | None = None,
    download: dict[str, Any] | None = None,
) -> InstalledEntry:
    """Télécharge et installe un élément (fichier choisi ou premier fichier gratuit)."""
    report = progress or (lambda _f, _m: None)
    cid = item_id(item)
    if not cid:
        raise InstallError("Élément invalide (identifiant manquant).")
    if download is None:
        download = pick_download(item)
    price = str(download.get("price") or "0")
    if price not in {"0", ""}:
        raise InstallError("Ce fichier est payant et ne peut pas être téléchargé automatiquement.")
    filename = sanitize_name(Path(download["name"]).name, f"element-{cid}")
    dest = paths.download_cache / f"{cid}-{filename}"
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Supprime une éventuelle installation précédente du même élément.
    previous = manifest.get(cid)
    if previous is not None:
        report(0.0, "Remplacement de la version installée…")
        uninstall_entry(cid, paths=paths, manifest=manifest, progress=None)

    def on_download(fraction: float, message: str) -> None:
        report(0.02 + max(0.0, min(fraction, 1.0)) * 0.48, message)

    try:
        report(0.0, f"Téléchargement de {download['name']}…")
        download_file(
            download["url"],
            dest,
            progress=on_download,
            expected_md5=download.get("md5", ""),
            expected_size_kb=int(download.get("size_kb") or 0),
        )
        entry = install_archive(
            dest, item, paths=paths, manifest=manifest, progress=lambda f, m: report(0.5 + 0.5 * f, m), download=download
        )
    finally:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
    return entry


def uninstall_entry(
    entry_id: int | str,
    *,
    paths: AppPaths,
    manifest: Manifest,
    progress: Progress | None = None,
) -> InstalledEntry | None:
    """Supprime les fichiers d'un élément installé et l'entrée du manifeste."""
    report = progress or (lambda _f, _m: None)
    entry = manifest.get(entry_id)
    if entry is None:
        raise InstallError("Cet élément n'est pas installé.")
    roots = paths.allowed_roots()
    total = max(len(entry.paths), 1)
    for index, raw_path in enumerate(entry.paths, start=1):
        p = Path(raw_path)
        report(0.1 + 0.8 * (index - 1) / total, f"Suppression de {p.name}…")
        if not any(_is_within(p, root) for root in roots):
            raise InstallError(f"Chemin refusé pour la désinstallation : {raw_path}")
        try:
            if p.exists() or p.is_symlink():
                _remove_path(p)
        except OSError as exc:
            raise InstallError(f"Impossible de supprimer {p} : {exc}") from exc
    manifest.remove(entry.id)
    report(1.0, "Désinstallation terminée")
    return entry
