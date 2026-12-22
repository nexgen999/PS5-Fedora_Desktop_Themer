"""Point d'entrée : python3 -m fedora_theme_studio."""

from __future__ import annotations

import os
import sys


def _gtk_available() -> str | None:
    """Retourne un message d'erreur si GTK 4 / Libadwaita manque, sinon None."""
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # noqa: F401

        adw_version = (Adw.get_major_version(), Adw.get_minor_version())
        if adw_version < (1, 5):
            return (
                "Libadwaita 1.5 ou plus récent est requis (Adw.Dialog).\n"
                f"Version détectée : {adw_version[0]}.{adw_version[1]}"
            )
    except (ImportError, ValueError) as exc:
        return (
            "Fedora Theme Studio a besoin de GTK 4 et de Libadwaita (PyGObject).\n"
            "Installez-les avec : sudo dnf install python3-gobject gtk4 libadwaita vte291-gtk4\n"
            f"Détail : {exc}"
        )
    return None


def main(argv: list[str] | None = None) -> int:
    from .dependencies import ensure_dependencies, manual_help, missing_packages, reexec

    # Installation automatique des composants Fedora manquants (dnf via pkexec/sudo).
    if missing_packages():
        if ensure_dependencies():
            reexec()
        # Si seuls les composants VTE manquent, l'application peut démarrer avec le terminal de secours.
        if missing_packages(only_required=True):
            print(manual_help(), file=sys.stderr)
            return 1

    problem = _gtk_available()
    if problem is not None:
        print(problem, file=sys.stderr)
        return 1

    from .app import StudioApplication

    app = StudioApplication()
    return app.run(argv if argv is not None else sys.argv)


if __name__ == "__main__":
    sys.exit(main())
