"""Diagnostic « État du bureau » et aide à la compatibilité GNOME Shell (sans GTK)."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

USER_THEME_EXTENSION = "user-theme@gnome-shell-extensions.gcampax.github.com"

Runner = Callable[..., subprocess.CompletedProcess]


@dataclass
class CheckResult:
    key: str
    label: str
    status: str  # "ok", "warn" ou "error"
    detail: str = ""


@dataclass
class DesktopState:
    checks: list[CheckResult] = field(default_factory=list)
    gnome_version: str = ""
    summary: str = ""


def _default_runner(cmd: Sequence[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False, **kwargs)


def _run(cmd: Sequence[str], runner: Runner = _default_runner) -> subprocess.CompletedProcess | None:
    """Exécute une commande de diagnostic ; retourne None si elle est indisponible."""
    try:
        return runner(list(cmd))
    except (OSError, subprocess.SubprocessError, Exception):  # noqa: BLE001 - diagnostic tolérant
        return None


def _parse_shell_version(text: str) -> str:
    """Extrait la version majeure de GNOME Shell depuis « GNOME Shell 49.1 » ou « ['49'] »."""
    match = re.search(r"(\d+)\.(\d+)", text or "")
    if match:
        return match.group(1)
    match = re.search(r"['\"](\d+)(?:\.\d+)?['\"]", text or "")
    if match:
        return match.group(1)
    match = re.search(r"\((\d+)(?:\.\d+)?\)", text or "")
    if match:
        return match.group(1)
    return ""


def _gnome_shell_version(runner: Runner = _default_runner) -> tuple[str, str]:
    """Retourne (version majeure, détail) de GNOME Shell."""
    for cmd in (["gnome-shell", "--version"], ["gsettings", "get", "org.gnome.shell", "shell-version"]):
        result = _run(cmd, runner)
        if result is None:
            continue
        output = (result.stdout or "") + " " + (result.stderr or "")
        version = _parse_shell_version(output)
        if version:
            return version, f"GNOME Shell {version}"
    return "", "Version de GNOME Shell introuvable."


def _read_os_release() -> str:
    for candidate in (Path("/etc/os-release"), Path("/usr/lib/os-release")):
        try:
            for line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def _is_ostree() -> bool:
    if Path("/run/ostree-booted").exists():
        return True
    try:
        return bool(subprocess.run(["which", "rpm-ostree"], capture_output=True, timeout=5, check=False).returncode == 0 and not Path("/usr/bin/dnf").exists())
    except (OSError, subprocess.SubprocessError):
        return False


def _vte_available(value: bool | None) -> bool:
    if value is not None:
        return bool(value)
    try:
        import gi  # type: ignore

        gi.require_version("Vte", "3.91")
        from gi.repository import Vte  # type: ignore  # noqa: F401

        return True
    except Exception:  # noqa: BLE001 - VTE est optionnel
        return False


def _format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.1f} Go"
    if size >= 1024 ** 2:
        return f"{size / 1024 ** 2:.1f} Mo"
    if size >= 1024:
        return f"{size / 1024:.1f} Ko"
    return f"{size} o"


def _has_gtk4_theme(config_root: Path) -> tuple[bool, str]:
    css = config_root / "gtk-4.0" / "gtk.css"
    assets = config_root / "gtk-4.0" / "assets"
    if css.is_file() and (assets.exists() or assets.is_symlink()):
        return True, f"Thème GTK 4 relié ({css})."
    missing = []
    if not css.is_file():
        missing.append("gtk.css")
    if not assets.exists() and not assets.is_symlink():
        missing.append("assets")
    return False, "Fichier(s) manquant(s) dans gtk-4.0 : " + ", ".join(missing)


def _archive_stats(archives_dir: Path | None) -> tuple[int, int]:
    if archives_dir is None:
        return 0, 0
    count = 0
    size = 0
    try:
        if not archives_dir.is_dir():
            return 0, 0
        for path in archives_dir.rglob("*"):
            if path.is_file():
                try:
                    size += path.stat().st_size
                except OSError:
                    pass
                if path.suffix.lower() in {".zip", ".tar", ".xz", ".gz", ".zst", ".bz2", ".tgz", ".txz", ".tbz2", ".tzst"}:
                    count += 1
    except OSError:
        pass
    return count, size


def desktop_state(
    paths: Any,
    *,
    home: Path | None = None,
    config_home: Path | None = None,
    runner: Runner = _default_runner,
    vte_available: bool | None = None,
) -> DesktopState:
    """Vérifie l'état du bureau GNOME et de l'application, sans jamais lever."""
    home_path = Path(home) if home is not None else Path.home()
    config_root = Path(config_home) if config_home is not None else (home_path / ".config")
    checks: list[CheckResult] = []

    # 1. Système
    os_name = _read_os_release() or "Système inconnu"
    if _is_ostree():
        checks.append(CheckResult("os_release", "Système", "ok", f"{os_name} · système immuable (utilisez rpm-ostree)"))
    else:
        checks.append(CheckResult("os_release", "Système", "ok", os_name))

    # 2. Version de GNOME Shell
    gnome_version, version_detail = _gnome_shell_version(runner)
    checks.append(
        CheckResult(
            "gnome_version",
            "Version de GNOME Shell",
            "ok" if gnome_version else "warn",
            version_detail,
        )
    )

    # 3. gsettings
    gsettings_result = _run(["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"], runner)
    if gsettings_result is not None and gsettings_result.returncode == 0:
        value = (gsettings_result.stdout or "").strip().strip("'\"")
        checks.append(CheckResult("gsettings", "gsettings", "ok", f"Thème GTK actuel : {value or 'inconnu'}"))
    else:
        checks.append(CheckResult("gsettings", "gsettings", "warn", "gsettings indisponible : les réglages GNOME ne peuvent pas être lus ni appliqués."))

    # 4 et 5. Extensions GNOME et extension User Themes
    extensions_result = _run(["gnome-extensions", "list", "--enabled"], runner)
    enabled: set[str] = set()
    if extensions_result is not None and extensions_result.returncode == 0:
        enabled = {line.strip() for line in (extensions_result.stdout or "").splitlines() if line.strip()}
        checks.append(CheckResult("gnome_extensions", "Extensions GNOME", "ok", f"{len(enabled)} extension(s) activée(s)."))
    else:
        checks.append(
            CheckResult(
                "gnome_extensions",
                "Extensions GNOME",
                "warn",
                "Commande gnome-extensions indisponible (paquet gnome-shell).",
            )
        )
        raw = _run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], runner)
        if raw is not None and raw.returncode == 0:
            enabled = {part.strip().strip("'\"") for part in (raw.stdout or "").strip().strip("[]").split(",") if part.strip()}

    if USER_THEME_EXTENSION in enabled:
        checks.append(CheckResult("user_themes", "Extension User Themes", "ok", "Extension « User Themes » activée."))
    else:
        checks.append(
            CheckResult(
                "user_themes",
                "Extension User Themes",
                "warn",
                "Extension « User Themes » inactive : installez gnome-shell-extensions pour appliquer un thème Shell.",
            )
        )

    # 6. VTE
    if _vte_available(vte_available):
        checks.append(CheckResult("vte", "Terminal VTE", "ok", "Terminal VTE disponible."))
    else:
        checks.append(
            CheckResult(
                "vte",
                "Terminal VTE",
                "warn",
                "Terminal de secours utilisé, installez vte291-gtk4 pour le terminal complet.",
            )
        )

    # 7. Thème GTK 4 / Libadwaita
    gtk4_ok, gtk4_detail = _has_gtk4_theme(config_root)
    checks.append(
        CheckResult(
            "gtk4",
            "Thème GTK 4 / Libadwaita",
            "ok" if gtk4_ok else "warn",
            gtk4_detail if gtk4_ok else "Le thème GTK 4/Libadwaita n'est pas relié. " + gtk4_detail,
        )
    )

    # 8. Éléments installés
    try:
        from . import scanner  # import local pour éviter un cycle

        items = scanner.scan_installed(paths, None)
        checks.append(CheckResult("themes", "Thèmes et personnalisations", "ok", f"{len(items)} élément(s) installé(s)."))
    except Exception as exc:  # noqa: BLE001 - diagnostic tolérant
        checks.append(CheckResult("themes", "Thèmes et personnalisations", "warn", f"Analyse impossible : {exc}"))

    # 9. Archives conservées
    archives_dir = getattr(paths, "archives_dir", None)
    count, size = _archive_stats(Path(archives_dir) if archives_dir is not None else None)
    if count:
        checks.append(
            CheckResult("archives", "Archives conservées", "ok", f"{count} archive(s) · {_format_size(size)} dans {archives_dir}.")
        )
    else:
        checks.append(CheckResult("archives", "Archives conservées", "ok", "Aucune archive conservée."))

    # 10. Dossiers de l'application
    data_dir = Path(paths.data_dir)
    app_folder = data_dir / "fedora-theme-studio"
    config_dir = Path(paths.config_dir)
    checks.append(
        CheckResult(
            "app_folder",
            "Dossiers de l'application",
            "ok" if app_folder.is_dir() else "warn",
            f"Données : {app_folder} · Réglages : {config_dir}",
        )
    )

    ok_count = sum(1 for c in checks if c.status == "ok")
    warn_count = sum(1 for c in checks if c.status == "warn")
    error_count = sum(1 for c in checks if c.status == "error")
    summary = f"{ok_count} vérification(s) OK, {warn_count} avertissement(s), {error_count} erreur(s)"
    return DesktopState(checks=checks, gnome_version=gnome_version, summary=summary)


# --------------------------------------------------------------------------
# Compatibilité GNOME Shell
# --------------------------------------------------------------------------
def _major(value: Any) -> str:
    match = re.search(r"(\d+)", str(value or ""))
    return match.group(1) if match else ""


def item_shell_versions(item: dict[str, Any]) -> list[str]:
    """Versions majeures de GNOME Shell indiquées comme supportées par un élément."""
    versions: list[str] = []
    raw_map = item.get("shell_version_map")
    if isinstance(raw_map, dict):
        for key in raw_map:
            major = _major(key)
            if major and major not in versions:
                versions.append(major)
    if not versions:
        for key in ("shell_version", "_shell_version", "_shell_versions"):
            raw = item.get(key)
            if raw is None:
                continue
            if isinstance(raw, (list, tuple, set)):
                parts = [str(p) for p in raw]
            else:
                parts = re.split(r"[\s,;]+", str(raw))
            for part in parts:
                # Les versions d'extensions.gnome.org sont parfois « 45.0, 46.0 » ou « ['45'] ».
                for token in re.findall(r"\d+(?:\.\d+)?", part):
                    major = _major(token)
                    if major and major not in versions:
                        versions.append(major)
    return versions


def compatibility(item: dict[str, Any], kind: str, gnome_version: str) -> tuple[str, str]:
    """Retourne (état, message) : « compatible », « incompatible » ou « unknown »."""
    if kind not in {"shell", "extensions"}:
        return "compatible", ""
    target = _major(gnome_version)
    if not target:
        return "unknown", "Compatibilité GNOME Shell inconnue (version de GNOME introuvable)."
    versions = item_shell_versions(item)
    if not versions:
        return "unknown", "Compatibilité GNOME Shell inconnue."
    if target in versions:
        return "compatible", f"Compatible avec GNOME Shell {target}."
    listed = ", ".join(sorted(versions, key=lambda v: int(v) if v.isdigit() else 0))
    return (
        "incompatible",
        f"Cet élément indique GNOME Shell {listed}, mais pas {target} : il peut ne pas fonctionner.",
    )
