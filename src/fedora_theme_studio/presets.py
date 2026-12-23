"""Presets de configuration et sauvegardes complètes (JSON et archive ZIP)."""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__, installer, system_config
from .config import AppConfig, AppPaths, KIND_LABELS
from .installer import InstalledEntry, Manifest
from .scanner import FoundItem, scan_installed

PRESET_FORMAT = "fedora-theme-studio-preset"
PRESET_VERSION = 1
PRESET_SUFFIX = ".json"
BACKUP_SUFFIX = ".zip"
AUTO_KEEP = 5  # nombre de points de restauration automatiques conservés
SETTING_KINDS = ("gtk", "shell", "icons", "cursors")
ALL_KINDS = ("gtk", "shell", "icons", "cursors", "wallpapers", "extensions")


class PresetError(RuntimeError):
    """Erreur de lecture, d'écriture ou d'application d'un preset."""


# -- stockage local -------------------------------------------------------------
def presets_dir(paths: AppPaths) -> Path:
    return paths.config_dir / "presets"


def _slug(name: str, fallback: str = "preset") -> str:
    text = "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in name.strip().lower())
    text = "-".join(part for part in text.split("-") if part)
    return text[:60] or fallback


def list_presets(paths: AppPaths) -> list[dict[str, Any]]:
    directory = presets_dir(paths)
    presets: list[dict[str, Any]] = []
    if not directory.is_dir():
        return presets
    for path in sorted(directory.glob(f"*{PRESET_SUFFIX}")):
        try:
            preset = load_preset_file(path)
        except PresetError:
            continue
        preset["_path"] = str(path)
        presets.append(preset)
    presets.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
    return presets


def delete_preset_file(path: str | Path) -> None:
    target = Path(path)
    if target.is_file():
        target.unlink()


# -- points de restauration automatiques (annulation en un clic) ----------------
def auto_presets_dir(paths: AppPaths) -> Path:
    return paths.config_dir / "auto-presets"


def list_auto_snapshots(paths: AppPaths) -> list[dict[str, Any]]:
    """Points de restauration automatiques, du plus récent au plus ancien."""
    directory = auto_presets_dir(paths)
    snapshots: list[dict[str, Any]] = []
    if not directory.is_dir():
        return snapshots
    for path in sorted(directory.glob(f"*{PRESET_SUFFIX}")):
        try:
            preset = load_preset_file(path)
        except PresetError:
            continue
        preset["_path"] = str(path)
        snapshots.append(preset)
    # Le nom de fichier commence par l'horodatage précis (microsecondes) : ordre fiable.
    snapshots.sort(key=lambda p: Path(str(p.get("_path") or "")).name, reverse=True)
    return snapshots


def latest_auto_snapshot(paths: AppPaths) -> dict[str, Any] | None:
    snapshots = list_auto_snapshots(paths)
    return snapshots[0] if snapshots else None


def _rotate_auto(paths: AppPaths, keep: int = AUTO_KEEP) -> None:
    directory = auto_presets_dir(paths)
    try:
        files = sorted(directory.glob(f"*{PRESET_SUFFIX}"), key=lambda p: p.name, reverse=True)
    except OSError:
        return
    for old in files[max(keep, 1):]:
        try:
            old.unlink()
        except OSError:
            pass


def save_auto_snapshot(
    paths: AppPaths,
    manifest: Manifest,
    config: AppConfig,
    reason: str = "modification",
    *,
    include_items: bool = False,
    keep: int = AUTO_KEEP,
) -> Path:
    """Enregistre l'état actuel du bureau avant une modification (pour pouvoir revenir en arrière)."""
    stamp = datetime.now()
    label = reason.strip() or "modification"
    preset = build_preset(paths, manifest, config, f"Avant {label}", include_items=include_items)
    preset["auto"] = True
    preset["reason"] = label
    preset["created_at"] = stamp.astimezone().isoformat(timespec="seconds")
    directory = auto_presets_dir(paths)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{stamp.strftime('%Y%m%d-%H%M%S-%f')}-{_slug(label, 'auto')}{PRESET_SUFFIX}"
    target = directory / filename
    write_preset_file(preset, target)
    _rotate_auto(paths, keep)
    return target


def restore_auto_snapshot(
    paths: AppPaths,
    manifest: Manifest,
    config: AppConfig,
    path: str | Path | None = None,
) -> system_config.CommandResult:
    """Restaure un point de restauration automatique (le plus récent par défaut)."""
    if path is None:
        snapshot = latest_auto_snapshot(paths)
        if snapshot is None:
            raise PresetError("Aucun point de restauration automatique.")
    else:
        snapshot = load_preset_file(path)
    return apply_preset(snapshot, paths, manifest, config, snapshot=False)


# -- construction / lecture -----------------------------------------------------
def build_preset(paths: AppPaths, manifest: Manifest, config: AppConfig, name: str, *, include_items: bool = True) -> dict[str, Any]:
    """Capture la configuration GNOME actuelle, les réglages de l'application et les éléments installés."""
    current = system_config.read_current()
    wallpaper = current.wallpaper or ""
    raw_wallpaper = system_config.preview_uri(wallpaper) if wallpaper else ""
    wallpaper_value = ""
    if raw_wallpaper:
        candidate = Path(raw_wallpaper).expanduser()
        try:
            relative = candidate.resolve().relative_to(paths.data_dir.resolve())
            wallpaper_value = "data:" + relative.as_posix()
        except (ValueError, OSError):
            wallpaper_value = raw_wallpaper
    items: list[dict[str, Any]] = []
    if include_items:
        seen: set[str] = set()
        for item in scan_installed(paths, manifest):
            path = Path(item.path)
            if not path.exists() or str(path) in seen:
                continue
            seen.add(str(path))
            items.append(
                {
                    "kind": item.kind,
                    "name": item.name,
                    "folder": path.name,
                    "managed": bool(item.managed),
                    "file_count": item.file_count,
                }
            )
    return {
        "format": PRESET_FORMAT,
        "version": PRESET_VERSION,
        "app_version": __version__,
        "name": name.strip() or "Preset",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "settings": {
            "gtk": current.gtk or "",
            "shell": current.shell or "",
            "icons": current.icons or "",
            "cursors": current.cursors or "",
            "wallpaper": wallpaper_value,
            "wallpaper_options": current.wallpaper_options or "zoom",
        },
        "fonts": dict(current.fonts),
        "enabled_extensions": sorted(current.enabled_extensions),
        "app": {
            "detail_view": config.detail_view,
            "language": config.language,
            "titlebar_minimize": config.titlebar_minimize,
            "titlebar_maximize": config.titlebar_maximize,
            "titlebar_buttons_left": config.titlebar_buttons_left,
            "auto_update": config.auto_update,
            "auto_restart": config.auto_restart,
        },
        "items": items,
    }


def validate_preset(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("format") != PRESET_FORMAT:
        raise PresetError("Ce fichier n'est pas un preset Fedora Theme Studio.")
    settings = raw.get("settings")
    if not isinstance(settings, dict):
        raise PresetError("Preset incomplet : réglages manquants.")
    return raw


def load_preset_file(path: str | Path) -> dict[str, Any]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PresetError(f"Lecture impossible : {exc}") from exc
    return validate_preset(raw)


def write_preset_file(preset: dict[str, Any], dest: str | Path) -> Path:
    target = Path(dest)
    if target.suffix.lower() != PRESET_SUFFIX:
        target = target.with_suffix(PRESET_SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = {key: value for key, value in preset.items() if not key.startswith("_")}
    target.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def save_named_preset(paths: AppPaths, manifest: Manifest, config: AppConfig, name: str, *, include_items: bool = True) -> dict[str, Any]:
    preset = build_preset(paths, manifest, config, name, include_items=include_items)
    directory = presets_dir(paths)
    path = directory / f"{_slug(name)}{PRESET_SUFFIX}"
    if path.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = directory / f"{_slug(name)}-{stamp}{PRESET_SUFFIX}"
    write_preset_file(preset, path)
    preset["_path"] = str(path)
    return preset


def preset_summary(preset: dict[str, Any]) -> str:
    settings = preset.get("settings") or {}
    parts: list[str] = []
    for kind in SETTING_KINDS:
        value = str(settings.get(kind) or "")
        if value:
            parts.append(f"{KIND_LABELS.get(kind, kind)} : {value}")
    if settings.get("wallpaper"):
        parts.append("Fond d'écran")
    items = preset.get("items") or []
    if items:
        parts.append(f"{len(items)} élément(s)")
    created = str(preset.get("created_at") or "")
    if created:
        parts.insert(0, created[:16].replace("T", " "))
    return " · ".join(parts)


# -- archive ZIP complète -------------------------------------------------------
def _zip_add_tree(archive: zipfile.ZipFile, source: Path, arc_base: str) -> int:
    count = 0
    if source.is_file():
        archive.write(source, arc_base)
        return 1
    for file in sorted(source.rglob("*")):
        if file.is_file():
            archive.write(file, f"{arc_base}/{file.relative_to(source).as_posix()}")
            count += 1
    return count


def export_backup_zip(preset: dict[str, Any], items: list[FoundItem], paths: AppPaths, dest: str | Path) -> Path:
    """Écrit un ZIP avec preset.json et tous les fichiers des éléments installés."""
    target = Path(dest)
    if target.suffix.lower() != BACKUP_SUFFIX:
        target = target.with_suffix(BACKUP_SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = {key: value for key, value in preset.items() if not key.startswith("_")}
    by_name = {item.name: item for item in items}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("preset.json", json.dumps(clean, indent=2, ensure_ascii=False))
        added: set[str] = set()
        for info in preset.get("items") or []:
            item = by_name.get(str(info.get("name") or ""))
            if item is None:
                continue
            source = Path(item.path)
            if not source.exists():
                continue
            kind = str(info.get("kind") or item.kind)
            folder = str(info.get("folder") or source.name)
            arc_base = f"files/{kind}/{folder}"
            if arc_base in added:
                continue
            added.add(arc_base)
            _zip_add_tree(archive, source, arc_base)
    return target


def import_backup_zip(
    source: str | Path,
    paths: AppPaths,
    config: AppConfig,
    manifest: Manifest,
) -> tuple[dict[str, Any], int]:
    """Extrait une sauvegarde ZIP, copie les fichiers et applique le preset. Retourne (preset, nb fichiers copiés)."""
    try:
        archive = zipfile.ZipFile(source)
    except (OSError, zipfile.BadZipFile) as exc:
        raise PresetError(f"Archive illisible : {exc}") from exc
    with archive:
        try:
            preset = validate_preset(json.loads(archive.read("preset.json").decode("utf-8")))
        except (KeyError, ValueError, UnicodeDecodeError) as exc:
            raise PresetError("Archive invalide : preset.json manquant ou illisible.") from exc
        try:
            paths.cache_dir.mkdir(parents=True, exist_ok=True)
            temp_root = Path(tempfile.mkdtemp(prefix="fts-restore-", dir=str(paths.cache_dir)))
        except OSError:
            temp_root = Path(tempfile.mkdtemp(prefix="fts-restore-"))
        try:
            for member in archive.infolist():
                if not member.filename.startswith("files/"):
                    continue
                dest = installer._safe_member_path(temp_root, member.filename)
                if member.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
        except Exception as exc:  # noqa: BLE001 - archive non fiable
            shutil.rmtree(temp_root, ignore_errors=True)
            raise PresetError(f"Extraction impossible : {exc}") from exc

    copied = 0
    restored: list[str] = []
    try:
        # Point de restauration avant d'écraser des fichiers installés.
        try:
            save_auto_snapshot(paths, manifest, config, "import d'une sauvegarde", include_items=False)
        except Exception:  # noqa: BLE001 - le point de restauration est facultatif
            pass
        for info in preset.get("items") or []:
            kind = str(info.get("kind") or "")
            folder = str(info.get("folder") or "")
            if kind not in ALL_KINDS or not folder or "/" in folder or "\\" in folder or folder in {".", ".."}:
                continue
            src = temp_root / "files" / kind / folder
            if not src.exists():
                continue
            target_dir = paths.target_dir(kind)
            target_dir.mkdir(parents=True, exist_ok=True)
            dest = target_dir / folder
            if dest.exists():
                installer._remove_path(dest)
            if src.is_dir():
                count = installer._copy_tree(src, dest)
            else:
                shutil.copy2(src, dest)
                count = 1
            copied += count
            restored.append(f"{kind}:{folder}")
            file_count = sum(1 for f in dest.rglob("*") if f.is_file()) if dest.is_dir() else 1
            entry_id = 500000 + (zlib.crc32(f"backup:{kind}:{folder}".encode("utf-8")) % 400000)
            manifest.add(
                InstalledEntry(
                    id=entry_id,
                    name=str(info.get("name") or folder),
                    kind=kind,
                    version="sauvegarde",
                    paths=[str(dest)],
                    source_url="",
                    page_url="",
                    download_name=Path(str(source)).name,
                    file_count=file_count,
                )
            )
        _resolve_backup_wallpaper(preset, paths)
        result = apply_preset(preset, paths, manifest, config, snapshot=False)
        return preset, copied
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


def _resolve_backup_wallpaper(preset: dict[str, Any], paths: AppPaths) -> None:
    settings = preset.get("settings")
    if not isinstance(settings, dict):
        return
    wallpaper = str(settings.get("wallpaper") or "")
    if wallpaper.startswith("data:"):
        relative = wallpaper[len("data:") :]
        settings["wallpaper"] = str(paths.data_dir / relative)


# -- application d'un preset ----------------------------------------------------
def apply_preset(
    preset: dict[str, Any],
    paths: AppPaths,
    manifest: Manifest,
    config: AppConfig,
    *,
    snapshot: bool = True,
) -> system_config.CommandResult:
    validate_preset(preset)
    if snapshot:
        # Point de restauration automatique avant d'appliquer un preset.
        try:
            save_auto_snapshot(paths, manifest, config, f"preset « {preset.get('name') or 'sans nom'} »", include_items=False)
        except Exception:  # noqa: BLE001 - facultatif
            pass
    settings = preset.get("settings") or {}
    messages: list[str] = []
    errors: list[str] = []
    for kind in SETTING_KINDS:
        value = str(settings.get(kind) or "").strip()
        if not value:
            continue
        result = system_config.apply_setting(kind, value)
        if result.ok:
            messages.append(result.message)
        else:
            errors.append(result.message or f"Échec pour {kind}")
    wallpaper = str(settings.get("wallpaper") or "").strip()
    wallpaper_options = str(settings.get("wallpaper_options") or "").strip() or None
    if wallpaper:
        if wallpaper.startswith("data:"):
            wallpaper = str(paths.data_dir / wallpaper[len("data:") :])
        if Path(wallpaper).expanduser().exists():
            result = system_config.apply_wallpaper(wallpaper, options=wallpaper_options)
            if result.ok:
                messages.append(result.message)
            else:
                errors.append(result.message or "Échec du fond d'écran")
        else:
            errors.append(f"Fond d'écran introuvable : {wallpaper}")

    fonts = preset.get("fonts")
    if isinstance(fonts, dict) and fonts:
        font_values = {str(k): str(v) for k, v in fonts.items() if str(v).strip()}
        if font_values:
            result = system_config.apply_fonts(font_values)
            if result.ok:
                messages.append(result.message)
            else:
                errors.append(result.message or "Échec des polices")

    enabled = {str(u) for u in preset.get("enabled_extensions") or []}
    installed_extensions = [item for item in scan_installed(paths, manifest) if item.kind == "extensions"]
    if installed_extensions:
        for item in installed_extensions:
            uuid = item.uuid or Path(item.path).name
            want = uuid in enabled
            result = system_config.set_extension_enabled(uuid, want)
            if not result.ok and result.message:
                errors.append(result.message)

    app_values = preset.get("app")
    if isinstance(app_values, dict):
        if app_values.get("detail_view") in {"page", "popup"}:
            config.detail_view = str(app_values["detail_view"])
        if app_values.get("language") in {"fr", "en"}:
            config.language = str(app_values["language"])
        for key in ("titlebar_minimize", "titlebar_maximize", "titlebar_buttons_left", "auto_update", "auto_restart"):
            if key in app_values:
                setattr(config, key, bool(app_values[key]))
        config.save(paths)

    if errors and not messages:
        return system_config.CommandResult(False, " ; ".join(errors))
    message = "Preset appliqué." if not errors else f"Preset appliqué avec avertissements : {' ; '.join(errors)}"
    return system_config.CommandResult(True, message)
