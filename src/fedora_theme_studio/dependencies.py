"""Vérification et installation automatique des composants système Fedora."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Callable, Sequence

# Paquets Fedora nécessaires : PyGObject, GTK 4, Libadwaita et VTE (terminal).
FEDORA_PACKAGES = ("python3-gobject", "gtk4", "libadwaita", "vte291-gtk4")

# (nom du paquet, code Python de vérification)
_CHECKS: tuple[tuple[str, str], ...] = (
    ("python3-gobject", "import gi"),
    ("gtk4", "import gi; gi.require_version('Gtk', '4.0'); from gi.repository import Gtk"),
    ("libadwaita", "import gi; gi.require_version('Adw', '1'); from gi.repository import Adw"),
    ("vte291-gtk4", "import gi; gi.require_version('Vte', '3.91'); from gi.repository import Vte"),
)

Runner = Callable[..., subprocess.CompletedProcess]


def _python_has(code: str, runner: Runner = subprocess.run) -> bool:
    try:
        result = runner(
            [sys.executable or "python3", "-c", code],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


def missing_packages(runner: Runner = subprocess.run, only_required: bool = False) -> list[str]:
    """Retourne les paquets Fedora manquants pour exécuter l'application."""
    checks = _CHECKS[:-1] if only_required else _CHECKS
    return [package for package, code in checks if not _python_has(code, runner)]


def privilege_prefix() -> list[str]:
    """Commande pour obtenir les droits root (pkexec en session graphique, sinon sudo)."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return []
    graphical = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if graphical and shutil.which("pkexec"):
        return ["pkexec"]
    if shutil.which("sudo"):
        return ["sudo"]
    if shutil.which("pkexec"):
        return ["pkexec"]
    return []


def install_command(packages: Sequence[str], prefix: Sequence[str] | None = None) -> list[str]:
    """Construit la commande d'installation dnf (ex. pkexec dnf install -y …)."""
    if prefix is None:
        prefix = privilege_prefix()
    return [*prefix, "dnf", "install", "-y", *packages]


def install_packages(packages: Sequence[str], runner: Runner = subprocess.run) -> bool:
    """Installe les paquets avec dnf via pkexec ou sudo. Retourne True si réussi."""
    packages = [p for p in packages if p]
    if not packages:
        return True
    if not shutil.which("dnf"):
        return False
    command = install_command(packages)
    if not command:
        return False
    try:
        result = runner(command, check=False)
    except OSError:
        return False
    return result.returncode == 0


def manual_help() -> str:
    return "Installez-les manuellement avec :\nsudo dnf install -y " + " ".join(FEDORA_PACKAGES)


def ensure_dependencies(attempted_env: str = "FTS_DEPS_ATTEMPTED") -> bool:
    """Vérifie les dépendances et les installe automatiquement avec dnf si besoin."""
    missing = missing_packages()
    if not missing:
        return True
    print(
        "Fedora Theme Studio : composants manquants → " + ", ".join(missing) + "\n"
        "Installation automatique en cours avec dnf…",
        file=sys.stderr,
        flush=True,
    )
    if os.environ.get(attempted_env):
        print("L'installation automatique a déjà été tentée mais les composants restent absents.", file=sys.stderr)
        print(manual_help(), file=sys.stderr)
        return False
    os.environ[attempted_env] = "1"
    if not shutil.which("dnf"):
        print("La commande dnf est introuvable (système non-Fedora ?).", file=sys.stderr)
        print(manual_help(), file=sys.stderr)
        return False
    if not install_packages(missing):
        print("L'installation automatique a échoué (mot de passe refusé ou réseau indisponible).", file=sys.stderr)
        print(manual_help(), file=sys.stderr)
        return False
    # Seuls les composants VTE (terminaux) peuvent rester absents sans bloquer.
    still_required = missing_packages(only_required=True)
    if still_required:
        print("Composants toujours manquants : " + ", ".join(still_required), file=sys.stderr)
        print(manual_help(), file=sys.stderr)
        return False
    print("Composants installés. Relance de Fedora Theme Studio…", file=sys.stderr, flush=True)
    return True


def reexec() -> None:
    """Relance le processus courant après installation des dépendances."""
    python = sys.executable or "python3"
    os.execv(python, [python, "-m", "fedora_theme_studio", *sys.argv[1:]])
