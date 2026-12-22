# Journal des modifications

Toutes les versions notables de Fedora Theme Studio sont listées ici.
Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et respecte le [versionnage sémantique](https://semver.org/lang/fr/).

## [0.1.0] - 2026-12-22

### Ajouté
- Installation automatique des composants Fedora manquants (`python3-gobject`, `gtk4`, `libadwaita`, `vte291-gtk4`) avec `dnf` via `pkexec` ou `sudo`, au démarrage de l'application et dans `install.sh`, puis relance automatique.
- Installation directe en une ligne depuis GitHub : `curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash`.
- Icône d'éditeur de thème (palette, pinceau et fenêtre GNOME) en PNG 512×512 et SVG.
- Maquettes de l'interface avec de vraies vignettes gnome-look.org (`docs/screenshots/`) et générateur HTML (`docs/mockup/build_mockups.py`), intégrées au README.
- Navigateur gnome-look.org (API OCS) avec catégories : thèmes GTK, thèmes GNOME Shell, icônes, curseurs de souris, fonds d'écran et extensions GNOME.
- Recherche, tri (popularité, récents, mieux notés, A → Z) et pagination automatique.
- Aperçu visuel : vignettes dans la grille et galerie d'images dans la fiche détaillée.
- Installation automatique dans les bons dossiers GNOME (`~/.local/share/themes`, `icons`, `backgrounds`, `gnome-shell/extensions`).
- Barre de progression en temps réel pour chaque installation (téléchargement, extraction, copie).
- Page « Installés » avec détails, date, nombre de fichiers et désinstallation de chaque élément.
- Terminal intégré (VTE si disponible, sinon terminal PTY de secours) avec journal des opérations.
- Mises à jour automatiques depuis GitHub Releases : téléchargement de l'archive minimale de l'application uniquement, remplacement atomique et redémarrage automatique.
- Bandeau de mise à jour avec progression et bouton « Réessayer » en cas d'échec.
- Menu principal : recherche de mises à jour, activation/désactivation des mises à jour automatiques et du redémarrage automatique, journal des modifications, à propos.
- Journal des modifications consultable dans l'application.
- Entrée de menu `.desktop`, appstream metainfo, icône et installeur local `install.sh`.
- Workflow GitHub Actions qui construit l'archive minimale `fedora-theme-studio-<version>.zip` (code + données uniquement, sans documentation ni tests).
- Tests unitaires du backend (installation, désinstallation, sécurité des archives, dépendances, mises à jour).
