"""Lecture et application des réglages GNOME (gsettings, gnome-extensions)."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

Runner = Callable[..., subprocess.CompletedProcess]

USER_THEME_EXTENSION = "user-theme@gnome-shell-extensions.gcampax.github.com"

SCHEMA_INTERFACE = "org.gnome.desktop.interface"
SCHEMA_BACKGROUND = "org.gnome.desktop.background"
WALLPAPER_OPTIONS: tuple[tuple[str, str], ...] = (
    ("zoom", "Zoom (remplir l'écran)"),
    ("scaled", "Mise à l'échelle"),
    ("stretched", "Étiré"),
    ("centered", "Centré"),
    ("spanned", "Étendu sur les écrans"),
    ("wallpaper", "Mosaïque"),
)
WALLPAPER_OPTION_KEYS = tuple(key for key, _label in WALLPAPER_OPTIONS)
SCHEMA_SCREENSAVER = "org.gnome.desktop.screensaver"
SCHEMA_USER_THEME = "org.gnome.shell.extensions.user-theme"
SCHEMA_WM = "org.gnome.desktop.wm.preferences"

# Clés de polices GNOME : (schéma, clé, libellé, valeur par défaut)
FONT_KEYS: tuple[tuple[str, str, str, str], ...] = (
    ("interface", SCHEMA_INTERFACE, "font-name", "Police de l'interface", "Cantarell 11"),
    ("document", SCHEMA_INTERFACE, "document-font-name", "Police des documents", "Cantarell 11"),
    ("monospace", SCHEMA_INTERFACE, "monospace-font-name", "Police à chasse fixe", "Source Code Pro 10"),
    ("titlebar", SCHEMA_WM, "titlebar-font", "Police des barres de titre", "Cantarell Bold 11"),
)
FONT_BY_KEY = {key: (schema, gkey, label, default) for key, schema, gkey, label, default in FONT_KEYS}


@dataclass
class CommandResult:
    ok: bool
    message: str = ""


@dataclass
class CurrentSettings:
    gtk: str = ""
    shell: str = ""
    icons: str = ""
    cursors: str = ""
    wallpaper: str = ""
    wallpaper_options: str = ""
    fonts: dict[str, str] = field(default_factory=dict)
    enabled_extensions: set[str] = field(default_factory=set)


def _default_runner(cmd: Sequence[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False, **kwargs)


def _run(cmd: Sequence[str], runner: Runner = _default_runner) -> subprocess.CompletedProcess | None:
    if not cmd:
        return None
    if runner is _default_runner and shutil.which(cmd[0]) is None:
        return None
    try:
        return runner(list(cmd))
    except (OSError, subprocess.SubprocessError):
        return None


def _gsettings_get(schema: str, key: str, runner: Runner = _default_runner) -> str:
    result = _run(["gsettings", "get", schema, key], runner)
    if result is None or result.returncode != 0:
        return ""
    value = (result.stdout or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return value


def variant_string(value: str) -> str:
    """Formate une chaîne en littéral GVariant (gsettings attend une chaîne quotée)."""
    escaped = str(value).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _gsettings_set(schema: str, key: str, value: str, runner: Runner = _default_runner) -> CommandResult:
    result = _run(["gsettings", "set", schema, key, variant_string(value)], runner)
    if result is None:
        return CommandResult(False, "La commande gsettings est introuvable sur ce système.")
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        return CommandResult(False, detail or "gsettings a échoué.")
    return CommandResult(True)


def gtk_theme_command(name: str) -> list[str]:
    return ["gsettings", "set", SCHEMA_INTERFACE, "gtk-theme", variant_string(name)]


def icon_theme_command(name: str) -> list[str]:
    return ["gsettings", "set", SCHEMA_INTERFACE, "icon-theme", variant_string(name)]


def cursor_theme_command(name: str) -> list[str]:
    return ["gsettings", "set", SCHEMA_INTERFACE, "cursor-theme", variant_string(name)]


def color_scheme_for(theme_name: str) -> str:
    lowered = (theme_name or "").lower()
    if any(word in lowered for word in ("dark", "sombre", "night", "nuit", "black")):
        return "prefer-dark"
    return "default"


def shell_theme_commands(name: str) -> list[list[str]]:
    return [
        ["gnome-extensions", "enable", USER_THEME_EXTENSION],
        ["gsettings", "set", SCHEMA_USER_THEME, "name", variant_string(name)],
    ]


def wallpaper_commands(uri: str) -> list[list[str]]:
    return [
        ["gsettings", "set", SCHEMA_BACKGROUND, "picture-uri", variant_string(uri)],
        ["gsettings", "set", SCHEMA_BACKGROUND, "picture-uri-dark", variant_string(uri)],
        ["gsettings", "set", SCHEMA_SCREENSAVER, "picture-uri", variant_string(uri)],
    ]


def extension_command(uuid: str, enabled: bool) -> list[str]:
    return ["gnome-extensions", "enable" if enabled else "disable", uuid]


def read_current(runner: Runner = _default_runner) -> CurrentSettings:
    """Lit les réglages GNOME actuels (valeurs vides si indisponibles)."""
    current = CurrentSettings(
        gtk=_gsettings_get(SCHEMA_INTERFACE, "gtk-theme", runner),
        icons=_gsettings_get(SCHEMA_INTERFACE, "icon-theme", runner),
        cursors=_gsettings_get(SCHEMA_INTERFACE, "cursor-theme", runner),
        wallpaper=_gsettings_get(SCHEMA_BACKGROUND, "picture-uri", runner),
        wallpaper_options=_gsettings_get(SCHEMA_BACKGROUND, "picture-options", runner),
    )
    result = _run(["gnome-extensions", "list", "--enabled"], runner)
    if result is not None and result.returncode == 0:
        current.enabled_extensions = {
            line.strip() for line in (result.stdout or "").splitlines() if line.strip()
        }
    else:
        # Repli : gsettings (liste des extensions activées)
        raw = _gsettings_get("org.gnome.shell", "enabled-extensions", runner)
        current.enabled_extensions = {
            part.strip().strip("'\"") for part in raw.strip("[]").split(",") if part.strip()
        }
    current.fonts = {
        key: _gsettings_get(schema, gkey, runner) or default
        for key, schema, gkey, _label, default in FONT_KEYS
    }
    # Le thème Shell n'est actif que si l'extension User Themes est activée.
    if USER_THEME_EXTENSION in current.enabled_extensions:
        current.shell = _gsettings_get(SCHEMA_USER_THEME, "name", runner)
    else:
        current.shell = ""
    return current


GTK4_MARKER = "/* Fedora Theme Studio : thème GTK 4 / Libadwaita */"
DEFAULT_GTK_THEMES = {"", "Adwaita", "Adwaita-dark", "HighContrast", "HighContrastInverse"}


def _config_home(config_home: Path | None = None) -> Path:
    if config_home is not None:
        return Path(config_home)
    home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return home


def _theme_search_dirs(home: Path | None = None) -> list[Path]:
    home = Path(home) if home is not None else Path.home()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return [data_home / "themes", home / ".themes", Path("/usr/share/themes")]


def find_gtk_theme_dir(name: str, *, home: Path | None = None) -> Path | None:
    """Dossier d'un thème GTK portant ce nom (dans ~/.local/share/themes, ~/.themes ou /usr/share/themes)."""
    if not name:
        return None
    for base in _theme_search_dirs(home):
        candidate = base / name
        if candidate.is_dir():
            return candidate
    return None


def link_gtk4_theme(name: str, *, home: Path | None = None, config_home: Path | None = None) -> tuple[bool, str]:
    """Relie le thème GTK 4 / Libadwaita choisi dans ~/.config/gtk-4.0 (gtk.css + assets).

    Les applications Libadwaita ignorent gsettings gtk-theme : elles lisent ~/.config/gtk-4.0/gtk.css.
    Retourne (thème GTK 4 relié, message).
    """
    config = _config_home(config_home)
    gtk4_dir = config / "gtk-4.0"
    css_file = gtk4_dir / "gtk.css"
    assets_link = gtk4_dir / "assets"

    def remove_ours() -> None:
        try:
            if css_file.is_file() and not css_file.is_symlink():
                if css_file.read_text(encoding="utf-8", errors="ignore").startswith(GTK4_MARKER):
                    css_file.unlink()
            if assets_link.is_symlink():
                assets_link.unlink()
        except OSError:
            pass

    if name in DEFAULT_GTK_THEMES:
        remove_ours()
        return False, ""
    theme_dir = find_gtk_theme_dir(name, home=home)
    if theme_dir is None:
        return False, "Thème GTK 4 : dossier du thème introuvable."
    theme_gtk4 = theme_dir / "gtk-4.0"
    theme_css = theme_gtk4 / "gtk.css"
    if not theme_css.is_file():
        remove_ours()
        return False, "Ce thème n'a pas de dossier gtk-4.0 : les applications Libadwaita gardent leur apparence."
    try:
        gtk4_dir.mkdir(parents=True, exist_ok=True)
        if assets_link.is_symlink() or assets_link.exists():
            if assets_link.is_symlink() or assets_link.is_file():
                assets_link.unlink()
        theme_assets = theme_gtk4 / "assets"
        if theme_assets.is_dir():
            assets_link.symlink_to(theme_assets.resolve())
        elif assets_link.is_symlink():
            assets_link.unlink()
        # @import pour le thème : les applications Libadwaita suivent ce fichier.
        lines = [GTK4_MARKER, f'@import url("{theme_css.resolve().as_uri()}");']
        css_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True, "Thème GTK 4 / Libadwaita relié (gtk-4.0/gtk.css)."
    except OSError as exc:
        return False, f"Thème GTK 4 : écriture impossible ({exc})."


def apply_gtk_theme(
    name: str,
    runner: Runner = _default_runner,
    *,
    home: Path | None = None,
    config_home: Path | None = None,
) -> CommandResult:
    result = _gsettings_set(SCHEMA_INTERFACE, "gtk-theme", name, runner)
    if not result.ok:
        return result
    # GNOME 42+ : les applications Libadwaita suivent color-scheme.
    _gsettings_set(SCHEMA_INTERFACE, "color-scheme", color_scheme_for(name), runner)
    linked, gtk4_message = link_gtk4_theme(name, home=home, config_home=config_home)
    message = f"Thème GTK « {name} » appliqué."
    if linked:
        message += " Applications GTK 4 / Libadwaita reliées."
    elif gtk4_message and name not in DEFAULT_GTK_THEMES:
        message += f" {gtk4_message}"
    return CommandResult(True, message)


def apply_shell_theme(name: str, runner: Runner = _default_runner) -> CommandResult:
    if not name:
        # Retour au thème GNOME Shell par défaut : désactive l'extension User Themes.
        result = _run(["gnome-extensions", "disable", USER_THEME_EXTENSION], runner)
        ok = result is not None and result.returncode == 0
        _run(["gsettings", "reset", SCHEMA_USER_THEME, "name"], runner)
        _run(["gsettings", "set", SCHEMA_USER_THEME, "name", variant_string("")], runner)
        if result is None:
            return CommandResult(False, "Commande gnome-extensions introuvable.")
        if not ok:
            detail = ((result.stderr or result.stdout) or "").strip()
            return CommandResult(False, detail or "Impossible de désactiver l'extension User Themes.")
        return CommandResult(True, "Thème GNOME Shell par défaut restauré.")
    _run(["gnome-extensions", "enable", USER_THEME_EXTENSION], runner)
    result = _gsettings_set(SCHEMA_USER_THEME, "name", name, runner)
    if not result.ok:
        detail = result.message
        if "schema" in detail.lower() or "not found" in detail.lower():
            detail = "Extension « User Themes » requise (paquet gnome-shell-extensions)."
        return CommandResult(False, detail)
    return CommandResult(True, f"Thème GNOME Shell « {name} » appliqué.")


def apply_icon_theme(name: str, runner: Runner = _default_runner) -> CommandResult:
    result = _gsettings_set(SCHEMA_INTERFACE, "icon-theme", name, runner)
    return result if not result.ok else CommandResult(True, f"Icônes « {name} » appliquées.")


def apply_cursor_theme(name: str, runner: Runner = _default_runner) -> CommandResult:
    result = _gsettings_set(SCHEMA_INTERFACE, "cursor-theme", name, runner)
    return result if not result.ok else CommandResult(True, f"Curseurs « {name} » appliqués.")


def apply_wallpaper(path_or_uri: str, runner: Runner = _default_runner, options: str | None = None) -> CommandResult:
    if path_or_uri.startswith("file://") or "://" in path_or_uri:
        uri = path_or_uri
    else:
        uri = Path(path_or_uri).expanduser().resolve().as_uri()
    first = _gsettings_set(SCHEMA_BACKGROUND, "picture-uri", uri, runner)
    if not first.ok:
        return first
    _gsettings_set(SCHEMA_BACKGROUND, "picture-uri-dark", uri, runner)
    _gsettings_set(SCHEMA_SCREENSAVER, "picture-uri", uri, runner)
    if options in WALLPAPER_OPTION_KEYS:
        _gsettings_set(SCHEMA_BACKGROUND, "picture-options", str(options), runner)
    message = "Fond d'écran appliqué."
    if options in WALLPAPER_OPTION_KEYS:
        label = dict(WALLPAPER_OPTIONS).get(str(options), str(options))
        message = f"Fond d'écran appliqué ({label})."
    return CommandResult(True, message)


def preview_uri(path_or_uri: str) -> str:
    """Convertit un URI file:// en chemin lisible."""
    from urllib.parse import unquote, urlparse

    if path_or_uri.startswith("file://"):
        return unquote(urlparse(path_or_uri).path)
    return path_or_uri


def apply_setting(kind: str, value: str, runner: Runner = _default_runner, options: str | None = None) -> CommandResult:
    if kind == "gtk":
        return apply_gtk_theme(value, runner)
    if kind == "shell":
        return apply_shell_theme(value, runner)
    if kind == "icons":
        return apply_icon_theme(value, runner)
    if kind == "cursors":
        return apply_cursor_theme(value, runner)
    if kind == "wallpapers":
        return apply_wallpaper(value, runner, options)
    return CommandResult(False, f"Type inconnu : {kind}")


def font_command(kind: str, font: str) -> list[str]:
    schema, gkey, _label, _default = FONT_BY_KEY[kind]
    return ["gsettings", "set", schema, gkey, variant_string(font)]


def reset_font_command(kind: str) -> list[str]:
    schema, gkey, _label, _default = FONT_BY_KEY[kind]
    return ["gsettings", "reset", schema, gkey]


def apply_font(kind: str, font: str, runner: Runner = _default_runner) -> CommandResult:
    info = FONT_BY_KEY.get(kind)
    if info is None:
        return CommandResult(False, f"Police inconnue : {kind}")
    schema, gkey, label, _default = info
    clean = " ".join(str(font or "").split())
    if not clean:
        return CommandResult(False, "Police vide.")
    result = _gsettings_set(schema, gkey, clean, runner)
    if not result.ok:
        return result
    return CommandResult(True, f"{label} « {clean} » appliquée.")


def apply_fonts(fonts: dict[str, str], runner: Runner = _default_runner) -> CommandResult:
    """Applique plusieurs polices (clé → « Famille Taille »)."""
    messages: list[str] = []
    for kind, font in fonts.items():
        if not font:
            continue
        result = apply_font(kind, font, runner)
        if not result.ok:
            return result
        messages.append(result.message)
    if not messages:
        return CommandResult(False, "Aucune police à appliquer.")
    return CommandResult(True, f"{len(messages)} police(s) appliquée(s).")


def reset_fonts(runner: Runner = _default_runner) -> CommandResult:
    """Remet toutes les polices GNOME par défaut."""
    for kind, _schema, _gkey, _label, _default in FONT_KEYS:
        _run(reset_font_command(kind), runner)
    return CommandResult(True, "Polices GNOME par défaut restaurées.")


def set_extension_enabled(uuid: str, enabled: bool, runner: Runner = _default_runner) -> CommandResult:
    if runner is _default_runner and shutil.which("gnome-extensions") is None:
        return CommandResult(False, "Commande gnome-extensions introuvable.")
    result = _run(extension_command(uuid, enabled), runner)
    if result is None or result.returncode != 0:
        detail = ((result.stderr or result.stdout) if result is not None else "").strip()
        return CommandResult(False, detail or "Action sur l'extension impossible.")
    return CommandResult(True, f"Extension « {uuid} » {'activée' if enabled else 'désactivée'}.")
