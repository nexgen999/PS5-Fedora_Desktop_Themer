"""Configuration, catégories et chemins utilisés par l'application."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __app_id__, __app_name__, __version__

GITHUB_REPO = "nexgen999/PS5-Fedora_Desktop_Themer"
API_BASE = "https://api.gnome-look.org/ocs/v1"
WEBSITE = "https://www.gnome-look.org"
EGO_BASE = "https://extensions.gnome.org"
USER_AGENT = f"{__app_name__.replace(' ', '')}/{__version__} (+https://github.com/{GITHUB_REPO})"
APP_STATE_DIR_NAME = "fedora-theme-studio"
PAGE_SIZE = 24


@dataclass(frozen=True)
class Category:
    key: str
    title: str
    description: str
    icon_name: str
    api_ids: tuple[int, ...]
    default_kind: str
    sort_default: str = "down"
    source: str = "ocs"


CATEGORIES: tuple[Category, ...] = (
    Category(
        "gtk",
        "Thèmes GTK",
        "Thèmes GTK 3 et GTK 4 (Libadwaita) pour les applications.",
        "applications-graphics-symbolic",
        (135, 566),
        "gtk",
    ),
    Category(
        "shell",
        "Thèmes GNOME Shell",
        "Thèmes pour le bureau GNOME Shell (barre supérieure, aperçu).",
        "preferences-desktop-theme-symbolic",
        (134,),
        "shell",
    ),
    Category(
        "icons",
        "Icônes",
        "Jeux d'icônes complets pour le bureau et les applications.",
        "emblem-system-symbolic",
        (132,),
        "icons",
    ),
    Category(
        "cursors",
        "Curseurs de souris",
        "Thèmes de curseurs X11 pour la souris.",
        "input-mouse-symbolic",
        (107,),
        "cursors",
    ),
    Category(
        "wallpapers",
        "Fonds d'écran",
        "Fonds d'écran pour le bureau GNOME.",
        "image-x-generic-symbolic",
        (300,),
        "wallpapers",
    ),
    Category(
        "extensions",
        "Extensions GNOME (gnome-look.org)",
        "Extensions GNOME Shell publiées sur gnome-look.org.",
        "application-x-addon-symbolic",
        (156,),
        "extensions",
    ),
    Category(
        "ego",
        "Extensions GNOME (extensions.gnome.org)",
        "Extensions GNOME Shell officielles depuis extensions.gnome.org.",
        "application-x-addon-symbolic",
        (),
        "extensions",
        source="ego",
    ),
)

CATEGORY_BY_KEY = {c.key: c for c in CATEGORIES}

KIND_LABELS = {
    "gtk": "Thème GTK",
    "shell": "Thème GNOME Shell",
    "icons": "Icônes",
    "cursors": "Curseurs",
    "wallpapers": "Fond d'écran",
    "extensions": "Extension GNOME",
}

KIND_ICONS = {
    "gtk": "applications-graphics-symbolic",
    "shell": "preferences-desktop-theme-symbolic",
    "icons": "emblem-system-symbolic",
    "cursors": "input-mouse-symbolic",
    "wallpapers": "image-x-generic-symbolic",
    "extensions": "application-x-addon-symbolic",
}

KIND_BY_TYPEID = {135: "gtk", 134: "shell", 132: "icons", 107: "cursors", 300: "wallpapers", 156: "extensions"}
KIND_BY_XDG = {
    "gtk3_themes": "gtk",
    "gtk4_themes": "gtk",
    "gnome_shell_themes": "shell",
    "icons": "icons",
    "cursors": "cursors",
    "wallpapers": "wallpapers",
    "gnome_shell_extensions": "extensions",
}

SORTS = (
    ("down", "Popularité"),
    ("new", "Récents"),
    ("high", "Mieux notés"),
    ("alpha", "A → Z"),
)

WALLPAPER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".avif", ".bmp", ".tif", ".tiff"}
IMAGE_EXTENSIONS = WALLPAPER_EXTENSIONS | {".gif"}

ALLOWED_NAME_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-@ ")


def detect_kind(item: dict[str, Any] | None, fallback: str) -> str:
    """Devine le type d'installation à partir des métadonnées OCS."""
    if item:
        xdg = str(item.get("xdg_type") or "").strip().lower()
        if xdg in KIND_BY_XDG:
            return KIND_BY_XDG[xdg]
        try:
            typeid = int(item.get("typeid") or 0)
        except (TypeError, ValueError):
            typeid = 0
        if typeid in KIND_BY_TYPEID:
            return KIND_BY_TYPEID[typeid]
    return fallback


def sanitize_name(name: str, fallback: str = "element") -> str:
    """Nettoie un nom de dossier ou de fichier (pas de chemin, pas de '..')."""
    text = "".join(ch if ch in ALLOWED_NAME_CHARS else "_" for ch in str(name or "").strip())
    text = text.strip(" .")
    if not text or text in {".", ".."} or set(text) <= {"_"}:
        text = fallback
    return text[:120]


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    config_dir: Path
    cache_dir: Path
    legacy_themes_dir: Path | None = None

    @classmethod
    def default(cls) -> "AppPaths":
        home = Path(os.path.expanduser("~"))
        data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
        config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / APP_STATE_DIR_NAME
        cache = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache")) / APP_STATE_DIR_NAME
        return cls(data_dir=data, config_dir=config, cache_dir=cache, legacy_themes_dir=home / ".themes")

    @property
    def themes_dir(self) -> Path:
        return self.data_dir / "themes"

    @property
    def icons_dir(self) -> Path:
        return self.data_dir / "icons"

    @property
    def backgrounds_dir(self) -> Path:
        return self.data_dir / "backgrounds"

    @property
    def extensions_dir(self) -> Path:
        return self.data_dir / "gnome-shell" / "extensions"

    @property
    def manifest_file(self) -> Path:
        return self.config_dir / "installed.json"

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.json"

    @property
    def preview_cache(self) -> Path:
        return self.cache_dir / "previews"

    @property
    def download_cache(self) -> Path:
        return self.cache_dir / "downloads"

    @property
    def archives_dir(self) -> Path:
        """Archives téléchargées, conservées par catégorie dans le dossier de l'application."""
        return self.data_dir / APP_STATE_DIR_NAME / "archives"

    def archive_dir(self, kind: str) -> Path:
        """Dossier d'archives d'une catégorie (thèmes, icônes, curseurs, fonds, extensions)."""
        return self.archives_dir / sanitize_name(kind, "autres")

    def target_dir(self, kind: str) -> Path:
        if kind in {"gtk", "shell"}:
            return self.themes_dir
        if kind in {"icons", "cursors"}:
            return self.icons_dir
        if kind == "wallpapers":
            return self.backgrounds_dir
        if kind == "extensions":
            return self.extensions_dir
        raise ValueError(f"Type inconnu : {kind}")

    def allowed_roots(self) -> tuple[Path, ...]:
        return (self.themes_dir, self.icons_dir, self.backgrounds_dir, self.extensions_dir)


@dataclass
class AppConfig:
    auto_update: bool = True
    auto_restart: bool = True
    detail_view: str = "page"  # "page" (pleine page dans la fenêtre) ou "popup"
    language: str = "fr"  # "fr" ou "en"
    titlebar_minimize: bool = True
    titlebar_maximize: bool = True
    titlebar_buttons_left: bool = False
    auto_install_downloads: bool = False  # installer automatiquement après téléchargement
    keep_archives: bool = True  # conserver les archives par catégorie
    auto_snapshot: bool = True  # point de restauration avant chaque modification
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, paths: AppPaths) -> "AppConfig":
        try:
            raw = json.loads(paths.config_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        detail_view = str(raw.get("detail_view") or "page")
        if detail_view not in {"page", "popup"}:
            detail_view = "page"
        language = str(raw.get("language") or "fr")
        if language not in {"fr", "en"}:
            language = "fr"
        return cls(
            auto_update=bool(raw.get("auto_update", True)),
            auto_restart=bool(raw.get("auto_restart", True)),
            detail_view=detail_view,
            language=language,
            titlebar_minimize=bool(raw.get("titlebar_minimize", True)),
            titlebar_maximize=bool(raw.get("titlebar_maximize", True)),
            titlebar_buttons_left=bool(raw.get("titlebar_buttons_left", False)),
            auto_install_downloads=bool(raw.get("auto_install_downloads", False)),
            keep_archives=bool(raw.get("keep_archives", True)),
            auto_snapshot=bool(raw.get("auto_snapshot", True)),
        )

    def save(self, paths: AppPaths) -> None:
        paths.config_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "auto_update": self.auto_update,
            "auto_restart": self.auto_restart,
            "detail_view": self.detail_view,
            "language": self.language,
            "titlebar_minimize": self.titlebar_minimize,
            "titlebar_maximize": self.titlebar_maximize,
            "titlebar_buttons_left": self.titlebar_buttons_left,
            "auto_install_downloads": self.auto_install_downloads,
            "keep_archives": self.keep_archives,
            "auto_snapshot": self.auto_snapshot,
        }
        paths.config_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def decoration_layout(self) -> str:
        """Chaîne gtk-decoration-layout selon les boutons visibles et leur position."""
        buttons = []
        if self.titlebar_minimize:
            buttons.append("minimize")
        if self.titlebar_maximize:
            buttons.append("maximize")
        buttons.append("close")
        chain = ",".join(buttons)
        return f"{chain}:" if self.titlebar_buttons_left else f":{chain}"


def app_icon_name() -> str:
    return __app_id__
