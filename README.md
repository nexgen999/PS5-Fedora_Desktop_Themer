# Fedora Theme Studio

<p align="center">
  <img src="data/io.github.nexgen999.FedoraThemeStudio.png" alt="Icône Fedora Theme Studio" width="128" height="128">

  <sub>Icône : « Theme » par TraYse101, [icon-icons.com](https://icon-icons.com/icon/theme/20133).</sub>
</p>

<p align="center">
  <strong>Version 0.2.1</strong> — Application GTK 4 / Libadwaita pour <strong>Fedora 45 sous GNOME</strong>
</p>

Application de bureau qui télécharge et installe depuis [gnome-look.org](https://www.gnome-look.org) et [extensions.gnome.org](https://extensions.gnome.org)
des **thèmes GTK**, des **thèmes GNOME Shell**, des **icônes**, des **curseurs de souris**, des
**fonds d'écran** et des **extensions GNOME** — avec aperçus visuels, terminal intégré, barre de
progression, désinstallation et mises à jour automatiques depuis GitHub.

> Le dépôt s'appelle `PS5-Fedora_Desktop_Themer`, mais l'application installée s'appelle **Fedora Theme Studio**.

## Aperçu de l'interface

*(Maquettes de l'interface, générées à partir de vraies vignettes gnome-look.org.)*

| Parcourir les thèmes | Fiche détaillée + installation |
| --- | --- |
| ![Parcourir](docs/screenshots/browse.png) | ![Fiche détaillée](docs/screenshots/detail.png) |

| Éléments installés | Terminal intégré + journal |
| --- | --- |
| ![Installés](docs/screenshots/installed.png) | ![Terminal](docs/screenshots/terminal.png) |

## Installation directe (une seule ligne)

Sur Fedora 45, collez cette commande dans un terminal :

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Desktop_Themer/main/install.sh | bash
```

Le script :

1. vérifie les composants Fedora nécessaires et **les installe automatiquement** avec
   `sudo dnf install -y python3-gobject gtk4 libadwaita vte291-gtk4` (mot de passe demandé via
   `pkexec` en session graphique, sinon `sudo`) ;
2. télécharge uniquement l'archive minimale de l'application (`fedora-theme-studio-0.2.1.zip`,
   code + données, sans documentation ni dépôt complet), ou clone le dépôt en dernier recours ;
3. installe l'application dans `~/.local/share/fedora-theme-studio/app`, le lanceur
   `~/.local/bin/fedora-theme-studio`, l'entrée de menu, l'icône d'éditeur de thème et le fichier appstream.

Lancez ensuite **Fedora Theme Studio** depuis le menu des applications, ou :

```bash
~/.local/bin/fedora-theme-studio
```

### Installation depuis le dépôt

```bash
git clone https://github.com/nexgen999/PS5-Fedora_Desktop_Themer.git
cd PS5-Fedora_Desktop_Themer
./install.sh
```

Options : `./install.sh --skip-deps` (ne pas installer les paquets Fedora) et
`./install.sh --uninstall` (retire l'application, conserve les thèmes installés).

## Composants requis (installés automatiquement)

| Paquet Fedora | Rôle |
| --- | --- |
| `python3-gobject` | Liaison Python pour GTK (PyGObject) |
| `gtk4` | Boîte à outils graphique GTK 4 |
| `libadwaita` | Widgets GNOME modernes (version 1.5 ou plus récente) |
| `vte291-gtk4` | Terminal VTE (optionnel : un terminal PTY de secours est utilisé s'il manque) |

L'application relance aussi cette vérification à chaque démarrage : si un composant manque, elle
lance `dnf install -y` (via `pkexec` ou `sudo`) puis redémarre automatiquement.

## Fonctionnalités

- **Parcourir gnome-look.org et extensions.gnome.org** : catégories (dont une catégorie « Extensions GNOME (extensions.gnome.org) »), recherche, tri (popularité, récents, mieux notés, A → Z), pagination.
- **Fiche claire à onglets** : onglets **Description** (texte dans un encadré) et **Téléchargement**, et visionneuse d'images (clic sur la photo : zoom, réduction, défilement et navigation entre images).
- **Plusieurs fichiers par élément** : quand un thème propose plusieurs archives (variantes de couleurs, versions…), l'onglet Téléchargement affiche une liste déroulante pour choisir le fichier à installer.
- **Aperçu visuel** : vignettes dans la grille et galerie d'aperçus dans la fiche de chaque élément.
- **Installation automatique** : chaque type va dans le bon dossier GNOME (voir tableau plus bas).
- **Barre de progression** : téléchargement, extraction et copie sont suivis en direct pour chaque installation.
- **Détection des éléments existants** : la page « Installés » scanne `~/.local/share/themes` (et `~/.themes`), `~/.local/share/icons` (et `~/.icons`), `~/.local/share/backgrounds` et `~/.local/share/gnome-shell/extensions` pour afficher aussi les thèmes déjà présents, marqués « Détecté sur le système ».
- **Page « Configurer »** : choisir et appliquer directement un thème GTK, un thème GNOME Shell, des icônes, des curseurs, un fond d'écran (vignettes) et activer/désactiver les extensions GNOME, avec affichage des réglages actuels. Les choix par défaut **Adwaita** et **Défaut (sans thème Shell)** permettent de revenir au thème d'origine de GNOME.
- **Désinstallation / suppression** : depuis la fiche d'un élément ou depuis la page « Installés » (éléments installés par l'application ou détectés sur le système).
- **Terminal intégré** : VTE (shell de l'utilisateur) + journal des opérations de l'application.
- **Mises à jour automatiques** : l'application interroge GitHub Releases au démarrage, télécharge
  uniquement l'archive minimale de l'application, remplace sa copie installée puis redémarre.
- **Journal des modifications et À propos** : consultables dans la fenêtre principale avec un bouton Retour, depuis le menu.
- **Paramètres de l'application** (menu ☰ → Paramètres, ou Configurer → Paramètres) : fiches en pleine page ou en popup, affichage des boutons Réduire / Maximiser et position gauche ou droite des boutons de la barre de titre, choix des polices d'écriture GNOME (interface, documents, chasse fixe, barres de titre) et de leur taille.
- **Icône d'éditeur de thème** : palette de couleurs, pinceau et fenêtre GNOME.

## Dossiers d'installation

| Catégorie | Dossier cible |
| --- | --- |
| Thèmes GTK (GTK 3 / GTK 4) | `~/.local/share/themes/<nom>/` |
| Thèmes GNOME Shell | `~/.local/share/themes/<nom>/` |
| Icônes | `~/.local/share/icons/<nom>/` |
| Curseurs de souris | `~/.local/share/icons/<nom>/` |
| Fonds d'écran | `~/.local/share/backgrounds/<nom>/` |
| Extensions GNOME Shell | `~/.local/share/gnome-shell/extensions/<uuid>/` |

Les chemins exacts installés sont enregistrés dans `~/.config/fedora-theme-studio/installed.json`,
ce qui permet une désinstallation propre et sûre. Les aperçus et archives temporaires sont mis en cache
dans `~/.cache/fedora-theme-studio/`.

Après l'installation d'un thème GNOME Shell, activez-le avec l'extension *User Themes* de GNOME.
Après l'installation d'une extension, déconnectez-vous puis reconnectez-vous si GNOME ne la détecte pas.

## Mises à jour automatiques

1. Au démarrage (et toutes les 6 heures), l'application interroge
   `https://api.github.com/repos/nexgen999/PS5-Fedora_Desktop_Themer/releases/latest`.
2. Si la version de la release est plus récente que la version locale, elle télécharge **uniquement**
   l'archive `fedora-theme-studio-<version>.zip` publiée en pièce jointe de la release.
   Cette archive contient seulement `src/`, `bin/`, `data/` et `CHANGELOG.md` — pas la documentation,
   pas les tests, pas le dépôt complet.
   Si aucune release n'est publiée, l'application vérifie les étiquettes GitHub puis la version
   de la branche `main` (`src/fedora_theme_studio/__init__.py`) et télécharge l'archive
   correspondante (étiquette ou branche `main`).
3. L'archive est extraite dans un dossier temporaire, validée, puis échangée avec le dossier de
   l'application installée (`~/.local/share/fedora-theme-studio/app`).
4. L'application se relance automatiquement avec `os.execv` sur la nouvelle version.

Le menu principal permet de désactiver les mises à jour automatiques, de désactiver le redémarrage
automatique, ou de lancer une recherche manuelle. Si la release ne contient pas l'archive minimale,
l'application le signale et ne télécharge pas les sources complètes.

Pour publier une version :

```bash
# 1. Mettre à jour src/fedora_theme_studio/__init__.py (__version__) et CHANGELOG.md
# 2. Commit, puis tag et push :
git tag v0.2.0
git push origin v0.2.0
```

Le workflow `.github/workflows/release.yml` construit l'archive minimale et crée la release GitHub.
Les utilisateurs reçoivent alors la mise à jour automatiquement.

## Utilisation

- **Parcourir** : choisissez une catégorie, filtrez avec la recherche, triez, puis cliquez sur une carte.
- **Fiche d'un élément** : s'ouvre en pleine page dans la fenêtre (bouton Retour) ou en popup selon les paramètres ; aperçus, description, métadonnées, bouton **Installer** avec barre de progression, puis **Désinstaller**.
- **Installés** : liste des éléments installés par l'application et des éléments détectés sur le système, avec bouton « Configurer » et bouton de suppression.
- **Configurer** : sélectionnez un thème dans chaque liste puis « Appliquer » (`gsettings`) ; choisissez un fond d'écran par vignette ; activez/désactivez les extensions (`gnome-extensions`).
- **Terminal** : shell intégré et journal des opérations (téléchargements, installations, applications de réglages, erreurs, mises à jour).
- **Menu (☰)** : mises à jour, journal des modifications, à propos.

Voir [INSTRUCTION.md](INSTRUCTION.md) pour le guide détaillé.

## Développement

```bash
# Lancer sans installer
PYTHONPATH=src python3 -m fedora_theme_studio

# Tests du backend (sans GTK)
python3 -m unittest discover -s tests

# Vérification de syntaxe
python3 -m compileall -q src

# Régénérer les maquettes HTML des captures d'écran
python3 docs/mockup/build_mockups.py /tmp/mockup
```

Structure du projet :

```
bin/fedora-theme-studio        lanceur shell
src/fedora_theme_studio/       code Python (API OCS, installeur, scanner des thèmes, réglages GNOME, dépendances, mises à jour, UI GTK4/Adw)
data/                          fichier .desktop, appstream, icône PNG/SVG
docs/screenshots/              captures d'écran (maquettes) utilisées par ce README
docs/mockup/                   générateur HTML des maquettes
tests/                         tests unitaires du backend
install.sh                     installeur local (~/.local) avec installation auto des dépendances
.github/workflows/release.yml  construction de l'archive minimale et publication de la release
```

## Licence

MIT.
