<h1 align="center">Fedora Theme Studio</h1>

<p align="center">
  <img src="data/io.github.nexgen999.FedoraThemeStudio.png" alt="Icône Fedora Theme Studio" width="140" height="140">
</p>

<p align="center">
  <strong>Application GTK 4 / Libadwaita pour Fedora 45 sous GNOME :</strong><br>
  téléchargez et installez thèmes GTK, thèmes GNOME Shell, icônes, curseurs, fonds d'écran et extensions GNOME<br>
  depuis gnome-look.org et extensions.gnome.org, configurez votre bureau, sauvegardez vos réglages et suivez chaque installation.
</p>

<p align="center">
  <a href="https://github.com/nexgen999/PS5-Fedora_Desktop_Themer"><img alt="version" src="https://img.shields.io/badge/version-0.2.1-3584e4?style=flat-square"></a>
  <a href="https://fedoraproject.org/"><img alt="Fedora 45" src="https://img.shields.io/badge/Fedora-45-3c6eb4?style=flat-square"></a>
  <a href="https://www.gtk.org/"><img alt="GTK4 Libadwaita" src="https://img.shields.io/badge/GTK4-Libadwaita-3584e4?style=flat-square"></a>
  <a href="https://www.python.org/"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white"></a>
  <a href="LICENSE"><img alt="licence MIT" src="https://img.shields.io/badge/licence-MIT-4c9a2a?style=flat-square"></a>
</p>

<p align="center">
  <sub>Icône : « Theme » par <a href="https://icon-icons.com/icon/theme/20133">TraYse101, icon-icons.com</a>.</sub>
</p>

---

> Le dépôt s'appelle `PS5-Fedora_Desktop_Themer`, mais l'application installée s'appelle **Fedora Theme Studio**.

## Présentation

**Fedora Theme Studio** réunit en une seule fenêtre tout ce qu'il faut pour personnaliser un bureau GNOME sous Fedora 45 :

- **Parcourir** gnome-look.org et extensions.gnome.org : catégories, recherche, tri et pagination, avec les vignettes réelles des thèmes.
- **Installer** en un clic : l'application place chaque élément dans le bon dossier GNOME, affiche la progression et choisit le fichier à télécharger quand plusieurs archives sont proposées.
- **Configurer** directement le thème GTK, le thème GNOME Shell, les icônes, les curseurs, le fond d'écran (fonds locaux, images personnelles et fonds système) et les extensions GNOME.
- **Sauvegarder** la configuration complète dans un preset JSON ou une archive ZIP, puis la restaurer plus tard.
- **Suivre** les opérations dans le terminal intégré et le journal, mettre à jour l'application automatiquement depuis GitHub et la désinstaller proprement depuis ses options.

## Aperçu de l'application

*(Maquettes de l'interface, générées à partir de vraies vignettes gnome-look.org.)*

| Parcourir les thèmes | Fiche détaillée à onglets |
| --- | --- |
| ![Parcourir](docs/screenshots/browse.png) | ![Fiche détaillée](docs/screenshots/detail.png) |

| Configurer : fond d'écran | Configurer : presets et sauvegardes |
| --- | --- |
| ![Fond d'écran](docs/screenshots/config.png) | ![Presets et sauvegardes](docs/screenshots/presets.png) |

| Paramètres de l'application | Éléments installés |
| --- | --- |
| ![Paramètres](docs/screenshots/settings.png) | ![Installés](docs/screenshots/installed.png) |

| Terminal intégré et journal | À propos |
| --- | --- |
| ![Terminal](docs/screenshots/terminal.png) | ![À propos](docs/screenshots/about.png) |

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
   `~/.local/bin/fedora-theme-studio`, l'entrée de menu, l'icône de l'application et le fichier AppStream.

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

### Parcourir et installer

- **Deux sources** : gnome-look.org (thèmes GTK, thèmes GNOME Shell, icônes, curseurs, fonds d'écran, extensions) et extensions.gnome.org.
- **Recherche, tri et pagination** : popularité, récents, mieux notés ou A → Z, avec bouton « Charger plus ».
- **Fiche claire à onglets** : onglets **Description** (texte dans un encadré) et **Téléchargement**.
- **Visionneuse d'images** : un clic sur une photo ouvre la galerie avec zoom, réduction, défilement et navigation entre images.
- **Plusieurs fichiers par élément** : quand un thème propose plusieurs archives, une liste déroulante permet de choisir le fichier à installer.
- **Aperçus visuels** : vignettes dans la grille et galerie d'aperçus dans la fiche.
- **Installation automatique** : chaque type va dans le bon dossier GNOME (voir tableau plus bas).
- **Barre de progression** : téléchargement, extraction et copie sont suivis en direct.

### Installés et configuration du bureau

- **Page « Installés »** : scanne `~/.local/share/themes` (et `~/.themes`), `~/.local/share/icons` (et `~/.icons`), `~/.local/share/backgrounds` et `~/.local/share/gnome-shell/extensions` pour afficher les éléments installés par l'application et ceux déjà présents, marqués « Détecté sur le système ». Filtres par catégorie, bouton « Configurer » et bouton « Ouvrir le dossier ».
- **Page « Configurer »** avec barre latérale :
  - **Thème GTK** : applique le thème GTK 3 et GTK 4 ; « Adwaita (par défaut) » revient au thème d'origine et règle le mode sombre/clair.
  - **Thème GNOME Shell** : active l'extension *User Themes* et applique le thème ; « Défaut (sans thème Shell) » revient au thème d'origine.
  - **Icônes** et **Curseurs de souris** : appliqués avec `gsettings`.
  - **Fond d'écran** : trois sources (**Mes fonds**, **Mes images**, **Système**), vignettes, aperçu et six modes d'adaptation à l'écran (Zoom, Mise à l'échelle, Étiré, Centré, Étendu sur les écrans, Mosaïque).
  - **Extensions GNOME** : activation et désactivation par interrupteur.
- **Désinstallation / suppression** : depuis la fiche d'un élément ou depuis la page « Installés » (éléments installés par l'application ou détectés sur le système).

### Presets et sauvegardes

- **Enregistrer le preset actuel** : capture les réglages GNOME (thèmes, icônes, curseurs, fond d'écran, options, polices), les extensions activées et les réglages de l'application.
- **Exporter en JSON** : un simple fichier JSON, sans les fichiers des thèmes.
- **Sauvegarde complète en ZIP** : archive avec le preset et tous les fichiers installés (thèmes, icônes, curseurs, fonds d'écran, extensions).
- **Importer un fichier `.json` ou `.zip`** : applique un preset exporté ou restaure une sauvegarde complète en recopiant les fichiers manquants.

### Application

- **Langue** : français ou anglais, changement immédiat depuis les Paramètres (l'application redémarre pour appliquer).
- **Paramètres de l'application** (menu ☰ → Paramètres, ou Configurer → Paramètres) :
  - fiches en pleine page dans la fenêtre (avec bouton Retour) ou en popup ;
  - affichage des boutons Réduire et Maximiser, position gauche ou droite des boutons de la barre de titre ;
  - choix de la famille et de la taille des polices GNOME (interface, documents, chasse fixe, barres de titre), avec « Appliquer les polices » et « Polices par défaut ».
- **Désinstallation propre** : bouton « Désinstaller… » dans les Paramètres et entrée « Désinstaller l'application… » dans le menu ☰. Après confirmation, l'application retire son dossier, son lanceur, son icône, ses métadonnées, son cache et, en option, ses presets et réglages. Les thèmes et réglages GNOME installés sont conservés.
- **Terminal intégré** : VTE (shell de l'utilisateur) et journal des opérations de l'application.
- **Journal des modifications et À propos** : consultables dans la fenêtre principale avec un bouton Retour, depuis le menu.
- **Mises à jour automatiques** : l'application interroge GitHub Releases au démarrage et toutes les 6 heures, télécharge uniquement l'archive minimale, remplace sa copie installée puis redémarre. Le menu permet aussi de lancer une recherche manuelle (Ctrl+U) ou de désactiver les mises à jour et le redémarrage automatiques.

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
ce qui permet une désinstallation propre et sûre. Les aperçus, archives temporaires et sauvegardes
sont mis en cache dans `~/.cache/fedora-theme-studio/`.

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
git tag v0.2.1
git push origin v0.2.1
```

Le workflow `.github/workflows/release.yml` construit l'archive minimale et crée la release GitHub.
Les utilisateurs reçoivent alors la mise à jour automatiquement.

## Utilisation

- **Parcourir** : choisissez une catégorie, filtrez avec la recherche, triez, puis cliquez sur une carte.
- **Fiche d'un élément** : s'ouvre en pleine page dans la fenêtre (bouton Retour) ou en popup selon les paramètres ; aperçus, description, métadonnées, boutons **Installer** et **Désinstaller** avec barre de progression.
- **Installés** : filtrez par catégorie, ouvrez le dossier d'un élément, configurez-le ou supprimez-le.
- **Configurer** : choisissez une section dans la barre latérale, sélectionnez un élément puis appliquez-le ; pour le fond d'écran, choisissez la source, l'image et le mode d'adaptation. Enregistrez ou restaurez vos presets dans « Presets et sauvegardes ».
- **Terminal** : shell intégré et journal des opérations (téléchargements, installations, applications de réglages, erreurs, mises à jour).
- **Menu (☰)** : mises à jour, paramètres, journal des modifications, à propos, désinstallation propre, quitter.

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
src/fedora_theme_studio/       code Python (API OCS/EGO, installeur, scanner des thèmes, réglages GNOME, presets, dépendances, mises à jour, UI GTK4/Adw)
data/                          fichier .desktop, AppStream, icône PNG/SVG
docs/screenshots/              captures d'écran (maquettes) utilisées par ce README
docs/mockup/                   générateur HTML des maquettes
tests/                         tests unitaires du backend
install.sh                     installeur local (~/.local) avec installation auto des dépendances
.github/workflows/release.yml  construction de l'archive minimale et publication de la release
```

## Licence

MIT.
