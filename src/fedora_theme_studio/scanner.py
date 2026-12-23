"""Détection des thèmes, icônes, curseurs, fonds d'écran et extensions déjà présents."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import AppPaths, WALLPAPER_EXTENSIONS
from .installer import Manifest

KIND_ORDER = ("gtk", "shell", "icons", "cursors", "wallpapers", "extensions")


def default_items() -> dict[str, list[FoundItem]]:
    """Choix par défaut toujours proposés dans la page Configurer (dont Adwaita)."""
    return {
        "gtk": [
            FoundItem(kind="gtk", name="Adwaita (par défaut)", path="", detail="Thème GTK par défaut", value="Adwaita", is_default=True),
            FoundItem(kind="gtk", name="Adwaita-dark", path="", detail="Thème GTK sombre par défaut", value="Adwaita-dark", is_default=True),
            FoundItem(kind="gtk", name="HighContrast", path="", detail="Thème GTK contraste élevé", value="HighContrast", is_default=True),
        ],
        "shell": [
            FoundItem(kind="shell", name="Défaut (sans thème Shell)", path="", detail="Thème GNOME Shell par défaut", value="", is_default=True),
        ],
        "icons": [
            FoundItem(kind="icons", name="Adwaita (par défaut)", path="", detail="Icônes par défaut", value="Adwaita", is_default=True),
            FoundItem(kind="icons", name="hicolor", path="", detail="Icônes de secours", value="hicolor", is_default=True),
        ],
        "cursors": [
            FoundItem(kind="cursors", name="Adwaita (par défaut)", path="", detail="Curseurs par défaut", value="Adwaita", is_default=True),
        ],
    }

# Dossiers d'images d'aperçu cherchés dans un thème.
_PREVIEW_NAMES = ("thumbnail.png", "thumbnail.jpg", "preview.png", "preview.jpg", "preview.webp")


@dataclass
class FoundItem:
    """Élément trouvé sur le système (installé par l'application ou déjà présent)."""

    kind: str
    name: str
    path: str
    managed: bool = False
    entry_id: int | None = None
    file_count: int = 0
    detail: str = ""
    preview: str = ""
    uuid: str = ""
    installed_at: str = ""
    value: str = ""
    is_default: bool = False
    extra: dict = field(default_factory=dict)


def _read_text(path: Path, limit: int = 4000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:limit]
    except OSError:
        return ""


def _count_files(directory: Path, max_entries: int = 20000) -> int:
    count = 0
    try:
        for root, _dirs, files in __import__("os").walk(directory, followlinks=False):
            count += len(files)
            if count >= max_entries:
                return count
    except OSError:
        pass
    return count


def _find_theme_preview(directory: Path) -> str:
    candidates = [directory / name for name in _PREVIEW_NAMES]
    for sub in ("gtk-3.0", "gtk-4.0", "gnome-shell", "cinnamon", "metacity-1"):
        candidates.extend(directory / sub / name for name in _PREVIEW_NAMES)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    # N'importe quelle image à la racine du thème.
    try:
        for entry in sorted(directory.iterdir()):
            if entry.is_file() and entry.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                return str(entry)
    except OSError:
        pass
    return ""


def _theme_dirs(paths: AppPaths) -> list[Path]:
    dirs = [paths.themes_dir]
    if paths.legacy_themes_dir is not None:
        dirs.append(paths.legacy_themes_dir)
    return dirs


def _icon_dirs(paths: AppPaths) -> list[Path]:
    dirs = [paths.icons_dir]
    # Ancien dossier des curseurs : ~/.icons (et non ~/.local/.icons).
    if paths.data_dir.name == "share" and paths.data_dir.parent.name == ".local":
        legacy = paths.data_dir.parent.parent / ".icons"
        if legacy not in dirs:
            dirs.append(legacy)
    return dirs


def _wallpaper_roots(paths: AppPaths) -> list[Path]:
    roots = [paths.backgrounds_dir]
    # Certains utilisateurs stockent leurs fonds dans ~/.local/share/wallpapers ou ~/Images.
    extra = paths.data_dir / "wallpapers"
    if extra not in roots:
        roots.append(extra)
    return roots


def user_pictures_dir() -> Path | None:
    """Dossier Images de l'utilisateur (XDG_PICTURES_DIR, sinon ~/Images ou ~/Pictures)."""
    home = Path.home()
    candidates: list[Path] = []
    config = home / ".config" / "user-dirs.dirs"
    try:
        for line in config.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("XDG_PICTURES_DIR="):
                value = line.split("=", 1)[1].strip().strip('"').replace("$HOME", str(home))
                if value:
                    candidates.append(Path(value))
                break
    except OSError:
        pass
    candidates.extend([home / "Images", home / "Pictures"])
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def system_wallpaper_dirs() -> list[Path]:
    """Dossiers de fonds d'écran fournis par le système."""
    candidates = [
        Path("/usr/share/backgrounds"),
        Path("/usr/share/wallpapers"),
        Path("/usr/local/share/backgrounds"),
    ]
    return [path for path in candidates if path.is_dir()]


def scan_wallpapers(paths: AppPaths, limit_per_source: int = 120) -> dict[str, list[FoundItem]]:
    """Classe les fonds d'écran par source : « local » (dossier de l'application), « pictures » (Images de l'utilisateur), « system » (système)."""
    sources: list[tuple[str, str, list[Path]]] = [
        ("local", "Mes fonds", _wallpaper_roots(paths)),
        ("pictures", "Mes images", [p for p in [user_pictures_dir()] if p is not None]),
        ("system", "Système", system_wallpaper_dirs()),
    ]
    result: dict[str, list[FoundItem]] = {"local": [], "pictures": [], "system": []}
    seen: set[str] = set()
    for key, detail_prefix, roots in sources:
        bucket: list[FoundItem] = []
        for base in roots:
            if not base.is_dir():
                continue
            try:
                files = sorted(p for p in base.rglob("*") if p.is_file())
            except OSError:
                continue
            for image in files:
                if image.suffix.lower() not in WALLPAPER_EXTENSIONS:
                    continue
                try:
                    rel_parts = image.relative_to(base).parts
                except ValueError:
                    continue
                if any(part.startswith(".") for part in rel_parts):
                    continue
                try:
                    resolved = str(image.resolve())
                except OSError:
                    resolved = str(image)
                if resolved in seen:
                    continue
                seen.add(resolved)
                rel = image.relative_to(base)
                detail = f"{detail_prefix} · {rel.parent}" if str(rel.parent) != "." else detail_prefix
                bucket.append(
                    FoundItem(
                        kind="wallpapers",
                        name=image.name,
                        path=str(image),
                        detail=detail,
                        preview=str(image),
                        file_count=1,
                    )
                )
                if len(bucket) >= limit_per_source:
                    break
            if len(bucket) >= limit_per_source:
                break
        result[key] = bucket
    return result


def _is_gtk_theme(directory: Path) -> bool:
    """Vrai si le dossier contient de vrais styles GTK (pas seulement un index.theme de thème Shell)."""
    return any((directory / sub).is_dir() for sub in ("gtk-3.0", "gtk-3.20", "gtk-4.0", "gtk-2.0"))


def _is_shell_theme(directory: Path) -> bool:
    shell = directory / "gnome-shell"
    return shell.is_dir() and ((shell / "gnome-shell.css").is_file() or (directory / "gnome-shell.css").is_file())


def _is_cursor_theme(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    if (directory / "cursors").is_dir():
        return True
    return (directory / "cursor.theme").is_file()


def _is_icon_theme(directory: Path) -> bool:
    index = directory / "index.theme"
    if not index.is_file():
        return False
    text = _read_text(index)
    if "[Icon Theme]" not in text:
        return False
    if _is_cursor_theme(directory) and not any(
        (directory / sub).is_dir() for sub in ("16x16", "24x24", "32x32", "48x48", "64x64", "scalable", "apps", "actions")
    ):
        return False
    return True


def _managed_lookup(manifest: Manifest | None) -> dict[str, tuple[int, str]]:
    """Chemin → (id d'entrée, date d'installation) pour les éléments gérés par l'app."""
    lookup: dict[str, tuple[int, str]] = {}
    if manifest is None:
        return lookup
    for entry in manifest.all():
        for raw in entry.paths:
            try:
                key = str(Path(raw).resolve())
            except OSError:
                key = raw
            lookup[key] = (entry.id, entry.installed_at)
    return lookup


def _resolve_key(path: Path) -> str:
    try:
        return str(path.resolve())
    except OSError:
        return str(path)


def _parse_theme_name(directory: Path) -> str:
    """Nom lisible depuis index.theme (Name=) sinon nom du dossier."""
    text = _read_text(directory / "index.theme")
    for line in text.splitlines():
        if line.strip().lower().startswith("name="):
            value = line.split("=", 1)[1].strip()
            if value:
                return value
    return directory.name


def scan_installed(paths: AppPaths, manifest: Manifest | None = None) -> list[FoundItem]:
    """Parcourt les dossiers GNOME et retourne tous les éléments disponibles."""
    managed = _managed_lookup(manifest)
    items: list[FoundItem] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, name: str, path: Path, *, detail: str = "", preview: str = "", uuid: str = "", file_count: int | None = None) -> None:
        key = _resolve_key(path)
        dedup = (kind, key)
        if dedup in seen:
            return
        seen.add(dedup)
        info = managed.get(key)
        if file_count is None:
            file_count = _count_files(path) if path.is_dir() else 1
        items.append(
            FoundItem(
                kind=kind,
                name=name,
                path=str(path),
                managed=info is not None,
                entry_id=info[0] if info else None,
                file_count=file_count,
                detail=detail,
                preview=preview,
                uuid=uuid,
                installed_at=info[1] if info else "",
            )
        )

    # --- Thèmes GTK et GNOME Shell ---
    for base in _theme_dirs(paths):
        if not base.is_dir():
            continue
        try:
            children = sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            continue
        for directory in children:
            if _is_shell_theme(directory):
                add(
                    "shell",
                    _parse_theme_name(directory) or directory.name,
                    directory,
                    detail="Thème GNOME Shell",
                    preview=_find_theme_preview(directory),
                )
            if _is_gtk_theme(directory):
                add(
                    "gtk",
                    _parse_theme_name(directory) or directory.name,
                    directory,
                    detail="Thème GTK",
                    preview=_find_theme_preview(directory),
                )

    # --- Icônes et curseurs ---
    for base in _icon_dirs(paths):
        if not base.is_dir():
            continue
        try:
            children = sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            continue
        for directory in children:
            if _is_cursor_theme(directory):
                add("cursors", directory.name, directory, detail="Curseurs de souris")
            if _is_icon_theme(directory):
                add("icons", _parse_theme_name(directory) or directory.name, directory, detail="Jeu d'icônes")

    # --- Fonds d'écran ---
    for base in _wallpaper_roots(paths):
        if not base.is_dir():
            continue
        try:
            files = sorted(p for p in base.rglob("*") if p.is_file() and not p.is_symlink())
        except OSError:
            continue
        for image in files:
            if image.suffix.lower() not in WALLPAPER_EXTENSIONS:
                continue
            if any(part.startswith(".") for part in image.relative_to(base).parts):
                continue
            rel = image.relative_to(base)
            add(
                "wallpapers",
                image.name,
                image,
                detail=f"Fond d'écran · {rel.parent}" if str(rel.parent) != "." else "Fond d'écran",
                preview=str(image),
                file_count=1,
            )

    # --- Extensions GNOME Shell ---
    if paths.extensions_dir.is_dir():
        try:
            children = sorted(p for p in paths.extensions_dir.iterdir() if p.is_dir())
        except OSError:
            children = []
        for directory in children:
            meta_file = directory / "metadata.json"
            if not meta_file.is_file():
                continue
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, ValueError):
                meta = {}
            uuid = str(meta.get("uuid") or directory.name)
            pretty = str(meta.get("name") or uuid)
            add(
                "extensions",
                pretty,
                directory,
                detail=str(meta.get("description") or "Extension GNOME Shell").strip()[:140],
                uuid=uuid,
            )

    order = {kind: index for index, kind in enumerate(KIND_ORDER)}
    items.sort(key=lambda it: (order.get(it.kind, 99), it.name.lower(), it.path))
    return items


def remove_unmanaged(path_str: str, paths: AppPaths, *, trash: bool = False) -> str:
    """Supprime un élément détecté (non géré par l'application), avec contrôle de sécurité.

    Si trash=True, tente d'abord de l'envoyer à la corbeille (gio trash).
    """
    import shutil

    from .installer import trash_path

    target = Path(path_str)
    roots = list(paths.allowed_roots()) + [paths.legacy_themes_dir] if paths.legacy_themes_dir else list(paths.allowed_roots())
    resolved = target.resolve()
    allowed = False
    for root in roots:
        try:
            r = root.resolve()
        except OSError:
            continue
        if resolved != r and r in resolved.parents:
            allowed = True
            break
    if not allowed:
        raise ValueError(f"Chemin refusé pour la suppression : {path_str}")
    if not target.exists() and not target.is_symlink():
        return target.name
    if trash and trash_path(target):
        return target.name
    if target.is_symlink() or target.is_file():
        target.unlink()
    else:
        shutil.rmtree(target)
    return target.name
